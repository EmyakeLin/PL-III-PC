"""PLScript syntax. All member resolution, typing, actions and observations are native."""

import json
import re
from dataclasses import dataclass

from entry.interfaces import calculation
from entry.pls.binding import GROUP_ROOTS, ROOTS, BindError, SyntaxIssue, default_receiver, separate, separators
from entry.pls.native import literal, local
from models.actions import MISSING, actions, activation_action, require_slot
from models.observations import check_write, compatible, effect_type, item_type, slot, slot_type

VAR = r"(?:Val|Bool|Inst|List)(?:\d+|-[a-zA-Z][a-zA-Z0-9_]*)?"
OPS = [
    {"||": "OR"},
    {"&&": "AND"},
    {"in": "IN", ">=": "GE", "<=": "LE", "===": "IS", "==": "EQ", "!=": "NE", ">": "GT", "<": "LT"},
    {"??": "COALESCE"},
    {"+": "ADD", "-": "SUB"},
    {"*": "MUL", "/": "DIVIDE"},
]
NUMBER = r"-?\d+(?:\.\d+)?"


def constant(code):
    if len(code) != 1:
        return MISSING
    item = code[0]
    if isinstance(item, dict):
        return item.get("literal", MISSING)
    return MISSING if isinstance(item, str) else item


def split_items(t):
    text = t.strip()
    if text.startswith("[") and text.endswith("]"):
        return [x.strip() for x in separate(text[1:-1], ",")]
    return [text]


def instruction(kind, key="", arity=0, **fields):
    return {"interface": kind, "key": key, "arity": arity, **fields}


def math(op, *operands):
    t = calculation(op, [kind for _, kind in operands])
    return [token for tokens, _ in operands for token in tokens] + [instruction("math", op, len(operands))], t


@dataclass
class Bindings:
    types: dict
    constants: dict
    reachable: bool = True

    def copy(self):
        return Bindings(self.types.copy(), self.constants.copy(), self.reachable)


class Compiler:
    def __init__(self, vm, runs, owner, choices=None):
        self.choices = choices or {}
        self.vm = vm
        self.names = vm.scope
        self.runs = runs
        self.steps = 0
        self.bindings = Bindings({}, {})
        self.owner = owner

    @property
    def types(self):
        return self.bindings.types

    def join(self, paths):
        """Only variables present on every path reaching here can be read."""
        live = [state for state in paths if state.reachable]
        if not live:
            self.bindings.reachable = False
            return
        common = live[0].copy()
        for state in live[1:]:
            for name, typ in tuple(common.types.items()):
                if name not in state.types:
                    del common.types[name]
                elif state.types[name] != typ:
                    common.types[name] = slot_type(name)
                if name in common.constants and state.constants.get(name, MISSING) != common.constants[name]:
                    del common.constants[name]
        self.bindings = common

    def known(self, code):
        if len(code) == 1 and isinstance(code[0], dict) and "local" in code[0]:
            return self.bindings.constants.get(code[0]["local"], MISSING)
        return constant(code)

    def ref(self, token, expected=None):
        if token in ROOTS:
            field, t = ROOTS[token]
            if token == "@O":
                t = self.owner
            if isinstance(field, tuple):
                result, t = self.query(*field)
            else:
                result = [field if field.startswith("$") else instruction(field, result=t)]
        elif token in GROUP_ROOTS:
            result, _ = self.ref(GROUP_ROOTS[token])
            result.append(instruction("group", token))
            t = "list[Character]"
        elif token.endswith(".extract"):
            result, t = self.variable(token[:-8])
            result.append(instruction("expand"))
            if not item_type(t):
                raise BindError("只有 List 能展开")
        elif token.startswith("Inst"):
            result, t = self.variable(token)
        else:
            raise BindError(f"无效对象 {token}")
        if expected and not compatible(expected, t):
            raise BindError(f"{token} 是 {t}，此处需要 {expected}")
        return result, t

    def variable(self, name):
        if not re.fullmatch(VAR, name) or name not in self.types:
            raise BindError(f"未定义变量 {name}")
        return [local(name)], self.types[name]

    def assign(self, rhs, typ, dest):
        if dest and not re.fullmatch(VAR, dest):
            raise SyntaxIssue(f"无效变量 {dest}")
        name = dest or slot(typ)
        if name:
            require_slot(name, typ)
            if typ == "None" or (typ == "dynamic" and name.startswith("List")):
                typ = slot_type(name)
            known = self.known(rhs)
            if type(known) in (int, float, bool):
                self.bindings.constants[name] = known
            else:
                self.bindings.constants.pop(name, None)
            self.types[name] = typ
        else:
            # A dynamic result may replace any bare slot. Keep only what the
            # slot itself guarantees until the VM sees the actual value.
            for candidate in ("Val", "Bool", "Inst", "List"):
                self.types[candidate] = slot_type(candidate)
                self.bindings.constants.pop(candidate, None)
        return rhs + [instruction("store", name or "", result=typ)]

    def expression(self, text, source=None):
        text = text.strip()
        if len(text) > 4096 or text.count(" ") > 1024:
            raise BindError("表达式过长")
        if re.fullmatch(r'"(?:[^"\\]|\\.)*"', text):
            return [literal(json.loads(text))], "str"
        for rank in OPS:
            matches = list(separators(text, r"\s+(" + "|".join(re.escape(k) for k in rank) + r")\s+"))
            if matches:
                m = matches[-1]
                return math(
                    rank[m[1]],
                    self.expression(text[: m.start()], source),
                    self.expression(text[m.end() :], source),
                )
        if text.startswith("[") and text.endswith("]"):
            items = [self.expression(x) for x in separate(text[1:-1], ",")] if text[1:-1].strip() else []
            kinds = {t for _, t in items}
            kind = kinds.pop() if len(kinds) == 1 else "dynamic"
            return [v for code, _ in items for v in code] + [instruction("list", arity=len(items))], f"list[{kind}]"
        if re.fullmatch(NUMBER, text):
            return [float(text) if "." in text else int(text)], "number" if "." in text else "int"
        if text in ("True", "False"):
            return [text == "True"], "bool"
        if text == "None":
            return [None], "None"
        if re.fullmatch(VAR, text):
            return self.variable(text)
        if text.startswith("@"):
            return self.ref(text)
        if source:
            return self.query(source, text)
        raise SyntaxIssue(f"无法读取 {text}，字段需要 Get")

    def query(self, source, field):
        who, t = self.ref(source)
        model = item_type(t) or t
        group = bool(item_type(t))
        if field in ("Char.List", "Char.List:ID"):
            if not group or model != "Character":
                raise BindError("Char.List 需要角色群体")
            if field.endswith(":ID"):
                return who + [instruction("ids")], "list[int]"
            return who, t
        args = []
        if field.startswith("Status."):
            key, _, tail = field[7:].partition(" ")
            kind = "read"
            member = self.names.bind("Status." + key, model=model)
            if tail:
                for arg in separate(tail, ","):
                    arg = arg.strip()
                    if arg.startswith("Effect."):
                        args.append(([literal(self.names.bind(arg).key)], "str"))
                    else:
                        args.append(self.expression(arg))
            if member:
                member.check([typ for _, typ in args])
            result = member.result if member else "dynamic"
        else:
            symbol = self.names.bind(field)
            key, kind, result = symbol.key, "effect", effect_type(model)
        read = instruction(kind, key, len(args), pack=self.vm.pack, many=group, result=result)
        if group and slot(result) != "Val":
            result = f"list[{result}]"
        return who + [token for code, _ in args for token in code] + [read], result

    def action(self, name, receiver, inputs, *, full=False, delay=0, **options):
        spec = actions().get(name)
        if spec is None:
            raise BindError(f"未声明的操作 {name}")
        if receiver is None and spec.owner:
            receiver = default_receiver(spec.owner)
            if not receiver:
                raise BindError(f"{name} 需要用 -> 指定 {spec.owner}")
        who, model = self.ref(receiver) if receiver else ([None], None)
        element = item_type(model) if model else None
        types = [t for _, t in inputs]
        constants = [constant(code) for code, _ in inputs]
        spec.check(element or model, types, constants, source=True)
        spec.check_modifiers(full=full, credit=options.get("credit"), keyword=options.get("keyword"),
                             percent=options.get("percent"))
        args = [token for code, _ in inputs for token in code]
        code = (
            who
            + args
            + [instruction("execute", name, len(inputs), pack=self.vm.pack, full=full, many=bool(element), delay=delay, **options)]
        )
        return code, ("receipt", spec.result) if not delay and not element and spec.result else None

    def operate(self, text, **options):
        if match := re.fullmatch(r"(.+) Credit (@D|[A-Za-z][a-zA-Z0-9_]*)", text):
            text, options["credit"] = match.groups()
        head, *target = separate(text, r"\s+->\s+")
        if re.search(r"\s+->$", text):
            raise SyntaxIssue("Operate 的 -> 后缺少接收对象")
        if len(target) > 1 or (target and not re.fullmatch(r"\S+", target[0].strip())):
            raise SyntaxIssue("Operate 只能指定一个接收对象")
        name, _, tail = head.partition(" ")
        spec = actions().get(name)
        if not spec:
            key = self.names.effects.activation(name)
            if tail:
                raise BindError("激活关键词不接收额外实参")
            return self.action(activation_action(), target[0].strip() if target else "@T",
                               [([literal(key)], "Effect")], keyword=name, **options)
        fields = spec.inputs
        args = separate(tail, r",") if tail.strip() else []
        prepared = []
        for i, raw in enumerate(args):
            token = raw.strip()
            p = fields[i][1] if i < len(fields) else None
            if token.endswith("%MaxHP"):
                if i != spec.percentage_index():
                    raise BindError("该参数不接受生命百分比")
                options["percent"] = True
                token = token[:-6]
            if token.startswith("Effect."):
                key = self.names.bind(token).key
                prepared.append(([literal(key)], "Effect"))
            elif p and token in p.accepted_values():
                prepared.append(([literal(token)], "str"))
            else:
                prepared.append(self.expression(token))
        return self.action(name, target[0].strip() if target else None, prepared, **options)

    def condition(self, text):
        v, t = self.expression(text)
        if t not in ("bool", "dynamic"):
            raise BindError("条件必须产生 Bool")
        return v + [instruction("require", "bool")]

    def number(self, text):
        v, t = self.expression(text)
        if not compatible("number", t) or t == "None":
            raise BindError("此处需要数值")
        return v, t

    def pipe(self, text, previous):
        options = {}
        if m := re.fullmatch(r"((?:Apply|Operate) .+) After (Turn|Duel)\s*\+\s*([1-9]\d{0,3})", text):
            text = m[1]
            options.update(delay=int(m[3]), duel=m[2] == "Duel")
        if m := re.fullmatch(r"Publish ([a-zA-Z][a-zA-Z0-9_]*)", text):
            return self.action("Publish", None, [([literal(m[1])], "str")])
        if m := re.fullmatch(r"Adjust (\w+) ([+-]?)\s*(.+)", text):
            from models.adjustment import windows
            if m[1] not in windows():
                raise BindError("没有对应的数值结算窗口")
            value, _ = self.number(m[3])
            return value + [instruction("adjust", m[1], sign=m[2])], ("receipt", "number")
        if m := re.fullmatch(r"(Add-Item|Remove-Item)(?::(\d+))? (.+?) -> (" + VAR + ")", text):
            command, index, item, name = m.groups()
            who, group = self.variable(name)
            if not item_type(group) or (index and command == "Remove-Item"):
                raise BindError("需要列表，只有加入时可指定位置")
            value, kind = self.expression(item)
            if not compatible(item_type(group), kind):
                raise BindError("列表元素类型不符")
            return who + value + [instruction("insert" if command == "Add-Item" else "remove",
                                              name, 1, position=int(index) if index else None)], None
        if m := re.fullmatch(r"Apply (.+?)\s+(\[[+-].+\]|[+-].+?) -> (\S+)", text):
            names, signs = split_items(m[1]), split_items(m[2])
            if len(names) != len(signs):
                raise BindError("效果与增减量不对应")
            changes = []
            for k, x in zip(names, signs):
                if not x or x[0] not in "+-":
                    raise SyntaxIssue("需要增减符号")
                amount = self.number(x[1:])
                if x[0] == "-":
                    amount = math("SUB", ([0], "int"), amount)
                changes.append((([literal(self.names.bind(k).key)], "Effect"), amount))

            steps = [self.action("Status", m[3], change, **options) for change in changes]
            if options.get("delay") and len(steps) > 1:
                # All changes share one written target and deadline. Keep the
                # individual signature checks above, then capture that target once.
                first = steps[0][0]
                rest = [token for change in changes[1:] for code, _ in change for token in code]
                return first[:-1] + rest + [dict(first[-1], batch_size=len(steps))], None
            return [token for code, _ in steps for token in code], steps[0][1] if len(steps) == 1 else None
        if m := re.fullmatch(r"(Spend(?::Full)?|Transfer) (\S+) (\S+) (.+?)(?: -> (\S+))?", text):
            effect = ([literal(self.names.bind(m[3]).key)], "Effect")
            if m[1] == "Transfer":
                if not m[5]:
                    raise SyntaxIssue("转移缺少接收者")
                amount = self.query(m[2], m[3]) if m[4] == "All" else self.number(m[4])
                return self.action("TransferStatus", m[5], [self.ref(m[2]), effect, amount])
            if m[5]:
                raise SyntaxIssue("消耗没有接收者")
            amount = ([literal("all")], "str") if m[4] == "All" else self.number(m[4])
            return self.action("SpendStatus", m[2], [effect, amount], full=m[1] == "Spend:Full")
        if text.startswith("Operate "):
            return self.operate(text[8:].strip(), **options)
        if m := re.fullmatch(r"Set Status\.(\S+) = (.+) -> (\S+)", text):
            key = m[1]
            who, model = self.ref(m[3])
            value, t = self.expression(m[2])
            check_write(model, key, t)
            return who + value + [instruction("memory", key, 1, pack=self.vm.pack)], None
        if m := re.fullmatch(r"Set (" + VAR + r")(?: = (.+))?", text):
            return self.assign(*self.expression(m[2] or "None"), m[1]), None
        base, *destinations = separate(text, " -> ")
        if len(destinations) > 1:
            raise SyntaxIssue("只能指定一个接收变量")
        sep, dest = bool(destinations), next(iter(destinations), "")
        if sep and not re.fullmatch(VAR, dest):
            raise SyntaxIssue("接收变量名无效")
        prefix = []
        if previous == "dynamic" and (
            re.fullmatch(r"Round-Up|Round-Down|Round|Abs", base)
            or re.fullmatch(r"(?:Min|Max) [^,]+", base) or re.match(r"[+*/-] ", base)
        ):
            prefix = [instruction("previous")]
            previous = "bare"
        if base == "Log" or base.startswith("Log "):
            if not isinstance(previous, tuple) or previous[0] != "receipt":
                raise BindError("Log 需要紧跟可读取单个结果的动作")
            if base != "Log":
                if dest:
                    raise SyntaxIssue("Log 只能有一个接收变量")
                dest = base[4:].strip()
            rhs, t = [local("_result")], previous[1]
        elif base.startswith("Get-Instance:ID "):
            value, _ = self.number(base[16:])
            rhs, t = value + [instruction("instance")], "Character"
        elif m := re.fullmatch(r"Find (\S+) in (List[\w-]*)", base):
            who, group = self.variable(m[2])
            item, kind = self.expression(m[1])
            t = item_type(group)
            if not t or not compatible(t, kind):
                raise BindError("查找项和列表类型不符")
            rhs = who + item + [instruction("find", arity=1)]
            if t == "dynamic":
                t = kind
        elif m := re.fullmatch(r"Find (\S+) in (\S+)", base):
            rhs, t = self.query(m[2], m[1])
        elif m := re.fullmatch(r"Get (\S+) (.+)", base):
            field = m[2]
            if field.startswith("[") and field.endswith("]"):
                rhs, t = self.expression(field[1:-1], m[1])
            elif " ?? " in field:
                rhs, t = self.expression(field, m[1])
            else:
                rhs, t = self.query(m[1], field)
        elif m := re.fullmatch(r"(Min|Max) (.+)", base):
            args = split_items("[" + m[2] + "]")
            if len(args) == 1 and previous == "bare":
                args.insert(0, "Val")
            if len(args) != 2:
                raise BindError("省略的数值必须紧接上一步")
            rhs, t = math(m[1].upper(), *(self.number(a) for a in args))
        elif m := re.fullmatch(r"(Round-Up|Round-Down|Abs|Round)(?: (.+))?", base):
            if not m[2] and previous != "bare":
                raise BindError("省略的数值必须紧接上一步")
            rhs, t = math(m[1], self.number(m[2] or "Val"))
        else:
            if re.match(r"[+*/-] ", base):
                if previous != "bare":
                    raise BindError("省略的数值必须紧接上一步")
                base = "Val " + base
            if not re.search(r"\s(?:in|[-+*/]|[<>=!]+|\|\||&&|\?\?)\s", base):
                raise SyntaxIssue("无法识别的管道节")
            rhs, t = self.expression(base)
        implicit = None if dest else "dynamic" if t == "dynamic" else "bare" if slot(t) == "Val" else None
        return prefix + self.assign(rhs, t, dest), implicit

    def build(self, source):
        from entry.pls.flow import lower
        return lower(self, source)
