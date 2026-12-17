"""Structured PLScript. Only control flow survives lowering. Leaves run in the native VM."""

import re
from dataclasses import dataclass

from entry.entry import EntryExecution, character_of
from entry.pls.binding import SELECT_SOURCE, TARGET_SELECTION, BindError, SyntaxIssue, separate
from entry.scheduling import DuelOffset, ScheduleTerms
from models.actions import actions
from models.observations import View, item_type, slot
from models.opcode import OpCode
from pipeline.timings import pipeline_triggers, resolve_wait as event_name


def lower(c, source):
    nodes = parse(c, source)
    if all(set(n) == {"code"} for n in nodes):
        return [v for n in nodes for v in n["code"]]
    return [{"flow": nodes, "pack": c.vm.pack}]


def parse(c, source, parents=(), loops=(), *, syntax_only=False):
    from entry.pls.pipes import VAR

    if not isinstance(source, str) or not source.strip() or len(source) > 8192 or len(source.splitlines(True)) != 1 or "\n" in source or "\r" in source:
        raise BindError("PLScript 需要单行输入。")
    if len(parents) > 32:
        raise BindError("公共段或选项嵌套过深")
    parts = [p.strip() for p in separate(source.strip().removesuffix("|"), r"(?<!\|)\|(?!\|)")]
    index = 0

    def tag(code, pos):
        for token in code:
            if isinstance(token, dict) and "interface" in token:
                token.update(pipe=pos, pack=c.vm.pack)
        return code

    def block(depth, loops):
        nonlocal index
        if depth + len(parents) > 64:
            raise BindError("分支与循环嵌套过深")
        out = []
        previous = None
        while index < len(parts):
            raw = parts[index]
            if raw in ("True:", "False:", "Check-End", "Loop-End"):
                break
            index += 1
            pos = index - 1
            c.steps += 1
            if c.steps > 1024:
                raise BindError("展开后管道过长")
            if raw.startswith("Check "):
                node = dict(test=tag(c.condition(raw[6:]), pos))
                incoming = c.bindings
                test = c.known(node["test"][:-1])
                exits = []
                while index < len(parts) and parts[index] in ("True:", "False:"):
                    branch = "yes" if parts[index] == "True:" else "no"
                    if branch in node:
                        raise SyntaxIssue("分支重复")
                    index += 1
                    c.bindings = incoming.copy()
                    if type(test) is bool and test != (branch == "yes"):
                        c.bindings.reachable = False
                    node[branch] = block(depth + 1, loops)
                    exits.append(c.bindings)
                if len(node) == 1 or index == len(parts) or parts[index] != "Check-End":
                    raise SyntaxIssue("Check 缺少分支或 Check-End")
                if ("yes" not in node and test is not False) or ("no" not in node and test is not True):
                    exits.append(incoming)
                c.join(exits)
                index += 1
                out.append(node)
                previous = None
                continue
            if m := re.fullmatch(r"Loop \[(.+)\](?: -> (" + VAR + "))?", raw):
                code, kind = c.expression(m[1])
                element = item_type(kind)
                if not syntax_only and not element and slot(kind) != "Val":
                    raise BindError("Loop 需要次数或列表")
                count = c.known(code)
                if isinstance(code[-1], dict) and code[-1].get("interface") == "list":
                    count = code[-1]["arity"]
                guaranteed = type(count) in (int, float) and count > 0
                exits = [] if guaranteed else [c.bindings]
                c.bindings = c.bindings.copy()
                # A later iteration can see values changed during the first.
                c.bindings.constants.clear()
                if count == 0:
                    c.bindings.reachable = False
                bind = c.assign([{"local": "_item"}], element or "int", m[2]) if m[2] else []
                body = block(depth + 1, (*loops, exits))
                c.join([*exits, c.bindings])
                if index == len(parts) or parts[index] != "Loop-End":
                    raise SyntaxIssue("缺少 Loop-End")
                index += 1
                out.append(dict(items=tag(code, pos), bind=tag(bind, pos), body=body))
                previous = None
                continue
            text, *guards = separate(raw, r" If ")
            if len(guards) > 1:
                raise SyntaxIssue("一节只能附加一个 If 条件")
            guard = tag(c.condition(guards[0]), pos) if guards else None
            if guard:
                skipped = c.bindings
                test = c.known(guard[:-1])
                c.bindings = skipped.copy()
                if test is False:
                    c.bindings.reachable = False
            kind = None
            if m := re.fullmatch(r"(Run|Choose) ([\w.-]+)", text):
                name = m[2]
                if text in parents:
                    raise BindError("公共段或选项不能递归调用")
                if syntax_only:
                    # Draft bodies are checked at their own locations, even if unused.
                    nodes = []
                elif m[1] == "Run":
                    if name not in c.runs:
                        raise BindError(f"未定义公共段 {name}")
                    nodes = parse(c, c.runs[name], parents + (text,), loops)
                else:
                    nodes = [dict(menu=menu(c, name, parents + (text,), loops))]
            elif text in ("Cancel", "Break", "Continue"):
                if text != "Cancel" and not loops and not syntax_only:
                    raise BindError(f"{text} 只能在循环内使用")
                if text != "Cancel" and loops:
                    loops[-1].append(c.bindings.copy())
                c.bindings.reachable = False
                nodes = [dict(control=text)]
            elif m := re.fullmatch(r"(On|Before|After) ([a-zA-Z]\w*(?:\.[a-zA-Z]\w*)*):?", text, re.ASCII):
                nodes = [] if syntax_only else [dict(wait=event_name(m[1], m[2], c.vm.pack, community=c.vm.community))]
            elif m := re.fullmatch(f"Get {SELECT_SOURCE} {TARGET_SELECTION}(?: -> ({VAR}))?", text):
                c.assign([], "Character", m[1])
                nodes = [dict(select=m[1] or "Inst")]
            else:
                code, kind = c.pipe(text, previous)
                nodes = [dict(code=tag(code, pos))]
            if guard:
                if test is not True:
                    c.join([skipped, c.bindings])
                out.append(dict(test=guard, yes=nodes))
                previous = None
            else:
                out.extend(nodes)
                previous = kind
        return out

    result = block(0, loops)
    if index != len(parts):
        raise SyntaxIssue("未配对的分支或循环")
    return result


def menu(c, name, parents, loops):
    spec = c.choices.get(name)
    if not isinstance(spec, dict) or set(spec) - {"title", "description", "optional", "options"}:
        raise BindError(f"需要固定选单 {name}")
    items = spec.get("options")
    if not isinstance(items, list) or not 1 <= len(items) <= 16 or type(spec.get("optional", False)) is not bool:
        raise BindError("选单需要 1 至 16 项")
    options, seen = [], set()
    incoming, exits = c.bindings, []
    for opt in items:
        if not isinstance(opt, dict) or set(opt) - {"id", "label", "description", "then"}:
            raise BindError("只接受固定选项")
        key, arm = opt.get("id"), opt.get("then")
        if not isinstance(key, str) or not key or key in seen:
            raise BindError("选项需要唯一编号")
        seen.add(key)
        if not isinstance(arm, dict) or set(arm) - {"plscript", "runs"} or not isinstance(arm.get("runs", {}), dict):
            raise BindError("选项需要 PLScript")
        if any(not isinstance(d.get(k, ""), str) for d, k in
               ((opt, "label"), (opt, "description"), (spec, "title"), (spec, "description"))):
            raise BindError("选项需要固定文本")
        old = c.runs
        c.runs = {**old, **arm.get("runs", {})}
        c.bindings = incoming.copy()
        try:
            body = parse(c, arm.get("plscript"), parents, loops)
            exits.append(c.bindings)
        finally:
            c.runs = old
        options.append({**opt, "then": body})
    # Declining an optional menu does not execute the continuation.
    c.join(exits)
    return {**spec, "options": options}


@dataclass(frozen=True)
class Flow:
    nodes: tuple
    pack: str

    @classmethod
    def compile(cls, spec):
        from entry.compiler import compile_program

        def build(nodes):
            def convert(k, v):
                if k in ("code", "bind", "test", "items"):
                    if k in ("test", "items"):
                        v = v + [{"literal": "_input"}, "STORE"]
                    return compile_program(v)
                if k in ("body", "yes", "no"):
                    return build(v)
                if k == "menu":
                    return {**v, "options": [{**a, "then": build(a["then"])} for a in v["options"]]}
                return v
            return tuple({k: convert(k, v) for k, v in n.items()} for n in nodes)

        return cls(build(spec["flow"]), spec.get("pack"))

    def start(self, ctx, entry, scope, observation):
        Cursor(entry, scope, self.pack, list(reversed(self.nodes)), observation).run(ctx)


@dataclass
class Repeat:
    node: dict
    values: object
    index: int = 0


@dataclass(frozen=True)
class Match:
    field: str
    obj: object

    def evaluate(self, source, event):
        return event.get(self.field) is self.obj


@dataclass
class Cursor:
    entry: object
    scope: dict
    pack: str
    todo: list
    observation: object
    remaining: int = 16384
    selected: object = None

    def run(self, ctx):
        from entry.program import run_program

        actor = character_of(self.entry.owner)

        def execute(program):
            run_program(ctx, self.entry, program, local_scope=self.scope, observation=self.observation)

        while self.todo:
            self.remaining -= 1
            if self.remaining < 0:
                raise BindError("脚本执行步数已达上限")
            if (actor and not actor.is_alive) or (ctx.executions and ctx.executions[-1].cancelled):
                return
            n = self.todo.pop()
            with ctx.binding(**({"target": self.selected} if self.selected else {})):
                if isinstance(n, Repeat):
                    if n.index == len(n.values):
                        continue
                    self.scope["_item"] = n.values[n.index]
                    n.index += 1
                    self.todo.append(n)
                    execute(n.node["bind"])
                    self.todo.extend(reversed(n.node["body"]))
                elif "code" in n:
                    execute(n["code"])
                elif "test" in n:
                    execute(n["test"])
                    self.todo.extend(reversed(n.get("yes" if self.scope.pop("_input") else "no", ())))
                elif "items" in n:
                    execute(n["items"])
                    items = self.scope.pop("_input")
                    if type(items) in (int, float) and 0 <= items <= 8192 and int(items) == items:
                        items = range(1, int(items) + 1)
                    elif not isinstance(items, tuple) or len(items) > 8192:
                        raise BindError("循环需要非负整数或列表，上限 8192")
                    self.todo.append(Repeat(n, items))
                elif "control" in n:
                    if n["control"] == "Cancel":
                        self.todo.clear()
                        return
                    while self.todo and not isinstance(self.todo[-1], Repeat):
                        self.todo.pop()
                    if n["control"] == "Break":
                        self.todo.pop()
                elif "menu" in n:
                    spec = n["menu"]
                    ctx.push({**spec, "options": [{**o, "then": Resume(self, o["then"])} for o in spec["options"]]})
                    ctx.execute_op(OpCode.CHOOSE_OPTION)
                    return
                elif "select" in n:
                    target, card = ctx.event.get("target"), ctx.event.get("card")
                    view = View(actor.player, self.pack)
                    if not getattr(target, "is_alive", False) and card is not None:
                        target = actions()["SelectSkillTarget"].execute(ctx, view, card, ())
                        if target is None:
                            live = [c for p in ctx.game.players if p is not actor.player
                                    for c in view.read(p, "AliveCharacters")]
                            if live:
                                ctx.stack.extend((live, dict(title="选择目标", then=Resume(self, dest=n["select"]))))
                                ctx.execute_op(OpCode.CHOOSE_CHARACTER)
                                return
                    self.selected = self.scope[n["select"]] = target if getattr(target, "is_alive", False) else None
                elif "wait" in n:
                    mode, event = n["wait"]
                    tests = ()
                    field = pipeline_triggers()[event] if mode == "pipeline" else None
                    if field == "duel":
                        tests = (DuelOffset(1, ctx.event.get("duel") if event.endswith("_start") else None),)
                    elif field == "player":
                        tests = (Match(field, actor.player),)
                    elif field:
                        if ctx.event.get(field) is None:
                            field = "card" if field == "die" and ctx.event.get("card") is not None else "source"
                        tests = (Match(field, actor if field == "source" else ctx.event[field]),)
                    terms = ScheduleTerms(event, mode, 0, None, 1, True, False, tests)
                    # A subsequent delivery starts a new event. Do not retain its predecessor.
                    self.observation = None
                    ctx.stack.extend((actor, ctx.event.get("target"), {}, terms, [Resume(self, waiting=True)]))
                    ctx.execute_op(OpCode.SCHEDULE_EFFECT)
                    return


@dataclass
class Resume:
    cursor: Cursor
    body: tuple = ()
    dest: str = ""
    waiting: bool = False
    used: bool = False

    def __call__(self, ctx):
        from entry.interfaces import Timing

        if self.used:
            return
        self.used = True
        cur = self.cursor
        if self.dest:
            cur.selected = cur.scope[self.dest] = ctx.event["chosen_character"]
        cur.todo.extend(reversed(self.body))
        if not self.waiting:
            key = "chosen_character" if self.dest else "chosen_option"
            cur.observation = Timing(cur.observation.player, {**cur.observation.fields, key: ctx.event[key]})
            # Choices keep their original observations, not the right to edit
            # already-consumed numeric bounds or shield settlements.
            with ctx.binding(value_ref=None, _shield_settlement=None):
                return cur.run(ctx)
        cur.selected = None
        execution = EntryExecution(cur.entry)
        execution.variables.update(cur.scope)
        cur.scope = execution.variables
        ctx.executions.append(execution)
        try:
            fields = ctx.event["observed"]
            cur.observation = Timing(character_of(cur.entry.owner).player, fields)
            with ctx.binding(execution=execution, target=fields.get("target", ctx.event.get("target"))):
                cur.run(ctx)
        finally:
            ctx.executions.pop()
