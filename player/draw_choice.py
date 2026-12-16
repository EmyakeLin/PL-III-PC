from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from models.observations import fact, observable

if TYPE_CHECKING:
    from models.card import Card
    from player.player import Player


class InvalidBottomSelection(ValueError):
    """The candidate list or submitted ordering could not be accepted."""


@observable
@dataclass(frozen=True)
class DrawChoice:
    player: "Player"
    candidates: "list[Card]" = field(metadata={"own_only": True})
    keep: int

    @classmethod
    def from_deck(cls, player, look, keep):
        if not 0 <= keep <= look:
            raise ValueError("留牌数须介于零与查看张数之间。")
        candidates = tuple(player.cardspace.draw.content[:look])
        return cls(player, candidates, min(len(candidates), keep))

    @property
    @fact
    def discard_count(self) -> int:
        return len(self.candidates) - self.keep

    def settle(self, bottom):
        try:
            cards = tuple(bottom)
        except TypeError as error:
            raise InvalidBottomSelection("置底答复需要有序的卡牌列表。") from error
        draw = self.player.cardspace.draw
        if tuple(draw.content[:len(self.candidates)]) != self.candidates:
            raise InvalidBottomSelection("候选牌序已改变。")
        if (len(cards) != self.discard_count or any(card not in self.candidates for card in cards)
                or len(set(cards)) != len(cards)):
            raise InvalidBottomSelection("置底牌的数量、身份或来源无效。")
        for card in cards:
            draw.move_card_to(card, draw)
        self.player.draw_card(self.keep)
