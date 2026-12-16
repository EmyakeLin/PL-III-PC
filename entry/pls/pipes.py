"""PLScript syntax. All member resolution, typing, actions and observations are native."""

import json
import re

from entry.interfaces import calculation
from entry.pls.binding import ROOTS, BindError, default_receiver, separate
from entry.pls.native import literal, local
from models.actions import MISSING, actions, require_slot
from models.observations import compatible, describe, item_type, slot, variable_type

VAR = r"(?:Val|Bool|Inst|List)(?:\d+|-[a-zA-Z][a-zA-Z0-9_]*)?"
OPS = [
    {"||": "OR"},
    {"&&": "AND"},
    {">=": "GE", "<=": "LE", "===": "IS", "==": "EQ", "!=": "NE", ">": "GT", "<": "LT"},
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
        return [x.strip() for x in text[1:-1].split(",")]
    return [text]


def instruction(kind, key="", arity=0, **fields):
    return {"interface": kind, "key": key, "arity": arity, **fields}


def math(op, *operands):
    t = calculation(op, [kind for _, kind in operands])
    return [token for tokens, _ in operands for token in tokens] + [instruction("math", op, len(operands))], t


class Compiler:
    def __init__(self, vm, runs, owner):
        self.vm = vm
        self.names = vm.scope
        self.runs = runs
        self.steps = 0
        self.types = {}
        self.owner = owner

    def ref(self, token, expected=None):
        if token in ROOTS:
            field, t = ROOTS[token]
            if token == "@O":
                t = self.owner
            result = [field]
        elif token in ("@G-A", "@S-A", "@T-A"):
            root = "@G" if token == "@G-A" else token[:2] + "-P"
            result, t = [ROOTS[root][0], instruction("group", token)], "list[Character]"
        elif token.endswith(".extract"):
            result, t = self.variable(token[:-8])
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
            raise BindError(f"无效变量 {dest}")
        name = dest or slot(typ)
        if name:
            require_slot(name, typ)
            if typ == "None" or (typ == "dynamic" and name.startswith("List")):
                typ = variable_type(name if name not in ("Val", "Bool", "Inst", "List") else name + "1")
            self.types[name] = typ
        else:
            # A dynamic result may replace any bare slot. Keep only what the
            # slot itself guarantees until the VM sees the actual value.
            for candidate in ("Val", "Bool", "Inst", "List"):
                self.types[candidate] = variable_type(candidate + "1")
        return rhs + [instruction("store", name or "", result=typ)]

    def expression(self, text, source=None):
        text = text.strip()
        if len(text) > 4096 or text.count(" ") > 1024:
            raise BindError("表达式过长")
        if re.fullmatch(r'"(?:[^"\\]|\\.)*"', text):
            return [literal(json.loads(text))], "str"
        for rank in OPS:
            matches = list(re.finditer(r"\s+(" + "|".join(re.escape(k) for k in rank) + r")\s+", text))
            if matches:
                m = matches[-1]
                return math(
                    rank[m[1]],
                    self.expression(text[: m.start()], source),
                    self.expression(text[m.end() :], source),
                )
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
        raise BindError(f"无法读取 {text}，字段需要 Get")

    def query(self, source, field):
        who, t = self.ref(source)
        model = item_type(t) or t
        group = bool(item_type(t))
        args = []
        if field.startswith("Status."):
            key, _, tail = field[7:].partition(" ")
            kind = "read"
            member = self.names.bind("Status." + key, model=model)
            if tail:
                for arg in tail.split(","):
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
            if not compatible("Character", model):
                raise BindError("Effect 需要角色")
            key, kind, result = symbol.key, "effect", "int"
        read = instruction(kind, key, len(args), pack=self.vm.pack, many=group, result=result)
        if group and slot(result) != "Val":
            result = f"list[{result}]"
        return who + [token for code, _ in args for token in code] + [read], result

    def action(self, name, receiver, inputs, *, full=False, delay=0):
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
        args = [token for code, _ in inputs for token in code]
        code = (
            who
            + args
            + [instruction("execute", name, len(inputs), pack=self.vm.pack, full=full, many=bool(element), delay=delay)]
        )
        return code, ("receipt", spec.result) if not delay and not element and spec.result else None

    def operate(self, text):
        head, *target = separate(text, r"\s+->\s+")
        if len(target) > 1:
            raise BindError("Operate 只能指定一个接收对象")
        name, _, tail = head.partition(" ")
        spec = actions().get(name)
        if not spec:
            raise BindError(f"未声明的操作 {name}")
        fields = spec.inputs
        args = separate(tail, r",") if tail.strip() else []
        prepared = []
        for i, raw in enumerate(args):
            token = raw.strip()
            p = fields[i][1] if i < len(fields) else None
            if token.startswith("Effect."):
                key = self.names.bind(token).key
                prepared.append(([literal(key)], "Effect"))
            elif p and token in p.accepted_values():
                prepared.append(([literal(token)], "str"))
            else:
                prepared.append(self.expression(token))
        return self.action(name, target[0].strip() if target else None, prepared)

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
        if m := re.fullmatch(r"Apply (.+?)\s+(\[[+-].+\]|[+-].+?) -> (\S+)(?: After Turn \+([1-9][0-9]{0,3}))?", text):
            names, signs = split_items(m[1]), split_items(m[2])
            if len(names) != len(signs):
                raise BindError("效果与增减量不对应")
            changes = []
            for k, x in zip(names, signs):
                if not x or x[0] not in "+-":
                    raise BindError("需要增减符号")
                amount = self.number(x[1:])
                if x[0] == "-":
                    amount = math("SUB", ([0], "int"), amount)
                changes.append((([literal(self.names.bind(k).key)], "Effect"), amount))

            steps = [self.action("Status", m[3], change, delay=int(m[4] or 0)) for change in changes]
            return [token for code, _ in steps for token in code], steps[0][1] if len(steps) == 1 else None
        if m := re.fullmatch(r"(Spend(?::Full)?|Transfer) (\S+) (\S+) (.+?)(?: -> (\S+))?", text):
            effect = ([literal(self.names.bind(m[3]).key)], "Effect")
            if m[1] == "Transfer":
                if not m[5]:
                    raise BindError("转移缺少接收者")
                amount = self.query(m[2], m[3]) if m[4] == "All" else self.number(m[4])
                return self.action("TransferStatus", m[5], [self.ref(m[2]), effect, amount])
            if m[5]:
                raise BindError("消耗没有接收者")
            amount = ([literal("all")], "str") if m[4] == "All" else self.number(m[4])
            return self.action("SpendStatus", m[2], [effect, amount], full=m[1] == "Spend:Full")
        if text.startswith("Operate "):
            return self.operate(text[8:].strip())
        if m := re.fullmatch(r"Set Status\.(\S+) = (.+) -> (\S+)", text):
            key = m[1]
            variable_type(key)
            who, model = self.ref(m[3])
            describe(model, key)
            value, t = self.expression(m[2])
            require_slot(key, t)
            return who + value + [instruction("memory", key, 1, pack=self.vm.pack)], None
        if m := re.fullmatch(r"Set (" + VAR + r")(?: = (.+))?", text):
            return self.assign(*self.expression(m[2] or "None"), m[1]), None
        base, sep, dest = text.partition(" -> ")
        if sep and not re.fullmatch(VAR, dest):
            raise BindError("接收变量名无效")
        if base == "Log" or base.startswith("Log "):
            if not isinstance(previous, tuple) or previous[0] != "receipt":
                raise BindError("Log 需要紧跟可读取单个结果的动作")
            if base != "Log":
                if dest:
                    raise BindError("Log 只能有一个接收变量")
                dest = base[4:].strip()
            rhs, t = [local("_result")], previous[1]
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
            if not re.search(r"\s(?:[-+*/]|[<>=!]+|\|\||&&|\?\?)\s", base):
                raise BindError("无法识别的管道节")
            rhs, t = self.expression(base)
        return self.assign(rhs, t, dest), "bare" if not dest and slot(t) == "Val" else None

    def build(self, source, ancestors=()):
        if (
            not isinstance(source, str)
            or not source.strip()
            or len(source) > 8192
            or "\n" in source
            or "\r" in source
        ):
            raise BindError("PLScript 需要单行输入。")
        if len(ancestors) > 32:
            raise BindError("公共段嵌套过深。")
        # Unknown categories or members fail even inside branches that will not run.
        tuple(self.names.scan(source))
        parts = separate(source.strip().removesuffix("|"), r"(?<!\|)\|(?!\|)")
        index = 0

        def block(depth=0):
            nonlocal index
            if depth > 64:
                raise BindError("分支与循环嵌套过深")
            out = []
            previous = None
            while index < len(parts):
                raw = parts[index].strip()
                if raw in ("True:", "False:", "Check-End", "Loop-End"):
                    break
                index += 1
                self.steps += 1
                if self.steps > 1024:
                    raise BindError("管道过长。")
                if raw.startswith("Check "):
                    test = self.condition(raw[6:])
                    yes = no = None
                    while index < len(parts) and parts[index].strip() in ("True:", "False:"):
                        label = parts[index].strip()
                        index += 1
                        if label == "True:" and yes is None:
                            yes = block(depth + 1)
                        elif label == "False:" and no is None:
                            no = block(depth + 1)
                        else:
                            raise BindError("分支重复。")
                    if (yes is no is None) or index == len(parts) or parts[index].strip() != "Check-End":
                        raise BindError("Check 缺少分支或 Check-End。")
                    index += 1
                    out += test + [yes or [], no or [], "IF_ELSE"]
                    previous = None
                    continue
                if m := re.fullmatch(r"Loop \[(" + VAR + r")\] -> (" + VAR + ")", raw):
                    items, kind = self.variable(m[1])
                    element = item_type(kind)
                    if not element:
                        raise BindError("Loop 需要列表")
                    bind = self.assign(["$event.item"], element, m[2])
                    loop = block(depth + 1)
                    if index == len(parts) or parts[index].strip() != "Loop-End":
                        raise BindError("缺少 Loop-End")
                    index += 1
                    out += items + [bind + loop, "EACH"]
                    previous = None
                    continue
                text, *guards = separate(raw, r" If ")
                if len(guards) > 1:
                    raise BindError("一节只能附加一个 If 条件")
                sep = bool(guards)
                guard = guards[0] if guards else ""
                condition = self.condition(guard) if sep else None
                if text.startswith("Run "):
                    name = text[4:].strip()
                    if name not in self.runs or name in ancestors:
                        raise BindError("公共段未定义或递归调用。")
                    code = self.build(self.runs[name], ancestors + (name,))
                    kind = None
                else:
                    code, kind = self.pipe(text, previous)
                if sep:
                    out += condition + [code, "WHEN"]
                    previous = None
                else:
                    out += code
                    previous = kind
            return out

        result = block()
        if index != len(parts):
            raise BindError("未配对的分支或循环。")
        return result
