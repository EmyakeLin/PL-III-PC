from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING

from models.observations import fact, observable

if TYPE_CHECKING:
    from typing import Any as dynamic

    from models.character import Character


@observable
@dataclass(frozen=True)
class SkillRecord:
    actor: "Character"
    skill_id: str
    count: int


@observable
@dataclass(frozen=True)
class ClashRecord:
    position: "list[dynamic]"
    actor: "Character"
    outcome: str
    count: int


@observable
class TurnHistory:
    """Facts about completed skill uses and clash results in the current turn."""

    @fact
    def skills(self) -> "list[SkillRecord]":
        return tuple(SkillRecord(*key, count) for key, count in self.skill_uses.items())

    @fact
    def results(self) -> "list[ClashRecord]":
        return tuple(ClashRecord(*key, count) for key, count in self.clashes.items())

    @fact
    def sides(self) -> "list[int]":
        return tuple(sorted(self.played_sides))

    @fact
    def previous_sides(self) -> "list[int]":
        return tuple(sorted(self.previous_played_sides))

    @fact
    def clashes_at(self, actor: "Character", outcome: str, position: "list[dynamic]") -> int:
        return self.clash_count(actor, outcome, position)

    @fact
    def uses(self, actor: "Character", skill_id: str) -> int:
        return self.skill_uses.get((actor, skill_id), 0)

    def __init__(self):
        self.skill_uses = Counter()
        self.clashes = Counter()
        self.hand_plays = Counter()
        self.previous_hand_plays = Counter()
        self.played_sides = set()
        self.previous_played_sides = set()

    def clear(self):
        self.previous_played_sides, self.played_sides = self.played_sides, set()
        self.previous_hand_plays, self.hand_plays = self.hand_plays, Counter()
        self.skill_uses.clear()
        self.clashes.clear()

    def record_skill(self, actor, skill_id):
        self.skill_uses[actor, skill_id] += 1

    def record_clash(self, position, actor, result):
        self.clashes[position, actor, result] += 1

    def clash_count(self, subject, result, position=None):
        return sum(count for (place, actor, outcome), count in self.clashes.items()
                   if outcome == result and (subject is actor or subject is actor.player)
                   and (position is None or position == place))
