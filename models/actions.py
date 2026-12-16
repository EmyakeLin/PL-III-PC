"""Typed native signatures shared by operation discovery, lowering and execution."""

from dataclasses import dataclass, replace
from functools import lru_cache
from math import isfinite
from types import MappingProxyType

from models.observations import (
    ContractError,
    activation_keywords,
    checked,
    compatible,
    item_type,
    memory_key,
    slot,
    spelling,
    typename,
    value_type,
    variable_type,
)
from models.opcode import OpCode

MISSING = object()


class Roster(tuple):
    """Live roster at selection time. Its members are recipients, not attack targets."""


@dataclass(frozen=True)
class Parameter:
    kind: str
    receiver: bool = False
    default: object = MISSING
    choices: tuple = ()
    nullable: bool = False
    minimum: int | None = None
    domain: str = ""
    implicit: object = None

    def accepted_values(self):
        if self.domain == "zone":
            from player.card_space import CardSpace

            return tuple(CardSpace.__annotations__)
        return self.choices

    def accepts(self, actual):
        if actual == "None":
            return self.nullable
        if actual == "dynamic":
            return True
        return any(compatible(kind, actual) for kind in self.kind.split("|"))

    def validate(self, name, actual, value=MISSING):
        if not self.accepts(actual):
            raise ContractError(f"{name} 要求 {self.kind}，收到 {actual}")
        if value is MISSING or value is None:
            return
        if self.kind == "int" and type(value) is not int:
            raise ContractError(f"{name} 需要整数")
        if self.kind.startswith("list["):
            checked(value, self.kind, name)
        if type(value) is float and not isfinite(value):
            raise ContractError(f"{name} 需要有限数值")
        if self.accepted_values() and value not in self.accepted_values():
            raise ContractError(f"{name} 仅接受 {', '.join(map(str, self.accepted_values()))}")
        if self.minimum is not None and value < self.minimum:
            raise ContractError(f"{name} 不能小于 {self.minimum}")
        if self.domain == "divisor" and value == 0:
            raise ContractError("除数不能为零")
        if self.domain == "memory":
            variable_type(value)
        if self.domain == "spend" and value != "all" and (type(value) is not int or value < 0):
            raise ContractError("消耗量须为非负整数或 All")


def on(kind):
    return Parameter(kind, receiver=True)


def option(*choices, default=MISSING):
    return Parameter("str", choices=choices, default=default)


def implicit(factory):
    return Parameter("dynamic", implicit=factory)


def parameter(declaration):
    return declaration if isinstance(declaration, Parameter) else Parameter(typename(declaration))


class Internal(tuple):
    """Native stack signature whose operands require an engine-owned frame."""

    def __new__(cls, reason, *names, adjustment=None, listeners=()):
        obj = super().__new__(cls, names)
        obj.reason = reason
        obj.adjustment = adjustment
        obj.listeners = listeners
        return obj


class Signature(tuple):
    """Tuple of native operand names with their declarations in exactly VM stack order."""

    def __new__(cls, *, out=None, receipt="result", pushed=0, validate=None,
                memory=None, memory_state=None, adjustment=None, listeners=(),
                percentage=None, credit=False, activation=False, full=False, **fields):
        obj = super().__new__(cls, fields)
        obj.params = tuple(parameter(t) for t in fields.values())
        # The VM binds this operand to event.target. Other receivers (e.g.
        # player, slot, pool) are collections to map, never combat targets.
        obj.target_receiver = "target" in fields and obj.params[obj.index("target")].receiver
        obj.memory = memory
        obj.memory_state = memory_state
        if bool(memory) != bool(memory_state):
            raise ContractError("记录签名须同时声明所属类型和读取位置")
        obj.adjustment = adjustment
        obj.listeners = listeners
        obj.percentage, obj.credit, obj.activation, obj.full = percentage, credit, activation, full
        obj.result, obj.receipt, obj.pushed, obj.validate = out, receipt, pushed, validate
        if sum(p.receiver for p in obj.params) > 1:
            raise ContractError("一个操作只能指定一个接收对象")
        optional = False
        for p in obj.params:
            if p.receiver or p.implicit:
                continue
            if optional and p.default is MISSING:
                raise ContractError("可选输入必须位于必填输入之后")
            optional = p.default is not MISSING
        return obj


def check_entity(vm, view, value):
    """Do not give an operation a hidden instance or a handle from a different game."""
    if value is None:
        return
    if isinstance(value, (tuple, list)):
        for item in value:
            check_entity(vm, view, item)
        return
    kind = value_type(value)
    if kind in ("bool", "str", "int", "float", "Decimal"):
        return
    if not view.visible(value):
        raise ContractError("不能操作隐藏对象")
    if kind == "Game" and value is not vm.game:
        raise ContractError("对象不属于当前对局")
    if kind == "SkillCopy":
        check_entity(vm, view, value.owner)
    if (
        kind in ("Dice", "SpeedDie", "SkillDieTemplate", "SkillUse")
        and getattr(value, "card", None) is not None
    ):
        check_entity(vm, view, value.card)
    player = vars(value).get("player")
    if player is not None and all(player is not p for p in vm.game.players):
        raise ContractError("对象所属玩家不在当前对局")
    game = vars(value).get("game")
    if game is not None and game is not vm.game:
        raise ContractError("对象不属于当前对局")


@dataclass(frozen=True)
class Action:
    opcode: OpCode | None
    signature: Signature
    recipe: object = None
    word: object = None
    native_name: str = ""

    @property
    def owner(self):
        return next((p.kind for p in self.signature.params if p.receiver), None)

    @property
    def inputs(self):
        return tuple(
            (k, p) for k, p in zip(self.signature, self.signature.params) if not p.receiver and not p.implicit
        )

    @property
    def arguments(self):
        return tuple(p.kind for _, p in self.inputs)

    @property
    def result(self):
        return self.signature.result

    def percentage_index(self):
        for i, (field, param) in enumerate(self.inputs):
            if field == self.signature.percentage and param.kind == "number":
                return i
        raise ContractError("此操作不接受生命百分比")

    def check_modifiers(self, *, full=False, credit="", keyword="", percent=False):
        if full and not self.signature.full:
            raise ContractError("当前操作不支持足额支付")
        if percent:
            self.percentage_index()
        if keyword and not self.signature.activation:
            raise ContractError("需要激活操作")
        if credit and not self.signature.credit and not (keyword and credit == "@D"):
            raise ContractError("该操作不支持此归属")

    def check(self, receiver, arguments, literals=(), *, source=False):
        recipient = next((p for p in self.signature.params if p.receiver), None)
        if recipient is None:
            if receiver is not None:
                raise ContractError("此操作没有接收对象")
        elif receiver is None or not recipient.accepts(receiver):
            raise ContractError(f"操作需要 {self.owner}，收到 {receiver}")
        fields = self.inputs
        required = sum(p.default is MISSING for _, p in fields)
        if not required <= len(arguments) <= len(fields):
            raise ContractError(f"操作需要按顺序提供 {', '.join(k for k, _ in fields) or '零个参数'}")
        for i, (actual, (key, p)) in enumerate(zip(arguments, fields)):
            literal = literals[i] if literals else MISSING
            if source and (actual == "Effect") != (p.domain == "effect"):
                raise ContractError(f"{key} 的类别与原生效果参数不匹配")
            p.validate(key, "str" if actual == "Effect" else actual, literal)
            if p.domain == "memory" and literal is not MISSING:
                require_record(literal, arguments[-1])

    def bind(self, vm, view, receiver, values):
        self.check(
            value_type(receiver) if receiver is not None or self.owner else None, tuple(map(value_type, values)), values
        )
        for v in (receiver, *values):
            check_entity(vm, view, v)
        parts = iter(values)
        bound = {}
        for key, p in zip(self.signature, self.signature.params):
            if p.implicit:
                try:
                    bound[key] = p.implicit(vm)
                except ValueError as exc:
                    raise ContractError(str(exc)) from exc
                continue
            value = receiver if p.receiver else next(parts, p.default)
            if p.domain == "memory":
                validate_memory(value, values[-1])
                value = memory_key(value, view.pack)
            elif p.domain == "effect":
                view.effect(receiver, value)
            elif p.domain == "ability":
                rule = receiver.ability_rules.get(value)
                if rule is None or rule.get("studio_pack") not in (None, view.pack):
                    raise ContractError(f"未登记的能力 {value}")
            elif (
                p.domain == "form"
                and value is not None
                and value not in receiver.printed_data.get("forms", {})
            ):
                raise ContractError(f"卡牌没有形态 {value}")
            elif p.domain == "side" and not any(player.side == value for player in vm.game.players):
                raise ContractError("无效阵营")
            elif p.domain == "printing":
                if value_type(value) == "SkillDieTemplate":
                    value = value.card.dice[value.position - 1]
                else:
                    value = dict(type=value.type, level=value.level, roll_max=value.roll_max)
            elif p.domain == "card_data":
                value = value.data
            elif p.domain == "copy" and value_type(value) == "Card":
                from models.special_actions import SkillCopy

                value = SkillCopy(value.character, value.data)
            elif p.domain == "channel":
                value = vm.event.get(value)
                if not isinstance(value, list):
                    raise ContractError("当前时机没有可用的结算通道")
            bound[key] = value
        if self.signature.validate:
            try:
                self.signature.validate(vm, bound)
            except ValueError as exc:
                raise ContractError(str(exc)) from exc
        return tuple(bound.values())

    def execute(self, vm, view, receiver, values, *, full=False, many=False,
                credit="", percent=False, keyword="", recipe_entry=None):
        self.check_modifiers(full=full, credit=credit, percent=percent, keyword=keyword)
        if many:
            if not self.owner or not isinstance(receiver, (list, tuple)):
                raise ContractError("群体操作需要对象列表")
            targets = tuple(receiver)
            if any(target is None for target in targets):
                raise ContractError("群体操作需要具体对象")
        else:
            targets = (receiver,)
        # Validate the entire group before the first write. A later member can
        # change visibility during an earlier member's native BEFORE/AFTER hooks.
        def prepare(target):
            args = values
            if percent:
                index = self.percentage_index()
                if index >= len(values) or values[index] is None:
                    raise ContractError("生命百分比需要数值")
                amount = checked(values[index], "number") * view.read(target, "MaxHP") / 100
                args = (*values[:index], amount, *values[index + 1:])
                if self.opcode == OpCode.DAMAGE and len(args) < 3:
                    args = (*args, "none")
            operands = self.bind(vm, view, target, args)
            if self.opcode == OpCode.PUBLISH and view.pack:
                operands = (f"{view.pack}.{operands[0]}", *operands[1:])
            return operands

        batches = [prepare(target) for target in targets]
        options = {}
        if self.recipe:
            options["recipe_entry"] = recipe_entry
        if percent and self.opcode == OpCode.DAMAGE:
            options.update(percentage_damage=True, keep_fraction=True)
        if keyword or credit:
            from entry.entry import character_of
            owner = vm.executions[-1].entry.owner if vm.executions else vm.event.get("source")
            if credit == "@D":
                die = vm.event.get("die")
                if not die or character_of(die) is not character_of(owner):
                    raise ContractError("只能归属给本次己方来源骰")
                owner = die
            if keyword:
                for target in targets:
                    words = activation_keywords(target.status_rules[values[0]])
                    word = next((word for name, word in words if name == keyword), None)
                    if not word:
                        raise ContractError("状态没有登记此关键词")
                    options.update(activation_owner=owner, activation_kind=word)
            elif self.signature.credit:
                options.update({"damage_die": owner} if credit == "@D" else {"damage_cause": credit})
        if many and self.opcode and self.signature.target_receiver and not isinstance(receiver, Roster):
            # Enter the native target frame once for the entire ordered list.
            # BEFORE hooks may alter even the first recipient after preflight.
            def visit(ctx):
                target = ctx.event["target"]
                operands = prepare(target)
                if not (keyword and credit and ctx.range_blocks_target(target, die=owner)):
                    self.invoke(ctx, operands, full, **options)

            if targets:
                vm.eval_block([targets, [visit], OpCode.FOR_EACH_TARGET])
            return None
        result = None
        for i, operands in enumerate(batches):
            if vm.executions and vm.executions[-1].cancelled:
                break
            if i:
                operands = prepare(targets[i])
            if keyword and credit and vm.range_blocks_target(targets[i], die=owner):
                continue
            result = self.invoke(vm, operands, full, **options)
        return None if many else result

    def invoke(self, vm, operands, full, *, recipe_entry=None, **options):
        if self.recipe:
            result = self.run_recipe(vm, operands, recipe_entry)
        else:
            # The VM owns target protection, action authority, range checks,
            # cancellation, replacements and the receipt after AFTER listeners.
            if full:
                options["require_full"] = True
            mark = len(vm.stack)
            vm.stack.extend(operands)
            try:
                if self.word:
                    self.word(vm)
                    event = None
                else:
                    event = vm.execute_op(self.opcode, result_field=None, **options)
                if self.signature.pushed:
                    if len(vm.stack) == mark and (not event or event.get("result") is None):
                        return None
                    if len(vm.stack) != mark + self.signature.pushed:
                        raise ContractError(f"{self.native_name} 产生了意外的栈深度")
                    result = vm.stack[-1] if self.signature.pushed == 1 else tuple(vm.stack[mark:])
                else:
                    if len(vm.stack) != mark:
                        raise ContractError(f"{self.native_name} 没有平衡原生操作栈")
                    result = event.get(self.signature.receipt) if event else None
            finally:
                del vm.stack[mark:]
        return checked(result, self.result, self.native_name) if self.result else None

    def run_recipe(self, vm, operands, recipe_entry=None):
        from entry.program import run_program

        if recipe_entry is None and not vm.executions:
            raise ContractError("内建命令需要有效的词条调用")
        scope = dict(zip(self.signature, operands))
        code = _recipe_program(self.recipe, tuple(self.signature), self.signature.pushed)
        entry = recipe_entry if recipe_entry is not None else vm.executions[-1].entry
        run_program(vm, entry, code, local_scope=scope, delivery=recipe_entry is not None)
        outputs = tuple(scope.get(f"_return{i}") for i in range(self.signature.pushed))
        return outputs[0] if len(outputs) == 1 else outputs


@lru_cache(maxsize=None)
def _recipe_program(fn, names, count):
    from entry.compiler import compile_program

    consumed = len(fn.consumes)
    code = [{"local": k} for k in names[:consumed]] + fn(*[{"local": k} for k in names[consumed:]])
    for i in reversed(range(count)):
        code.extend(({"literal": f"_return{i}"}, "STORE"))
    return compile_program(code)


@lru_cache(maxsize=1)
def actions():
    from entry import builtin_operations  # noqa: F401 - registers native expansions
    from entry.commands import builtins
    from entry.stack_words import WORDS
    from models.opcodes import DISPATCH_TABLE, OPERANDS

    result = {}

    def add(key, spec):
        name = spelling(key)
        if name in result:
            raise ContractError(f"原生操作名冲突 {name}")
        result[name] = replace(spec, native_name=key)

    for opcode, contract in OPERANDS.items():
        if isinstance(contract, Signature):
            if opcode not in DISPATCH_TABLE:
                raise ContractError(f"{opcode.name} 缺少原生处理器")
            add(opcode.name, Action(opcode, contract))
    for key, fn in WORDS.items():
        if isinstance(fn.contract, Signature):
            add(key, Action(None, fn.contract, word=fn))
    for key, (sig, fn) in builtins.definitions.items():
        if key in OpCode.__members__:
            # A single-opcode shorthand shares the underlying action. Its
            # expansion orders the same arguments for the postfix VM.
            op = OpCode[key]
            values = [object() for _ in sig.parameters]
            expansion = fn(*values)
            if (
                expansion[-1] is not op
                or len(OPERANDS[op]) != len(values)
                or sorted(map(id, expansion[:-1])) != sorted(map(id, values))
            ):
                raise ContractError(f"同名内建命令 {key} 与原生操作签名不一致")
            continue
        if sig.return_annotation is sig.empty:
            continue
        fields = {k: parameter(t) for k, t in fn.consumes}
        for k, p in sig.parameters.items():
            if p.annotation is p.empty:
                raise ContractError(f"{key}.{k} 未声明类型")
            field = parameter(p.annotation)
            fields[k] = field if p.default is p.empty else replace(field, default=p.default)
        out = parameter(sig.return_annotation).kind if sig.return_annotation is not None else None
        contract = Signature(**fields, out=out, pushed=fn.outputs if out is not None else 0)
        add(key, Action(None, contract, fn))
    return MappingProxyType(result)


def activation_action():
    candidates = [name for name, op in actions().items() if op.signature.activation]
    if len(candidates) != 1:
        raise ContractError("激活操作未声明或冲突")
    return candidates[0]


def require_slot(name, actual):
    expected = name.split("-")[0].rstrip("0123456789")
    if slot(actual) and actual != "None" and expected != slot(actual):
        raise ContractError(f"{name} 无法接收 {actual}")


def require_record(name, actual):
    require_slot(name, actual)
    while item_type(actual):
        actual = item_type(actual)
    if actual in ("Event", "TurnMemory", "ValueBounds"):
        raise ContractError("临时读取上下文不能跨词条保存")


def transient(value):
    if isinstance(value, (tuple, list)):
        return any(map(transient, value))
    return value_type(value) in ("Event", "TurnMemory", "ValueBounds")


def validate_memory(key, value):
    require_slot(key, value_type(value))
    value = checked(value, variable_type(key))
    if transient(value):
        raise ContractError("临时读取上下文不能跨词条保存")
    return value


def store_memory(vm, view, receiver, key, value):
    return view.write(vm, receiver, key, value)
