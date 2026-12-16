"""Postfix words shared by compiled entry programs."""

from entry.entry import character_of
from loader import require_status_id
from models.actions import Internal, Parameter, Signature, on, option
from models.character import SHIELD_FIELDS


def status_count(vm):
    name, target = vm.pop(), vm.pop()
    if target is not None:
        require_status_id(target.status_rules, name)
    vm.push(target.statuses.get(name, 0) if target is not None else 0)


def status_active(vm):
    name, target = vm.pop(), vm.pop()
    if target is not None:
        require_status_id(target.status_rules, name)
    vm.push(target is not None and name in target.active_statuses)


def repeat_while(vm):
    action, condition, limit = vm.pop(), vm.pop(), vm.pop()
    for _ in range(limit):
        if vm.executions and vm.executions[-1].cancelled:
            break
        vm.eval_block(condition)
        if (vm.executions and vm.executions[-1].cancelled) or not vm.pop():
            break
        vm.eval_block(action)


def shield_count(vm):
    kind, target = vm.pop(), vm.pop()
    vm.push(getattr(target, SHIELD_FIELDS[kind]))


def skill_use(vm):
    from models.special_actions import SkillUse

    terms, card = vm.pop(), vm.pop()
    vm.push(SkillUse(card, **terms) if isinstance(terms, dict) else SkillUse(card, discount=terms))


def skill_copy(vm):
    from models.special_actions import SkillCopy

    data, owner = vm.pop(), vm.pop()
    vm.push(SkillCopy(owner, data) if data is not None and owner is not None else None)


def blank_skill_face(vm):
    """Keep a face's printed dice and numeric formula, removing its effects and costs."""
    face = vm.pop()
    if face is None:
        vm.push(None)
        return
    dice = []
    for printed in face.get("dice", ()):
        die = {
            key: printed[key]
            for key in (
                "level",
                "roll_max",
                "fixed_level",
                "fixed_scores",
                "base_value",
                "multiplier",
                "calc_formula",
                "calc_fomula",
            )
            if key in printed
        }
        die["type"] = "skip" if printed["type"] == "skip" else "blank"
        dice.append(die)
    vm.push(dict(id=face["id"], name=face["name"] + "（空白复制品）", cost=0, dice=dice))


def contains(vm):
    element, collection = vm.pop(), vm.pop()
    vm.push(element in collection)


def insert_at(vm):
    at, entity = vm.pop(), vm.pop()
    vm.push({"at": at, "target": entity})


def word(contract, function):
    """Keep the original VM callable and its native contract together."""
    function.contract = contract
    return function


_status = Parameter("str", domain="effect")
_collection = "list[dynamic]"
WORDS = {
    "KEYS": word(Internal("structure", "mapping"), lambda vm: vm.push(tuple(vm.pop()))),
    "UNIQUE": word(
        Signature(collection=_collection, out=_collection, pushed=1),
        lambda vm: vm.push(tuple(dict.fromkeys(vm.pop()))),
    ),
    "REPEAT_WHILE": word(Internal("block", "limit", "condition", "action"), repeat_while),
    "CHARACTER_OF": word(
        Signature(entity=on("Character|Card|Dice"), out="Character", pushed=1),
        lambda vm: vm.push(character_of(vm.pop())),
    ),
    "STATUS_ACTIVE": word(
        Signature(target=on("Character"), name=_status, out="bool", pushed=1), status_active
    ),
    "SKILL_USE": word(
        Signature(
            card=on("Card|SkillCopy"),
            discount=Parameter("int", minimum=0, default=0),
            out="SkillUse",
            pushed=1,
        ),
        skill_use,
    ),
    "SKILL_COPY": word(
        Signature(
            owner=on("Character"), data=Parameter("Card", domain="card_data"), out="SkillCopy", pushed=1
        ),
        skill_copy,
    ),
    "INSERT_AT": word(Internal("structure", "entity", "at"), insert_at),
    "BLANK_SKILL_FACE": word(Internal("structure", "face"), blank_skill_face),
    "CARD_COST": word(Signature(card=on("Card"), out="number", pushed=1), lambda vm: vm.push(vm.pop().cost)),
    "CONTAINS": word(
        Signature(collection=_collection, element=Parameter("dynamic", nullable=True), out="bool", pushed=1),
        contains,
    ),
    "SHIELD_COUNT": word(
        Signature(
            target=on("Character"), kind=option("normal", "reinforced", "concept"), out="number", pushed=1
        ),
        shield_count,
    ),
    "STATUS_COUNT": word(
        Signature(target=on("Character"), name=_status, out="number", pushed=1), status_count
    ),
}
