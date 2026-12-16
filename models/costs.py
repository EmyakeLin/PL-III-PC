"""Allocation and read-only estimates. Actual charges dispatch PAY_COST only at use."""

from copy import copy
from dataclasses import dataclass

from .opcode import OpCode


def split_price(cost: int, available_personal: int) -> tuple[int, int]:
    """Split an already adjusted non-negative price into personal and shared portions."""
    personal = min(cost, max(0, available_personal))
    return personal, cost - personal


def _native_rear(card):
    return card.data.get("rear_duel") or card.character.data.get("rear_duel")


def _placement_access(card, *, special, rear):
    if special:
        mode = "rear_duel" if rear else "place"
        return None if mode in card.data.get("anytime_play", ()) else mode
    return "rear_duel" if rear and not _native_rear(card) else None


def placement_authorized(card, *, special, rear) -> bool:
    """Does the card or its owner authorize this placement window?"""
    required = _placement_access(card, special=special, rear=rear)
    return required is None or card.character.ability_permission(required) is not None


def placement_permission(card, *, special, rear) -> str | None:
    """Permission to spend on declaration, separate from the later skill price.

    Native rear placement waives the cost even when a permission was required
    to open the special window. A caller still checks the window first.
    """
    required = _placement_access(card, special=special, rear=rear)
    if special and required == "rear_duel" and _native_rear(card):
        return None
    return required


@dataclass(frozen=True)
class PendingUse:
    card: object
    series: str
    number: int | None
    lane: str = "front"
    uncertain: bool = False


def _slots(game):
    """Interrupts resume inside out. Resolve public numbers against their own series."""
    pipeline = game.pipeline
    pending = dict.fromkeys((*game.special._declarations, *pipeline._pending_special_duels))
    for combat in reversed(pipeline._frames):
        if combat.interrupt:
            pending.update(dict.fromkeys(combat.space.space[combat.space.current_duel_index:]))
    numbers = {slot: n for n, slot in enumerate(game.special.duels, 1)}
    for slot in pending:
        yield "instant", numbers.get(slot), slot
    for series, space in (("pre_reveal", game.pre_reveal.space), ("regular", game.duelspace)):
        for index in range(space.current_duel_index, len(space.space)):
            yield series, index + 1, space.space[index]


def pending_uses(player, staged=()):
    """Enumerate potential future debits, excluding ended uses and continued dice."""
    game = player.game
    pipeline = game.pipeline
    copies = {c for combat in pipeline._frames for c in combat.pairing_copies.values()}
    for series, number, slot in _slots(game):
        if series == "regular" and staged:
            yield from staged
            staged = ()
        if not pipeline.can_join(slot) or slot.end_requested:
            continue
        front = list(slot.playable_cards(player.side))
        rear = list(slot.playable_rear_cards(player.side))
        # The first front use opens the rear track. Its later interleaving depends
        # on the live dice and is intentionally not simulated in a read operation.
        order = [("front", card) for card in front]
        if rear:
            offset = 0 if slot.has_started_front(player.side) else 1
            order[offset:offset] = [("rear", card) for card in rear]
        for lane, card in order:
            bound = pipeline._bound_use(slot, card)
            if (card.player is not player or card in copies or slot.tail_is_live(card)
                    or (bound and bound[1].paid is not None)):
                continue
            conditional = (series != "regular" or bool(rear and front)
                           or bool(card.use_state.get("die_anchor")))
            yield PendingUse(card, series, number, lane, conditional)
    yield from staged


class CostBudget:
    """Only projected successful uses consume this private, disposable balance."""

    def __init__(self, player):
        self.remaining = player.available_cost
        self.personal = {}
        self.resources = {}
        self.uncertain = False
        # An opponent's private listeners must not influence the quote, even
        # indirectly through the uncertainty flag. Never dispatch BEFORE here.
        self.restricted = {actor for actor in player.characters
                           if any(n > 0 and actor.status_rules.get(name, {}).get("skill_use")
                                  for name, n in actor.statuses.items())}
        self.modifiers = {
            entry.owner for entry in player.game.context.entries
            if entry.trigger == OpCode.PAY_COST and entry.timing == "BEFORE"
            and (entry.owner is player or getattr(entry.owner, "player", None) is player)
        }

    def fork(self):
        """Branch a projection at a known cursor, sharing the rule observations."""
        branch = copy(self)
        branch.personal = self.personal.copy()
        branch.resources = self.resources.copy()
        return branch

    def balances(self):
        """A key for equivalent payment states at the same point in a plan."""
        return self.remaining, frozenset(self.personal.items()), frozenset(self.resources.items())

    def quote(self, card, *, preview=None, conditional=False, commit=False):
        actor = card.character
        preview = preview or {}
        discount = preview.get("discount", card.use_state.get("use_discount", 0))
        price = preview.get("cost", max(0, card.cost - discount))
        if card.use_state.get("cost_prepaid"):
            price = 0
        personal_left = self.personal.get(actor, actor.available_cost)
        personal, common = split_price(price, personal_left)
        shortfall = max(0, common - self.remaining)
        resource = None
        extra = preview.get("resource_cost", card.data.get("resource_cost"))
        if extra and not card.blanked and not card.ignore_conditions:
            name, amount = extra["status"], extra["amount"]
            owner = actor.player if actor.status_rules.get(name, {}).get("pool") == "team" else actor
            key = (owner, name)
            balance = self.resources.get(key, actor.spendable_status(name))
            resource = dict(status=name, amount=amount, available=balance, shortfall=max(0, amount - balance))
        affordable = not shortfall and not (resource and resource["shortfall"])
        uncertain = (self.uncertain or conditional or bool(resource) or actor in self.restricted
                     or any(obj in self.modifiers for obj in (actor.player, actor, card))
                     or bool(card.printed_data.get("form_when") and not card.form_locked)
                     or bool(card.data.get("requires_status") or card.use_conditions))
        remaining = self.remaining - (common if affordable else 0)
        if commit:
            self.uncertain = uncertain
            if affordable:
                self.remaining = remaining
                self.personal[actor] = personal_left - personal
                if resource:
                    self.resources[key] = balance - amount
        return dict(instance_id=card.instance_id, character_id=actor.id, price=price,
                    personal=personal, common=common, remaining=remaining, shortfall=shortfall,
                    resource=resource, affordable=affordable, uncertain=uncertain)
