"""Seat-visible card plans and a bounded, ordered record of combat occurrences."""

from collections import deque
from dataclasses import asdict
from itertools import count
from weakref import WeakKeyDictionary, WeakMethod, ref

from models.character import Character


_RECEIPT = ("paid", "cost", "personal_paid", "common_paid", "printed_cost", "required_cost",
            "discount", "prepaid", "resource_paid", "failure_reason")
_EFFECTS = {
    "status_balance": ("status", "before", "after", "active"),
    "shield_balance": ("field", "before", "after"),
    "damage_settled": ("grade", "incoming", "absorbed", "eroded", "hp_lost", "hp", "maximum"),
    "real_damage": ("amount", "lost", "hp", "maximum"),
    "health_recovered": ("amount", "hp", "maximum"),
    "lightcore_damage": ("amount", "lost", "hp", "maximum"),
    "lightcore_overflow": ("amount", "lost", "hp", "maximum"),
    "lightcore_restored": ("hp", "maximum"),
    "lightcore_healed": ("amount", "hp", "maximum"),
    "lightcore_collapse": (),
    "character_died": (),
}
_TRACKED = {"die_rolled", "die_rerolled", "skill_payment", "attack_redirected", "hit",
            "clash_scored", "solo_attack"}


def _pick(data, keys):
    return {key: data[key] for key in keys if key in data}


def _target(actor, prefix="target"):
    actor = actor if isinstance(actor, Character) else None
    return {f"{prefix}_id": actor.id if actor else None,
            f"{prefix}_side": actor.player.side if actor else None}


def _instance(pipe):
    # A reserved response is a copy, possibly made from a card in a private
    # zone. Its printed instance belongs to the original, not the responder.
    return f"response:{pipe.use_id}" if pipe.is_response else pipe.card.instance_id


class _CombatFacts:
    """Copy scalar identities at record time, before bindings and targets unwind."""

    def __init__(self, game, on_occurrence=None):
        self._game = ref(game)
        self._on_occurrence = WeakMethod(on_occurrence) if on_occurrence else None
        self.events = deque(maxlen=192)
        self.seq = 0
        self._dice = WeakKeyDictionary()
        self._payments = WeakKeyDictionary()
        self._next_die = count(1)

    def _die(self, die):
        if die not in self._dice:
            self._dice[die] = {"die_id": next(self._next_die), "roll_id": None}
        return self._dice[die]

    def identity(self, pipe):
        """The public execution key is captured while the die is still bound."""
        die = pipe.die
        if die is None or pipe.card is None or not pipe.card.visible_to(None):
            return {}
        ids = self._die(die)
        return dict(ids, instance_id=_instance(pipe), use_id=pipe.use_id,
                    position=die.position, is_repeat=die.is_repeat,
                    hit_index=die.hit_index, hit_mode=die.hit_mode,
                    hit_id=f"{ids['die_id']}.{die.hit_index}" if die.hit_target and die.hit_index else None)

    def _lane(self, game, pipe):
        card, die = pipe.card, pipe.die
        # _event only reads existing bindings. Never call resolve_skill_target,
        # which can spend a player's queued target order during inspection.
        binding = game.pipeline._event(pipe)
        target = binding["target"]
        hit = die.hit_target if die else None
        space, index = game.duel_position()
        series = "instant" if space is game.special else "pre_reveal" if space is game.pre_reveal.space else "regular"
        out = dict(side=pipe.side, lane=pipe.lane, instance_id=_instance(pipe),
                   character_id=card.character.id, card_id=card.id, use_id=pipe.use_id,
                   duel_kind=series, duel_number=index + 1,
                   round_id=binding["round_id"], **_target(hit, "hit_target"), **_target(target))
        if die:
            ids = self._die(die)
            out.update(self.identity(pipe),
                       type=die.type, level=die.level.value, roll_max=die.roll_max,
                       rolled_value=die.value if ids["roll_id"] is not None else None,
                       final_score=die.final_score, clash_score=die.clash_score,
                       result=die.clash_result, win_branch_skipped=die.win_branch_skipped)
        return out

    def _payment(self, pipe):
        if pipe.payment is not None:
            return _pick(pipe.payment, _RECEIPT)
        # A paid use can continue in a different slot without paying again.
        use, receipt = self._payments.get(pipe.card, (None, None))
        return receipt if use == pipe.use_id else None

    def lanes(self, game, viewer):
        if game.resolving_duel is None:
            return []
        return [dict(self._lane(game, pipe), paid=pipe.paid,
                     payment=self._payment(pipe),
                     node=getattr(pipe.current_node, "id", None), response=pipe.is_response)
                for pipe in game.pipeline.lanes()
                if pipe.card is not None and not pipe.withdrawn and pipe.card.visible_to(viewer)]

    def append(self, fact):
        kind, data = fact
        if kind not in _TRACKED and kind not in _EFFECTS:
            return
        game = self._game()
        if game is None:
            return
        ctx = game.context.event
        tracks = {p.key: p for p in game.pipeline.lanes() if p.card} if game.resolving_duel else {}
        if kind == "clash_scored":
            for detail in data["details"]:
                self._record(game, kind, detail, tracks.get((detail["side"], detail["lane"])))
            return
        if kind == "solo_attack":
            data = data["detail"]
        if kind in ("solo_attack", "die_rolled"):
            pipe = tracks.get((data["side"], data["lane"]))
        else:
            die, card = ctx.get("die"), ctx.get("card")
            pipe = next((p for p in tracks.values() if die is not None and p.die is die), None)
            if pipe is None:
                pipe = next((p for p in tracks.values() if p.card is card), None)
        self._record(game, kind, data, pipe)

    def _record(self, game, kind, data, pipe):
        # History is shared. Private card information never enters the ring,
        # even if the card later changes hands or becomes revealed.
        if pipe and not pipe.card.visible_to(None):
            pipe = None
        if pipe is None and kind not in _EFFECTS:
            return
        self.seq += 1
        if kind in ("die_rolled", "die_rerolled") and pipe.die:
            self._die(pipe.die)["roll_id"] = self.seq
        event = dict(seq=self.seq, kind=kind, turn=game.turn_number)
        if pipe:
            event.update(self._lane(game, pipe))
        if kind in _EFFECTS:
            event.update(_pick(data, _EFFECTS[kind]),
                         target_side=data.get("target_side", data.get("side")),
                         target_id=data.get("target_id", data.get("character_id")))
        elif kind == "skill_payment":
            event["payment"] = _pick(data, _RECEIPT)
            self._payments[pipe.card] = (pipe.use_id, event["payment"])
        elif kind == "die_rerolled":
            event["previous"] = data["previous"]
        elif kind == "hit" and isinstance(game.context.event.get("target"), Character):
            actor = game.context.event["target"]
            event.update(_target(actor), **_target(actor, "hit_target"))
        elif kind in ("clash_scored", "solo_attack"):
            event["result"] = data["result"]
        self.events.append(event)
        if self._on_occurrence and kind in ("die_rolled", "die_rerolled", "hit"):
            receiver = self._on_occurrence()
            if receiver:
                receiver(event, pipe)


def observe_combat(engine):
    game = engine.game
    if not hasattr(game, "_arena_facts"):
        game._arena_facts = game.context.observe_facts(
            _CombatFacts(game, getattr(engine, "_combat_occurrence", None)))
    return game._arena_facts


def _visible_cards(engine, viewer, frame):
    """Do not enumerate the draw pile, a catalog or an opponent's private zones."""
    from .engine import hand_key

    game = engine.game
    cards = {}

    def add(card, *, instance=None, action_key=None):
        instance = instance if instance is not None else card.instance_id
        key = str(instance)
        if key in cards or not card.visible_to(viewer):
            return
        cards[key] = dict(instance_id=instance, card_id=card.id, side=card.player.side,
                          character_id=getattr(card.character, "id", None), action_key=action_key,
                          planned_faces=[asdict(face) for face in card.planned_faces()])

    if viewer:
        for card in viewer.cardspace.hand.content:
            add(card, action_key=hand_key(card))
        for zone in (viewer.cardspace.delayed_discard, viewer.cardspace.out_of_combat):
            for card in zone.content:
                add(card)
        draw = game.pending_draw
        prompt = frame.get("draw_select")
        if draw and draw.player is viewer and prompt and prompt.get("side") == viewer.side:
            allowed = {row.get("instance_id") for row in prompt["candidates"] if not row.get("hidden")}
            for key, card in engine._draw_candidate_keys(draw).items():
                if card.instance_id in allowed:
                    add(card, action_key=key)
    for slot in game.board_slots():
        for card in slot.all_cards():
            add(card)
    for pipe in game.pipeline.lanes():
        if pipe.card and not pipe.withdrawn:
            add(pipe.card, instance=_instance(pipe))
    return cards


def fact_view(engine, side, frame, options, extras):
    game = engine.game
    viewer = next((p for p in game.players if p.side == side), None)
    facts = observe_combat(engine)
    return {"cards": _visible_cards(engine, viewer, frame),
            "lanes": facts.lanes(game, viewer),
            "events": list(facts.events), "seq": facts.seq}
