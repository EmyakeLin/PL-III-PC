"""Lower a category-bound operation to native Entry tokens, not another gameplay VM."""

from __future__ import annotations

from collections import ChainMap
from types import SimpleNamespace

from entry import builtin_operations  # noqa: F401 - registers native expansions
from entry.compiler import compile_program, validate_damage_marker
from entry.pls.binding import BindError, Scope


def literal(v):
    # Do not let a status called DRAW, STORE or $self become an instruction.
    return {"literal": v}


def local(key):
    return {"local": key}


class Native:
    def __init__(self, game, *, pack=None, community=False):
        self.game = game
        self.pack = pack
        self.community = community
        self.scope = Scope(game, pack=pack, community=community)

    def entry(self, raw, *, runs=None, owner="dynamic"):
        """Compile once before registering any hooks."""
        op = raw["operation"]
        if not isinstance(op, dict) or "plscript" not in op:
            return raw
        if set(op) - {"plscript", "runs", "choices", "damage_part"}:
            raise BindError("原生编译器尚不支持这些操作字段。")
        validate_damage_marker(op)
        from entry.pls.pipes import Compiler
        from pipeline.timings import check_trigger

        check_trigger(raw, community=self.community)
        if self.community and raw.get("trigger_type") == "event":
            if not self.pack:
                raise BindError("社区命名事件必须属于卡包")
            raw = {**raw, "trigger": f"{self.pack}.{raw['trigger']}"}

        if not isinstance(op.get("runs", {}), dict) or any(
            not isinstance(x, str) for x in op.get("runs", {}).values()
        ):
            raise BindError("公共段需要命名的单行文本")
        segments = {**(runs or {}), **op.get("runs", {})}
        if not isinstance(op["plscript"], str):
            raise BindError("PLScript 需要单行文本")
        for source in segments.values():
            tuple(self.scope.scan(source))
        if not isinstance(op.get("choices", {}), dict):
            raise BindError("需要具名固定选项")
        code = Compiler(self, segments, owner, op.get("choices")).build(op["plscript"])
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
            compiler = Native(self.game, pack=pack, community=self.community)
            compiler.scope = Scope(projection, pack=pack, community=self.community)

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
