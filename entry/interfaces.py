"""Native typed instructions used by Entry programs, including PLScript."""

import operator
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from functools import cached_property
from math import ceil, floor

from models.actions import Roster, actions, check_entity, require_slot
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

    def source(self, vm, pack=None):
        """The observed event can omit its source. The executing actor is a separate role."""
        if "source" not in self.fields:
            return None
        view = self.view(pack)
        # Snapshots omit unsupported values and normalize field names. A
        # second payload key spelled "Source" must not replace such a value.
        actor = checked(self.fields["source"], "Character", "Status.Source")
        if view.read(self.event, "Source") is not actor:
            raise ContractError("事件来源与观察快照不一致")
        check_entity(vm, view, actor)
        return actor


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
    elif op == "IN":
        from models.observations import item_type
        if not item_type(b) or not compatible(item_type(b), a):
            raise ContractError("in 需要匹配的列表")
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
    if op == "IN":
        return a in b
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
    pipe: int = 0
    duel: bool = False
    percent: bool = False
    keyword: str = ""
    credit: str = ""
    sign: str = ""
    position: int = None
    batch_size: int = 1

    def __post_init__(self):
        if type(self.delay) is not int or not 0 <= self.delay <= 8192:
            raise ContractError("预约回合偏移无效")
        if self.delay and self.interface != "execute":
            raise ContractError("只有操作能预约")
        if self.delay and self.credit == "@D":
            raise ContractError("延迟结算没有当前骰")
        if type(self.arity) is not int or not 0 <= self.arity <= 64:
            raise ContractError("实参数量无效")
        if type(self.batch_size) is not int or not 1 <= self.batch_size <= 8192:
            raise ContractError("预约操作数量无效")
        if self.batch_size > 1 and (not self.delay or not self.arity):
            raise ContractError("批量捕获需要有参数的预约操作")
        if self.interface == "event_source" and (self.key or self.arity):
            raise ContractError("事件来源不接受字段名或实参")

    def execute(self, vm, scope, timing):
        kind, key = self.interface, self.key
        if kind == "event_source":
            vm.push(timing.source(vm, self.pack))
            return
        args = tuple(reversed([vm.pop() for _ in range(self.arity * self.batch_size)]))
        if kind == "math":
            vm.push(calculate(key, args))
            return
        if kind == "list":
            vm.push(args)
            return
        if kind == "previous":
            if scope.get("_bare") != "Val":
                raise ContractError("紧邻上一步没有产生裸数值")
            return
        receiver = vm.pop()
        if kind == "adjust":
            from models.adjustment import adjust
            scope["_result"] = adjust(vm, timing.view(self.pack), key, self.sign, receiver)
            return
        if kind in ("insert", "remove", "find"):
            seq = list(checked(receiver, "list[dynamic]") or ())
            if kind == "find":
                vm.push(next((v for v in seq if v == args[0]), None))
                return
            if kind == "insert":
                if len(seq) >= 8192:
                    raise ContractError("列表过长")
                seq.insert(len(seq) if self.position is None else self.position, args[0])
            elif args[0] in seq:
                seq.remove(args[0])
            scope[key] = tuple(seq)
            return
        if kind == "expand":
            vm.push(checked(receiver, "list[dynamic]") or ())
            return
        if kind == "ids":
            handles = scope.setdefault("_ids", [])
            result = []
            for obj in receiver:
                if obj not in handles:
                    handles.append(obj)
                result.append(handles.index(obj) + 1)
            vm.push(tuple(result))
            return
        if kind == "instance":
            handles = scope.get("_ids", ())
            vm.push(handles[receiver - 1] if type(receiver) is int and 1 <= receiver <= len(handles) else None)
            return
        if kind == "store":
            actual = value_type(receiver)
            dest = key or slot(self.result if self.result != "dynamic" else actual)
            if not dest or (not key and actual == "None" and self.result == "dynamic"):
                raise ContractError("空值需要显式指定接收变量")
            require_slot(dest, actual)
            scope["_bare"] = dest if not key else None
            scope[dest] = checked(receiver, self.result, dest)
            return
        if kind == "require":
            if receiver is None:
                raise ContractError(f"此时没有 {key}")
            vm.push(checked(receiver, key))
            return
        if kind == "memory":
            timing.view(self.pack).write(vm, receiver, key, args[0])
            return
        view = timing.view(self.pack, event=kind == "read" and key == "Event")
        if kind == "group":
            players = view.read(receiver, "Players") if key == "@G-A" else (receiver,)
            # Only the target's team enters the current attack's target frame.
            group = tuple if key == "@T-A" else Roster
            vm.push(group(c for p in players for c in view.read(p, "AliveCharacters") or ()))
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
            options = dict(credit=self.credit, percent=self.percent, keyword=self.keyword)
            if self.delay:
                from entry.scheduling import after_turn
                batches = tuple(args[i * self.arity:(i + 1) * self.arity] for i in range(self.batch_size))
                return after_turn(vm, action, view, receiver, batches, self.delay, self.many, self.duel, **options)
            scope["_result"] = action.execute(vm, view, receiver, args, full=self.full, many=self.many, **options)
        else:
            raise ContractError(f"未知原生接口 {kind}")
