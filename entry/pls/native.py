"""Lower a category-bound operation to native Entry tokens, not another gameplay VM."""

from __future__ import annotations

from collections import ChainMap
from types import SimpleNamespace

from entry import builtin_operations  # noqa: F401 - registers native expansions
from entry.commands import builtins
from entry.compiler import compile_program
from entry.pls.binding import BindError, Scope
from models.opcode import OpCode


def literal(v):
    # Do not let a status called DRAW, STORE or $self become an instruction.
    return {"literal": v}


def local(key):
    return {"local": key}


def store(key):
    return [literal(key), "STORE"]


def json_native(token):
    if isinstance(token, OpCode):
        return token.name
    if isinstance(token, list):
        return [json_native(t) for t in token]
    return token


class Native:
    def __init__(self, game, *, pack=None):
        self.game = game
        self.pack = pack
        self.scope = Scope(game, pack=pack)

    def transfer(self, giver, receiver, symbol, amount):
        # Use the engine's own TRANSFER_STATUS implementation including refunds.
        signature, expand = builtins.definitions["TRANSFER_STATUS"]
        if len(giver) != 1 or len(receiver) != 1:
            raise BindError("转移需要两个实例。")
        args = signature.bind(giver[0], receiver[0], literal(symbol.key), local("_quantity"))
        return amount + store("_quantity") + json_native(expand(*args.args))

    def entry(self, raw, *, runs=None, owner="dynamic"):
        """Compile once before registering any hooks."""
        op = raw["operation"]
        if not isinstance(op, dict) or "plscript" not in op:
            return raw
        if set(op) - {"plscript", "runs", "damage_part"}:
            raise BindError("原生编译器尚不支持这些操作字段。")
        from entry.pls.pipes import Compiler

        if not isinstance(op.get("runs", {}), dict) or any(
            not isinstance(x, str) for x in op.get("runs", {}).values()
        ):
            raise BindError("公共段需要命名的单行文本")
        segments = {**(runs or {}), **op.get("runs", {})}
        if not isinstance(op["plscript"], str):
            raise BindError("PLScript 需要单行文本")
        for source in segments.values():
            tuple(self.scope.scan(source))
        code = Compiler(self, segments, owner).build(op["plscript"])
        compile_program(code)
        native = {"op": "program", "code": code}
        if "damage_part" in op:
            native["damage_part"] = op["damage_part"]
        return {**raw, "operation": native}

    def prepare_rosters(self, rosters, *, pack_for=None):
        """Translate before registration. Keep host-provided declarations and native entries intact."""
        raw = tuple(tuple(team) for team in rosters)
        if len(raw) != len(self.game.players) or not all(raw):
            raise BindError("每个席位都需要非空阵容。")
        # Character.__init__ adds each set of status rules to the same game before battle.
        # Read those exact mappings as views so a declaration may follow its first use.
        sources = [actor.get("status_rules", {}) for team in raw for actor in team]
        sources.insert(0, self.game.status_rules)
        for i, rules in enumerate(sources):
            for key, rule in rules.items():
                if any(key in prev and prev[key] != rule for prev in sources[:i]):
                    raise BindError(f"原生状态 {key} 在当前对局存在冲突定义。")
        projection = SimpleNamespace(status_rules=ChainMap(*reversed(sources)))

        def translate(actor):
            pack = self.pack if pack_for is None else pack_for(actor)
            compiler = Native(self.game, pack=pack)
            compiler.scope = Scope(projection, pack=pack)

            def walk(value, owner="Character"):
                if isinstance(value, (list, tuple)):
                    return type(value)(walk(v, owner) for v in value)
                if not isinstance(value, dict):
                    return value
                if isinstance(value.get("operation"), dict) and "plscript" in value["operation"]:
                    return compiler.entry(value, owner=owner)
                # Native constants are opaque. They can legally resemble authored data.
                if "literal" in value or value.get("op") == "program":
                    return value
                return {
                    k: walk(v, "Dice" if k == "dice" else "Card" if k == "skills" else owner)
                    for k, v in value.items()
                }

            return walk(actor) if contains_script(actor) else actor

        return [[translate(actor) for actor in team] for team in raw]

    def deploy(self, rosters, *, pack_for=None):
        return self.game.deploy_rosters(self.prepare_rosters(rosters, pack_for=pack_for))


def contains_script(value):
    if isinstance(value, dict):
        if "literal" in value or value.get("op") == "program":
            return False
        operation = value.get("operation")
        if isinstance(operation, dict) and "plscript" in operation:
            return True
        return any(contains_script(v) for v in value.values())
    return isinstance(value, (list, tuple)) and any(contains_script(v) for v in value)
