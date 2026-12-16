"""One seat projection per locked room snapshot. No game actions are run here."""

from .arena_choices import choice_view, reservation_view
from .arena_costs import budget_view
from .arena_facts import fact_view


def board_view(frame, extras, items=()):
    """A position refers to a frame member, never to a second serialized card."""
    current = frame.get("combat") or {}
    order = []
    # Open cells come from legal destinations. Never count occupied slots to
    # guess the next slot, or allocate placeholders up to the largest number.
    destinations = {}
    for item in items:
        target = item.get("target") or {}
        if target.get("type") == "slot" and target.get("number") is not None and target.get("lane"):
            key = target["kind"], target["number"], target["lane"]
            destinations.setdefault(key, []).append(item["id"])
    for kind, slots in (("instant", frame.get("special_duels", ())),
                        ("pre_reveal", frame.get("pre_reveal", {}).get("duels", ())),
                        ("draft", extras.get("pre_reveal_plan", ())),
                        ("regular", frame.get("duels", ()))):
        for index, slot in enumerate(slots):
            number = slot.get("number", index + 1)
            members = slot.get("sides", ())
            for lane, key in (("front", "cards"), ("rear", "rear_cards")):
                count = max([int(lane == "front"), *(len(s.get(key, ())) for s in members)])
                actions = destinations.pop((kind, number, lane), [])
                if actions:
                    count = max(count, 1)
                for position in range(count):
                    order.append(dict(kind=kind, index=index, number=number, lane=lane,
                                      position=position + 1,
                                      destinations=actions if position == 0 else [],
                                      active=(kind, number) == (current.get("kind"), current.get("duel_number"))))
        for key in tuple(destinations):
            if key[0] == kind:
                order.append(dict(kind=kind, index=None, number=key[1], lane=key[2],
                                  position=1, destinations=destinations.pop(key), active=False))
    return order


def project_arena(engine, side, frame, options, extras, reservations=None):
    """Frame, command grants and projections belong to exactly the same viewer."""
    decision = choice_view(engine, side, frame, options, extras)
    if reservations is not None and decision["source"] == "actions":
        decision["reservations"] = reservation_view(side, frame, reservations)
    return {
        "version": 1,
        "board": board_view(frame, extras, decision["items"]),
        "decision": decision,
        "budget": budget_view(engine, side, frame, options, extras),
        "facts": fact_view(engine, side, frame, options, extras),
    }
