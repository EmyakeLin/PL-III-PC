"""Opt-in signatures owned by the native handlers. No opcode dispatch on queries."""

from dataclasses import dataclass
from functools import lru_cache
from types import MappingProxyType

from models.observations import (
    ContractError,
    TurnMemory,
    checked,
    compatible,
    memory_key,
    slot,
    spelling,
    value_type,
    variable_type,
)
from models.opcode import OpCode


def action(owner, *arguments, result="number", receipt="result", defaults=()):
    def declare(fn):
        fn.__action__ = (owner, arguments, result, receipt, defaults)
        return fn

    return declare


@dataclass(frozen=True)
class Action:
    opcode: OpCode
    owner: str
    arguments: tuple
    result: str
    receipt: str
    defaults: tuple

    def check(self, receiver, arguments):
        if (
            not compatible(self.owner, receiver)
            or len(arguments) != len(self.arguments)
            or not all(compatible(t, actual) for t, actual in zip(self.arguments, arguments))
        ):
            raise ContractError(f"{spelling(self.opcode.name)} 需要 {self.owner} 和 {self.arguments}")

    def execute(self, vm, target, values, *, full=False):
        self.check(value_type(target), tuple(map(value_type, values)))
        if target is None or any(v is None for v in values):
            raise ContractError(f"{self.opcode.name} 缺少对象或实参")
        for expected, value in zip(self.arguments, values):
            if expected == "int" and type(value) is not int:
                raise ContractError(f"{self.opcode.name} 需要整数")
        options = {}
        if self.opcode is OpCode.SPEND_STATUS:
            options["require_full"] = full
            if values[-1] != "all" and (type(values[-1]) is not int or values[-1] < 0):
                raise ContractError("消耗量须为非负整数或 All")
        if self.opcode == OpCode.DAMAGE:
            die = vm.event.get("die")
            result = vm.deal_damage(
                vm.event.get("source"),
                target,
                values[0],
                attack_type=die.type if die is not None else "none",
                damage_part=vm.event.get("damage_part", False),
                result_field=self.receipt,
            )
            return checked(result, self.result, self.opcode.name)
        vm.stack.extend((target, *values, *self.defaults))
        result = vm.execute_op(self.opcode, result_field=self.receipt, **options)
        return checked(result, self.result, self.opcode.name)


@lru_cache(maxsize=1)
def actions():
    from models.opcodes import DISPATCH_TABLE, OPERANDS

    result = {}
    for opcode, handler in DISPATCH_TABLE.items():
        declaration = getattr(handler, "__action__", None)
        if not declaration:
            continue
        spec = Action(opcode, *declaration)
        name = spelling(opcode.name)
        if name in result or len(OPERANDS[opcode]) != 1 + len(spec.arguments) + len(spec.defaults):
            raise ContractError(f"{name} 的操作声明与原生签名不符")
        result[name] = spec
    return MappingProxyType(result)


def require_slot(name, actual):
    expected = name.split("-")[0].rstrip("0123456789")
    if slot(actual) and actual != "None" and expected != slot(actual):
        raise ContractError(f"{name} 无法接收 {actual}")


def store_memory(vm, receiver, key, value, pack):
    name = memory_key(key, pack)
    require_slot(key, value_type(value))
    value = checked(value, variable_type(key))
    if value_type(value) in ("Event", "TurnMemory"):
        raise ContractError("临时读取上下文不能跨词条保存")
    if isinstance(receiver, TurnMemory):
        opcode, receiver = OpCode.SET_TURN_STATE, receiver._holder
    else:
        opcodes = {
            "Character": OpCode.SET_CHARACTER_STATE,
            "Card": OpCode.SET_SKILL_STATE,
            "Dice": OpCode.SET_DIE_STATE,
            "SpeedDie": OpCode.SET_DIE_STATE,
        }
        opcode = opcodes.get(value_type(receiver))
        if opcode is None:
            raise ContractError("此对象不能保存记录")
    vm.stack.extend((receiver, name, value))
    vm.execute_op(opcode)
