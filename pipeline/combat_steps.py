"""Immutable section templates. A wait consumes its place in the queue;
the central pipeline may insert a whole child section in front of the remainder.
"""

from dataclasses import dataclass, field

from models.observations import fact, observable
from models.pack_types import PackType

NEXT_CARD = "wait_skill_section_expand_check"
NEXT_DIE = "wait_dice_section_expand_check"
CAN_CLASH = "wait_can_clash_check"
RESULT = "wait_clash_result_check"
CAN_HIT = "wait_can_hit_check"
NEXT_DUEL = "wait_duel_section_expand_check"


@dataclass(frozen=True)
@observable
class CombatStep:
    id: str
    pack_type: PackType
    community: bool = field(default=False, metadata={"internal": True})

    @property
    @fact
    def is_wait(self) -> "bool":
        return self.id.startswith("wait_")


def section(pack_type, *ids, listen=()):
    return tuple(CombatStep(node_id, pack_type, node_id.partition("_")[0] in listen) for node_id in ids)


_USE = ("before", "on", "after")
DUEL_END = section(PackType.DUEL, "before_duel_end", "logic_duel_end", "on_duel_end", "after_duel_end", NEXT_DUEL,
                   listen=("on",))
DUEL = section(PackType.DUEL, "before_duel_start", "logic_duel_start", "on_duel_start",
               "after_duel_start", NEXT_CARD, listen=("on",)) + DUEL_END
REAR_DUEL = section(PackType.DUEL, NEXT_CARD, NEXT_DUEL)
REMAINING_SKILL = section(PackType.SKILL, NEXT_DIE, "after_skill_use", NEXT_CARD, listen=_USE)
SKILL = section(PackType.SKILL, "before_skill_use", "logic_skill_use", "on_skill_use", listen=_USE) + REMAINING_SKILL
DICE = section(PackType.DICE, "before_dice_use", "logic_dice_use", "on_dice_use",
               CAN_CLASH, "after_dice_use", NEXT_DIE, listen=_USE)
SKIPPED_DICE = section(PackType.DICE, "on_clash_skip", NEXT_DIE, listen=("on",))
# A die can lose its opponent to an effect after its ordinary DICE packet started.
PASSIVE_SKIP = section(PackType.DICE, "logic_skip_clash", "on_clash_skip", listen=("on",))
CLASH = section(PackType.CLASH, "before_dice_clash", "logic_dice_clash", "on_dice_clash",
                RESULT, "after_dice_clash")
HIT = section(PackType.HIT, "before_dice_hit", "logic_dice_hit", "on_dice_hit", "after_dice_hit", listen=_USE)


def _result_section(result):
    nodes = [f"before_clash_{result}", "logic_resolve_clash_result", f"on_clash_{result}"]
    if result == "win":
        nodes.append(CAN_HIT)
    return section(PackType.CLASH, *nodes, f"after_clash_{result}", listen=("on",))


RESULT_SECTIONS = {result: _result_section(result) for result in ("win", "lose", "draw")}


def result_section(result):
    return RESULT_SECTIONS[result]


def trigger_steps():
    """Read the same immutable packets as the duel runner."""
    for packet in (DUEL, SKILL, DICE, SKIPPED_DICE, PASSIVE_SKIP, CLASH, HIT, *RESULT_SECTIONS.values()):
        for step in packet:
            if not step.is_wait and not step.id.startswith("logic_"):
                yield step
