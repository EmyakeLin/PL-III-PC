"""Typed game facts. Only native data declarations and deliberately pure projections
participate. Discovery never instantiates a model or evaluates a descriptor.
"""

import re
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from functools import cache
from inspect import signature
from types import MappingProxyType, UnionType
from typing import get_args

from loader import is_effect_id


class ContractError(ValueError):
    pass


def spelling(name):
    """One spelling for an engine identifier, independent of the owner or caller."""
    return "".join(p.upper() if p.lower() in ("id", "hp") else p.capitalize() for p in name.split("_"))


def typename(t):
    if isinstance(t, UnionType):
        return " | ".join(typename(part) for part in get_args(t) if part is not type(None))
    text = t.strip("'\"") if isinstance(t, str) else getattr(t, "__name__", str(t))
    if isinstance(t, type) and issubclass(t, Enum):
        return "str"
    return text.removesuffix(" | None")


def item_type(t):
    return t[5:-1] if t.startswith("list[") else None


def slot(t):
    if t in ("int", "float", "Decimal", "number"):
        return "Val"
    if t == "bool":
        return "Bool"
    if item_type(t):
        return "List"
    if t == "dynamic":
        return None
    return "Inst"


def compatible(expected, actual):
    if actual in ("dynamic", "None") or expected == "dynamic":
        return True
    if " | " in actual:
        return any(compatible(expected, t) for t in actual.split(" | "))
    if " | " in expected:
        return any(compatible(t, actual) for t in expected.split(" | "))
    if expected == actual or expected == "object":
        return True
    if actual == "object" and expected in _models:
        return True
    if slot(expected) == slot(actual) == "Val":
        return True
    if item_type(expected) and item_type(actual):
        return compatible(item_type(expected), item_type(actual))
    return actual in _models and expected in _models and issubclass(_models[actual], _models[expected])


def value_type(value):
    if value is None:
        return "None"
    if type(value) in (bool, int, float, str, Decimal):
        return type(value).__name__
    if isinstance(value, Enum):
        return "str"
    if isinstance(value, (tuple, list)):
        types = {value_type(i) for i in value if i is not None}
        return "list[" + (types.pop() if len(types) == 1 else "dynamic") + "]"
    for cls in type(value).__mro__:
        if _models.get(cls.__name__) is cls:
            return cls.__name__
    raise ContractError(f"{type(value).__name__} 不是可读取的对局对象")


def checked(value, expected, where="读取"):
    if value is None:
        return None
    if isinstance(value, Enum):
        value = value.value if slot(expected) == "Val" else value.name
    if isinstance(value, (tuple, list)):
        if not item_type(expected) and expected not in ("dynamic", "object"):
            raise ContractError(f"{where} 要求 {expected}，收到列表")
        return tuple(checked(v, item_type(expected) or "dynamic", where) for v in value)
    actual = value_type(value)
    if item_type(expected) or not compatible(expected, actual):
        raise ContractError(f"{where} 要求 {expected}，收到 {actual}")
    return value


_models = {}


def observable(cls):
    """Opt in at the model definition, never by an author-provided class name."""
    if cls.__name__ in _models and _models[cls.__name__] is not cls:
        raise RuntimeError(f"重复的原生对象 {cls.__name__}")
    _models[cls.__name__] = cls
    return cls


def fact(fn):
    """Mark a native calculation safe to repeat, without calling any opcodes."""
    fn.__game_fact__ = True
    return fn


@dataclass(frozen=True)
class Member:
    name: str
    result: str
    args: tuple = ()
    getter: object = None
    count: bool = False
    private: bool = False
    writer: object = None

    def check(self, inputs):
        if len(inputs) != len(self.args) or not all(
            compatible(t, actual) for t, actual in zip(self.args, inputs)
        ):
            raise ContractError(f"Status.{self.name} 需要 {self.args}，收到 {tuple(inputs)}")

    def resolve(self, receiver, inputs, view):
        self.check(tuple(value_type(x) for x in inputs))
        if any(x is None for x in inputs):
            return None
        if not all(view.visible(v) for v in inputs):
            raise ContractError("不可用隐藏对象参与读取")
        if any(t == "int" and type(v) is not int for t, v in zip(self.args, inputs)):
            raise ContractError(f"Status.{spelling(self.name)} 需要整数")
        if self.private and not self.count and not view.owns(receiver):
            raise ContractError(f"Status.{self.name} 的内容仅对所属玩家可见")
        value = self.getter(receiver, *inputs) if self.getter is not None else vars(receiver).get(self.name)
        if self.count:
            return len(value) if value is not None else None
        return checked(value, self.result, spelling(self.name))


def own_only(fn):
    fn.__own_only__ = True
    return fact(fn)


@cache
def _members(cls):
    result = {}

    def add(key, member):
        if key in result:
            raise ContractError(f"{cls.__name__} 的 Status.{key} 声明冲突")
        result[key] = member

    definitions = {}
    for parent in reversed(cls.__mro__):
        if parent.__name__ not in _models:
            continue
        for name, t in vars(parent).get("__annotations__", {}).items():
            if not name.startswith("_"):
                field = vars(parent).get("__dataclass_fields__", {}).get(name)
                if field and field.metadata.get("internal"):
                    continue
                private = bool(field and field.metadata.get("own_only"))
                definitions[name] = Member(name, typename(t), private=private)
        for name, attr in vars(parent).items():
            reader = attr.fget if isinstance(attr, property) else attr
            if not getattr(reader, "__game_fact__", False):
                continue
            params = signature(reader)
            args = tuple(typename(p.annotation) for p in list(params.parameters.values())[1:])
            definitions[name] = Member(
                name,
                typename(params.return_annotation),
                args,
                reader,
                private=getattr(reader, "__own_only__", False),
            )
    if cls.__name__ in ("Player", "Character"):
        from player.card_space import CardSpace

        def cards(owner, zone):
            player = owner if cls.__name__ == "Player" else owner.player
            return tuple(
                card
                for card in player.cardspace.zone(zone).content
                if owner is player or card.character is owner
            )

        for zone in CardSpace.__annotations__:
            definitions[zone] = Member(zone, "list[Card]", getter=lambda o, z=zone: cards(o, z), private=True)
    for member in definitions.values():
        key = spelling(member.name)
        add(key, member)
        if item_type(member.result):
            add(key + "Count", Member(member.name, "int", member.args, member.getter, True))
    return MappingProxyType(result)


def members(model):
    cls = _models.get(model) if isinstance(model, str) else model
    if cls is None or cls not in _models.values():
        raise ContractError(f"不支持读取 {model} 的内部信息")
    return _members(cls)


def models():
    return tuple(_models.values())


_MEMORY = re.compile(r"(Val|Bool|Inst|List)(?:\d+|-[a-zA-Z][a-zA-Z0-9_]*)\Z")


def variable_type(key):
    m = _MEMORY.fullmatch(key) if isinstance(key, str) else None
    if not m:
        raise ContractError(f"记录名 {key!r} 需要类型与名称")
    return slot_type(m[1])


def slot_type(name):
    kind = name.partition("-")[0].rstrip("0123456789")
    return {"Val": "number", "Bool": "bool", "Inst": "object", "List": "list[dynamic]"}[kind]


def memory_key(key, pack):
    variable_type(key)
    return f"plscript/{pack or ''}/{key}"


@observable
@dataclass(frozen=True)
class TurnMemory:
    _holder: object


@observable
@dataclass(frozen=True)
class Event:
    _fields: object

    @classmethod
    def snapshot(cls, fields):
        values = {}
        for name, value in fields.items():
            if (
                not isinstance(name, str)
                or not name.isascii()
                or not name.isidentifier()
                or name.startswith("_")
                or name == "opcode_frame"
            ):
                continue
            try:
                copy = checked(value, "dynamic")
            except (ContractError, RecursionError):
                continue
            key = spelling(name)
            if key in values:
                raise ContractError(f"事件的 {key} 字段重名")
            values[key] = copy
        return cls(MappingProxyType(values))


@observable
@dataclass(frozen=True)
class Balance:
    name: str
    amount: int


def balances(mapping):
    return tuple(Balance(k, v) for k, v in mapping.items() if isinstance(k, str))


def effect_rule(rules, key, pack):
    """Apply the same native ID and pack policy to discovery, binding and live reads."""
    rule = rules.get(key) if is_effect_id(key) else None
    if rule is not None and rule.get("studio_pack") in (None, pack):
        return rule
    return None


def activation_keywords(rule):
    for word in rule.get("activation", {}).get("keywords", ()):
        if is_effect_id(word):
            yield word[:1].upper() + word[1:], word


def effect_type(model):
    if not compatible("Character", model):
        raise ContractError("Effect 需要角色")
    return "int"


def memory_action(model):
    """Only models with an explicit native record signature have script storage."""
    from models.actions import actions

    candidates = [op for op in actions().values()
                  if op.signature.memory and compatible(op.signature.memory, model)]
    if len(candidates) > 1:
        raise ContractError(f"{model} 有冲突的原生记录签名")
    return next(iter(candidates), None)


def check_write(model, key, actual):
    """No field assignment by reflection. Dynamic receivers are checked again on use."""
    from models.actions import require_record

    variable_type(key)
    require_record(key, actual)
    if model in ("object", "dynamic") or " | " in model:
        return None
    member = describe(model, key)
    if member is None or not member.writer:
        raise ContractError(f"{model} 不能写入 Status.{key}")
    return member.writer


def describe(model, key):
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", key):
        raise ContractError(f"非法成员 {key!r}")
    if model in ("Event", "dynamic", "object") or " | " in model:
        return None
    if _MEMORY.fullmatch(key) and (writer := memory_action(model)):
        return Member(key, variable_type(key), writer=writer)
    found = members(model).get(key)
    if found is None:
        raise ContractError(f"{model} 没有 Status.{key}")
    return found


@dataclass(frozen=True)
class View:
    """The observer belongs to the entry, not to the object being inspected."""

    player: object
    pack: str = None
    event: object = None

    def owns(self, entity):
        return self.player is not None and (
            self.player is entity or vars(entity).get("player") is self.player
        )

    def visible(self, entity):
        # Only opted-in engine types can supply a visibility policy.
        if entity is None:
            return False
        cls = _models.get(value_type(entity))
        policy = vars(cls).get("visible_to") if cls else None
        return policy is None or policy(entity, self.player)

    def discover(self, entity):
        """The same contracts serve a live inspector and a compiled query."""
        if isinstance(entity, Event):
            return MappingProxyType({k: Member(k, value_type(v)) for k, v in entity._fields.items()})
        if not self.visible(entity):
            return MappingProxyType({})
        model = value_type(entity)
        fields = {k: m for k, m in members(model).items() if not m.private or self.owns(entity)}
        if writer := memory_action(model):
            prefix = f"plscript/{self.pack or ''}/"
            for stored in self._records(entity, writer):
                if isinstance(stored, str) and stored.startswith(prefix):
                    key = stored[len(prefix):]
                    if _MEMORY.fullmatch(key):
                        fields[key] = describe(model, key)
        return MappingProxyType(fields)

    @staticmethod
    def _records(entity, writer):
        holder = entity._holder if isinstance(entity, TurnMemory) else entity
        return vars(holder)[writer.signature.memory_state]

    def write(self, vm, entity, key, value):
        if not self.visible(entity):
            raise ContractError("不能写入隐藏对象或空对象")
        writer = check_write(value_type(entity), key, value_type(value))
        holder = entity._holder if isinstance(entity, TurnMemory) else entity
        return writer.execute(vm, self, holder, (key, value))

    def read(self, entity, key, *inputs):
        if entity is None:
            return None
        model = value_type(entity)
        if not self.visible(entity):
            raise ContractError("当前观察者不能读取隐藏对象")
        if isinstance(entity, Event):
            if inputs or key not in entity._fields:
                raise ContractError(f"当前事件未提供 Status.{key}")
            return entity._fields[key]
        member = describe(model, key)
        if member.writer:
            if inputs:
                raise ContractError("读取记录不接收额外输入")
            state = self._records(entity, member.writer)
            value = state.get(memory_key(key, self.pack))
            if member.result == "object" and value is not None and slot(value_type(value)) != "Inst":
                raise ContractError(f"Status.{key} 中的值不符合声明类型")
            return checked(value, member.result)
        if member.result == "TurnMemory" or (model == "Game" and member.result == "Event"):
            member.check(tuple(value_type(x) for x in inputs))
        if member.result == "TurnMemory":
            return TurnMemory(entity)
        if model == "Game" and member.result == "Event":
            return self.event
        return member.resolve(entity, inputs, self)

    def effect(self, actor, key):
        if actor is None:
            return None
        effect_type(value_type(actor))
        if effect_rule(actor.status_rules, key, self.pack) is None:
            raise ContractError(f"无法访问 Effect.{key}")
        return checked(actor.statuses.get(key, 0), "number", "Effect." + key)
