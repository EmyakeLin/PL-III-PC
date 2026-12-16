"""Native typed instructions used by Entry programs, including PLScript."""

import operator
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from functools import cached_property
from math import ceil, floor

from models.actions import actions, require_slot, store_memory
from models.observations import (
    ContractError,
    Event,
    View,
    checked,
    compatible,
    slot,
    value_type,
)


@dataclass
class Timing:
    """One invocation. Never use a previous event or a nested operation's receipt."""

    player: object
    fields: dict

    @cached_property
    def event(self):
        return Event.snapshot(self.fields)

    def view(self, pack, *, event=False):
        return View(self.player, pack, self.event if event else None)


# Pure scalar operators neither dispatch gameplay hooks nor touch current_op.
_NUMERIC = {
    "ADD": operator.add,
    "SUB": operator.sub,
    "MUL": operator.mul,
    "DIVIDE": operator.truediv,
    "MAX": max,
    "MIN": min,
    "GE": operator.ge,
    "GT": operator.gt,
    "LE": operator.le,
    "LT": operator.lt,
}
_UNARY = {
    "Round-Up": ceil,
    "Round-Down": floor,
    "Abs": abs,
    "Round": lambda n: int(Decimal(str(n)).to_integral_value(rounding=ROUND_HALF_UP)),
}


def calculation(op, types):
    if op in _NUMERIC or op in _UNARY:
        if len(types) != (1 if op in _UNARY else 2) or not all(
            compatible("number", t) and t != "None" for t in types
        ):
            raise ContractError(f"{op} 需要数值")
        return "bool" if op in ("GE", "GT", "LE", "LT") else "number"
    if len(types) != 2:
        raise ContractError(f"{op} 需要两个输入")
    a, b = types
    if op in ("AND", "OR"):
        if not all(t in ("bool", "dynamic") for t in types):
            raise ContractError("逻辑运算需要 Bool")
    elif op in ("EQ", "NE", "IS", "COALESCE"):
        if not (compatible(a, b) or compatible(b, a)):
            raise ContractError(f"{op} 不能混用 {a} 和 {b}")
        if op == "COALESCE":
            return b if a in ("dynamic", "None") else a
    else:
        raise ContractError(f"无效计算 {op}")
    return "bool"


def calculate(op, values):
    calculation(op, tuple(map(value_type, values)))
    if op in _UNARY:
        return _UNARY[op](*values)
    a, b = values
    if op in _NUMERIC:
        if op == "DIVIDE" and b == 0:
            raise ContractError("除数不能为零")
        return _NUMERIC[op](a, b)
    if op == "COALESCE":
        return b if a is None else a
    if op == "IS":
        return a is b
    if op == "AND":
        return a and b
    if op == "OR":
        return a or b
    return (a == b) if op == "EQ" else (a != b)


def read_many(view, group, category, key, args, result):
    values = []
    pools = set()
    for entity in group:
        if category == "effect":
            value = view.effect(entity, key)
            if entity.status_rules[key].get("pool") == "team":
                if entity.player in pools:
                    continue
                pools.add(entity.player)
        else:
            value = view.read(entity, key, *args)
        values.append(value)
    if slot(result) == "Val":
        return sum(v for v in values if v is not None)
    return tuple(values)


@dataclass(frozen=True)
class Interface:
    interface: str
    key: str = ""
    arity: int = 0
    result: str = "dynamic"
    pack: str = None
    many: bool = False
    full: bool = False
    delay: int = 0

    def __post_init__(self):
        if type(self.delay) is not int or not 0 <= self.delay <= 8192:
            raise ContractError("预约回合偏移无效")
        if self.delay and (self.interface != "execute" or self.key != "Status"):
            raise ContractError("仅支持预约施加效果")
        if type(self.arity) is not int or not 0 <= self.arity <= 64:
            raise ContractError("实参数量无效")

    def execute(self, vm, scope, timing):
        kind, key = self.interface, self.key
        args = tuple(reversed([vm.pop() for _ in range(self.arity)]))
        if kind == "math":
            vm.push(calculate(key, args))
            return
        receiver = vm.pop()
        if kind == "store":
            actual = value_type(receiver)
            dest = key or slot(self.result if self.result != "dynamic" else actual)
            if not dest or (not key and actual == "None" and self.result == "dynamic"):
                raise ContractError("空值需要显式指定接收变量")
            require_slot(dest, actual)
            scope[dest] = checked(receiver, self.result, dest)
            return
        if kind == "require":
            if receiver is None:
                raise ContractError(f"此时没有 {key}")
            vm.push(checked(receiver, key))
            return
        if kind == "memory":
            if not timing.view(self.pack).visible(receiver):
                raise ContractError("不能写入隐藏对象")
            store_memory(vm, timing.view(self.pack), receiver, key, args[0])
            return
        view = timing.view(self.pack, event=kind == "read" and key == "Event")
        if kind == "group":
            players = view.read(receiver, "Players") if key == "@G-A" else (receiver,)
            vm.push(tuple(c for p in players for c in view.read(p, "AliveCharacters") or ()))
        elif kind in ("effect", "read"):
            if self.many:
                value = read_many(
                    view, checked(receiver, "list[dynamic]") or (), kind, key, args, self.result
                )
            elif kind == "effect":
                value = view.effect(receiver, key)
            else:
                value = view.read(receiver, key, *args)
            vm.push(value)
        elif kind == "execute":
            action = actions().get(key)
            if action is None:
                raise ContractError(f"未声明操作 {key}")
            if self.delay:
                from entry.scheduling import after_turn
                return after_turn(vm, action, view, receiver, args, self.delay, self.many)
            scope["_result"] = action.execute(vm, view, receiver, args, full=self.full, many=self.many)
        else:
            raise ContractError(f"未知原生接口 {kind}")
