"""Seat-local payment estimates. Never advance a cursor, invoke a rule or lock money."""

from collections import defaultdict
from dataclasses import dataclass

from models.costs import CostBudget, PendingUse, pending_uses

from .engine import hand_key


def _stage(engine, player, extras, hand):
    # A decision may temporarily interrupt placement. Revalidate its stale targets.
    if engine.game.pre_reveal.phase in ("ready", "resolving", "done"):
        return
    rows = extras.get("pre_reveal_plan")
    if not rows and engine._pre_reveal_plans.get(player.side):
        rows = engine._validate_pre_reveal_plans(player)
    seen = set()
    for number, entry in enumerate(rows or (), 1):
        card = hand.get(entry["card_id"])
        if card is not None and card not in seen and entry.get("valid", True):
            yield PendingUse(card, "staged", number, uncertain=True)
            seen.add(card)


@dataclass(frozen=True)
class _Insertion:
    card: object
    position: int
    remove: frozenset
    conditional: bool


class _Positions:
    """Map legal actions to positions among this seat's outstanding payments."""

    def __init__(self, player, plan):
        self.player = player
        self.plan = plan
        self.cards = {use.card.instance_id: i for i, use in enumerate(plan)}
        self.staged = {use.card: i for i, use in enumerate(plan) if use.series == "staged"}
        self.next_front = player.game.duelspace.locate_nearest_empty_duel(player.side) + 1
        self.before_regular = next((i for i, u in enumerate(plan) if u.series == "regular"), len(plan))
        self.before_staging = min(self.staged.values(), default=self.before_regular)
        self.after_instant = next((i for i, u in enumerate(plan) if u.series != "instant"), len(plan))
        self.positions = {}

    def _before(self, series, number):
        key = series, number
        if key not in self.positions:
            stop = self.before_staging if series == "pre_reveal" else len(self.plan)
            self.positions[key] = next((i for i, u in enumerate(self.plan)
                                        if u.series == series and u.number >= number), stop)
        return self.positions[key]

    def locate(self, option, card, target_id):
        kind = option.get("kind")
        game = self.player.game
        remove = {self.staged[card]} if card in self.staged else set()
        if kind == "special_replace":
            pos = self.cards.get(target_id)
            if pos is None:
                return None
            remove.add(pos)
        elif kind in ("place", "special_place", "place_rear", "special_place_rear"):
            number = self.next_front if kind == "place" else option.get("duel_number")
            if not number:
                return None
            pos = self._before("regular", number)
            if kind.endswith("_rear"):
                # Later front/rear interleaving cannot be inferred from the cursor.
                stop = self._before("regular", number + 1)
                if sum(u.lane == "front" for u in self.plan[pos:stop]) > 1:
                    return None
                pos = stop
        elif kind == "attack":
            pos = self.before_staging
        elif kind == "intercept" and option.get("response_number"):
            pos = self._before("pre_reveal", option["response_number"])
        elif kind in ("special_attack", "special_intercept"):
            # Unanswered declarations run in declaration order before the
            # suspended combat. Deferred effects may introduce a different order.
            if game.pipeline._pending_special_duels:
                return None
            group = game.special._declarations
            if kind == "special_intercept":
                number = option.get("response_number")
                if not number or number > len(game.special.duels) or game.special.duels[number - 1] not in group:
                    return None
                group = group[:group.index(game.special.duels[number - 1])]
            preceding = set(group)
            pos = sum(game.special.duels[u.number - 1] in preceding for u in self.plan[:self.after_instant]
                      if u.number)
        else:
            return None
        return _Insertion(card, pos, frozenset(remove), kind != "place")


def _action_quotes(options, hand, balance, side, positions):
    """Group targets sharing the same financial change, not their combat effects."""
    branches = defaultdict(lambda: defaultdict(list))
    by_option, previews = {}, {}
    keys = {card.instance_id: key for key, card in hand.items()}
    for option in options:
        target = option.get("effect_target") or {}
        target_id = (target.get("card") or {}).get("instance_id")
        option_id = option.get("id")
        preview = option.get("use_preview")
        if preview and target.get("side") == side and target.get("zone") == "hand":
            key = keys.get(target_id, option.get("target_card_id"))
            if key in hand:
                # An explicit effect price does not imply a particular play order.
                quote = dict(balance.quote(hand[key], preview=preview, conditional=True), plan_remaining=None)
                previews[key] = quote
                if option_id is not None:
                    by_option[option_id] = quote
            continue
        incoming = hand.get(option.get("card_id"))
        if option_id is None or incoming is None:
            continue
        change = positions.locate(option, incoming, target_id)
        if change is not None:
            start = min(change.position, min(change.remove, default=change.position))
            branches[start][change].append(option_id)
        elif option.get("kind") == "special_replace" and target_id is not None:
            # A paid use has no future debit to refund. Its exact position may
            # belong to a suspended frame, so quote current funds only.
            by_option[option_id] = dict(balance.quote(incoming, conditional=True), plan_remaining=None)
    return by_option, previews, branches


def _personal_remaining(balance, initial):
    """Only this seat's changed balances. Zero is meaningful, absence means unchanged."""
    return {str(actor.id): amount for actor, amount in balance.personal.items()
            if actor in initial and amount != initial[actor]}


def _project_change(balance, plan, start, change, tails, initial):
    """The common prefix has already been paid by the main projection."""
    branch = balance.fork()
    for i in range(start, change.position):
        if i not in change.remove:
            branch.quote(plan[i].card, conditional=plan[i].uncertain, commit=True)
    quote = branch.quote(change.card, conditional=change.conditional, commit=True)
    # Different incoming cards often leave the same balances. Each distinct
    # suffix state is evaluated once, and survives only at this branch point.
    key = change.position, change.remove, branch.balances()
    if key not in tails:
        branch.uncertain = False
        for i in range(change.position, len(plan)):
            if i not in change.remove:
                branch.quote(plan[i].card, conditional=plan[i].uncertain, commit=True)
        tails[key] = branch.remaining, _personal_remaining(branch, initial), branch.uncertain
    remaining, personal, conditional = tails[key]
    return dict(quote, plan_remaining=remaining, plan_personal_remaining=personal,
                uncertain=quote["uncertain"] or conditional)


def budget_view(engine, side, frame, options, extras):
    """Seat-local observations only. Neither price nor forecast filters legal moves.

    Shares are requested amounts. A failed payment leaves the projection unchanged.
    A hand offer assumes an independent use at the end of the queue. Concrete moves
    use by_option: remaining is local to that use, plan_remaining includes later uses.
    An ordinary offer only changes one actor's personal_after. An ordered branch
    instead supplies its own sparse snapshot relative to the live seat, not the plan.
    """
    seat = next((p for p in frame["players"] if p["side"] == side), None)
    if type(side) is not int or seat is None or seat.get("hand") is None:
        return {}
    game = engine.game
    player = next(p for p in game.players if p.side == side)
    balance = CostBudget(player)
    visible = {row.get("action_key") or row.get("id") for row in seat["hand"] if not row.get("hidden")}
    hand = {key: card for card in game.pre_reveal.playable_hand(player, for_use=False)
            if (key := hand_key(card)) in visible}
    uses, offers, by_option = [], {}, {}
    personal_remaining = {}
    if not game.is_over:
        initial = {actor: actor.available_cost for actor in player.characters}
        staged = tuple(_stage(engine, player, extras, hand))
        plan = tuple(pending_uses(player, staged))
        positions = _Positions(player, plan)
        by_option, previews, branches = _action_quotes(options, hand, balance, side, positions)
        for i, use in enumerate(plan):
            tails = {}
            for change, ids in branches.get(i, {}).items():
                quote = _project_change(balance, plan, i, change, tails, initial)
                by_option.update(dict.fromkeys(ids, quote))
            quote = balance.quote(use.card, conditional=use.uncertain, commit=True)
            uses.append(dict(quote, series=use.series, number=use.number, lane=use.lane))
        personal_remaining = _personal_remaining(balance, initial)
        for key, card in hand.items():
            if card in positions.staged:
                continue
            quote = offers[key] = balance.quote(card)
            actor = card.character
            if actor in initial:
                left = balance.personal.get(actor, initial[actor])
                quote["personal_after"] = left - (quote["personal"] if quote["affordable"] else 0)
        appended = {}
        for change, ids in branches.get(len(plan), {}).items():
            quote = offers[hand_key(change.card)]
            personal = personal_remaining
            if quote["affordable"] and quote["personal"] and "personal_after" in quote:
                actor_id, left = str(quote["character_id"]), quote["personal_after"]
                if (actor_id, left) not in appended:
                    appended[actor_id, left] = {**personal_remaining, actor_id: left}
                personal = appended[actor_id, left]
            result = dict(quote, plan_remaining=quote["remaining"],
                          plan_personal_remaining=personal,
                          uncertain=quote["uncertain"] or change.conditional)
            by_option.update(dict.fromkeys(ids, result))
        offers.update(previews)
    resource_names = {}
    for rows in (uses, offers.values(), by_option.values()):
        for row in rows:
            if resource := row.get("resource"):
                name = resource["status"]
                if name not in resource_names:
                    label = game.status_rules.get(name, {}).get("display_name")
                    resource_names[name] = label if isinstance(label, str) and label else name
    pipe = game.pipeline
    issued = any(step.id == "logic_turn_start" for step in pipe.step_list[:pipe.current_step_index + 1])
    active = bool(player.max_cost or player.available_cost or player.used_cost
                  or any(actor.available_cost or actor.used_independent_cost for actor in player.characters)
                  or (issued and game.turn_number > game.turn_count))
    return dict(side=side, active=active, available=player.available_cost, spent=player.used_cost,
                planned=player.available_cost - balance.remaining, remaining=balance.remaining,
                personal_remaining=personal_remaining, resource_names=resource_names,
                shortfall=sum(row["shortfall"] for row in uses),
                failed_count=sum(not row["affordable"] for row in uses),
                uncertain=balance.uncertain, uses=uses, offers=offers, by_option=by_option)
