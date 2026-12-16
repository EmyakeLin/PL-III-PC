"""Project the room's already authorized moves without taking ownership of game state."""

from models.costs import placement_permission

from .decision_view import fields
from .declarations import validate


# Action windows share their intent. Only the room command distinguishes them.
_INTENTS = {
    "place": ("place", "扣置"), "place_rear": ("place", "后置"), "replace": ("replace", "换卡"),
    "attack": ("attack", "进攻"), "intercept": ("intercept", "迎击"),
    "let_through": ("decline", "放行"), "pass_intercept": ("decline", "放行"),
    "custom": ("custom", "使用"), "ability": ("ability", "发动"), "pass": ("pass", "交出置卡权"),
    "end": ("end", "结束置卡"), "end_attack": ("end", "结束进攻"), "decline": ("decline", "让过"),
    "draw_bottom": ("choose", "置底"), "claim_pre_reveal": ("claim", "声明"),
    "stage_pre_reveal": ("stage", "预排"), "unstage_pre_reveal": ("unstage", "撤回"),
    "commit_pre_reveal_plan": ("commit", "执行预排"),
}


def _intent(action):
    if action.startswith("choose_"):
        return "choose", "选择"
    if action.startswith("decline_"):
        return "decline", "放弃"
    return _INTENTS.get(action, (action, "选择"))


def _action_methods(game, side, items):
    """Immediate costs of declaring an action, independent of PAY_COST at use.

    Names and counts are observations. Only the original option is submitted,
    and its action will recheck and spend the actual permission.
    """
    if not items:
        return
    player = next(p for p in game.players if p.side == side)
    actors = {a.id: a for a in player.characters}
    hand = {c.instance_id: c for c in player.cardspace.hand.content}
    targets = {c.instance_id: c for slot in game.board_slots() for c in slot.all_side_cards(side)}

    def charge(actor, pool, key, amount=1):
        ability = pool == "ability"
        rules = actor.ability_rules if ability else actor.status_rules
        available = actor.ability_effects.get(key, 0) if ability else actor.spendable_status(key)
        return dict(pool=pool, id=key, name=rules.get(key, {}).get("display_name", key),
                    available=available, amount=amount, actor_id=actor.id)

    for item in items:
        src, dest = item["source"] or {}, item["target"] or {}
        group = item["group"]
        if not src:
            continue
        card = hand.get(src.get("instance_id"))
        special = item["kind"].startswith("special_")
        name = "即时" if special else "常规"
        costs = []
        permission = None
        if group == "place" and card is not None:
            if not special:
                costs.append(dict(pool="window", name="常规置卡", amount=1,
                                  available=game.placement_capacity - game.placed_this_window))
            permission = placement_permission(card, special=special, rear=dest["lane"] == "rear")
        elif group == "replace" and card is not None:
            target = targets.get(dest.get("instance_id"))
            if target is not None and not game.special.printed_replace(card, target):
                permission = "replace"
        elif src.get("ability_id"):
            actor = actors[src["id"]]
            spec = next(s for s in actor.action_specs() if s["id"] == src["ability_id"])
            name = spec["name"]
            for pool, field in (("ability", "ability_cost"), ("status", "cost")):
                costs.extend(charge(actor, pool, k, v) for k, v in spec.get(field, {}).items())
        if permission:
            key = card.character.ability_permission(permission)
            if key:
                costs.append(charge(card.character, "ability", key))
        item["method"] = dict(name=name, costs=costs)


def _own_frame(side, frame):
    return type(side) is int and side in (1, 2) and frame.get("viewer_side") == side and not frame.get("is_over")


def reservation_view(side, frame, declarations):
    """The room supplies declarations only for a human authorized to make plans."""
    turn = frame.get("turn")
    if (declarations is None or not _own_frame(side, frame) or type(turn) is not int or turn <= 0
            or frame.get("paused_by") is not None
            or frame.get("mode") in ("draw_select", "skill_choice", "instant_response", "finished", "turn_end")
            or frame.get("effect_choice") or frame.get("draw_select")):
        return {}
    commands = {}
    for group in ("place", "replace"):
        plan = validate({"mode": "reserve", "event": "timing",
                         "match": {"kind": "special_" + group}, "when": {"turn": turn}})
        existing = next((p["id"] for p in declarations if p.get("id")
                         and all(p.get(k, False) == v for k, v in plan.items())), None)
        commands[group] = {"cmd": "prepare", "declaration": {"cancel": existing} if existing else plan}
    return commands


def _card_ref(key, card, **location):
    ref = {"type": "card", **location}
    if card:
        key = key or card.get("action_key") or card.get("id")
        ref.update(fields(card, "instance_id", "character_id"))
    if key is not None:
        ref["id"] = key
    return ref


def _slot(kind, number, side):
    return {"type": "slot", "zone": "board", "kind": kind, "number": number, "side": side}


def _character_refs(engine, players, side, kinds):
    """Resolve public actors by seat, even when both teams field the same printing."""
    refs = {(p["side"], c["id"]): dict(type="character", id=c["id"], side=p["side"], name=c["name"])
            for p in players for c in p["characters"]}
    if "special_choose_character" in kinds:
        # An effect can offer either side in any order. Match the engine's current
        # choice key to the native candidate, never the order of filtered room rows.
        special = engine.game.special
        pending = special.character_decision
        if pending is not None and pending.player.side == side:
            for index, actor in enumerate(special._valid_character_candidates(pending)):
                ref = refs.get((actor.player.side, actor.id))
                if ref:
                    refs[f"{engine.revision}.{index}", actor.id] = ref
    return refs


def _move_item(move, side, hand, characters, command):
    """Source identifies the acting object. Card carries the visible target face only.

    Commands keep the original authorization. A card name, location or instance
    on either end cannot substitute for a submitted option id.
    """
    kind = move["kind"]
    action = kind.removeprefix("special_")
    group, verb = _intent(action)
    source = target = card = None
    key = move.get("card_id")
    actor = move.get("character_id")
    if key is not None:
        source = _card_ref(key, hand.get(key), zone="hand", side=side)
    elif move.get("ability_id"):
        source = dict(characters[side, actor], ability_id=move["ability_id"])

    visible = move.get("effect_target") or {}
    target_key = move.get("target_card_id")
    if visible or target_key is not None:
        # Never look up an opponent's card via a printed id, even for identical teams.
        location = fields(visible, "zone", "side", "kind", "number", "position", "lane")
        card = visible.get("card")
        if not visible and target_key in hand:
            location.update(zone="hand", side=side)
            card = hand[target_key]
        if card and card.get("hidden"):
            card = target_key = None
        if action == "choose_slot":
            target = {"type": "slot", **location}
        else:
            target = _card_ref(target_key, card, **location)
    elif actor is not None and not move.get("ability_id"):
        binding = move.get("choice_key") if action == "choose_character" else 3 - side
        target = characters.get((binding, actor), {"type": "character", "id": actor})
    elif move.get("response_number") is not None:
        series = "instant" if kind.startswith("special_") else "pre_reveal"
        target = _slot(series, move["response_number"], side)
    elif move.get("duel_number") is not None:
        owner = 3 - side if group in ("attack", "stage") else side
        target = _slot(move.get("duel_kind", "regular"), move["duel_number"], owner)
    elif move.get("option_id") is not None:
        target = {"type": "option", "id": move["option_id"]}
    if group == "place":
        target = target or {"type": "slot", "kind": "regular", "zone": "board"}
        target.update(side=side, lane="rear" if action == "place_rear" else "front")

    return dict(id=move["id"], kind=kind, group=group, label=move.get("label") or verb, verb=verb,
                source=source, target=target, card=card, description=move.get("description") or "",
                preview=move.get("use_preview") or move.get("preview"),
                command=command)


def _plans(mode, extras, kinds):
    """Emit only operations backed by this seat's projected targets and plans."""
    plans = extras.get("pre_reveal_plan") or ()
    if mode == "placement" and "end" in kinds:
        claimed = extras.get("pre_reveal_claimed")
        yield {"cmd": "claim_pre_reveal"}, "撤回开牌前声明" if claimed else "声明开牌前进攻", None
        targets = extras.get("pre_reveal_stage_targets") or {}
        for key in extras.get("pre_reveal_eligible_cards") or ():
            for target in targets.get(key, ()):
                yield {"cmd": "stage_pre_reveal", "card_id": key, "target": target}, "预排进攻", None
    if mode in ("placement", "pre_reveal"):
        for index, plan in enumerate(plans, 1):
            yield {"cmd": "unstage_pre_reveal", "card_id": plan["card_id"]}, "撤回预排", plan.get("number", index)
    if mode == "pre_reveal" and "end_attack" in kinds and any(p.get("valid", True) for p in plans):
        yield {"cmd": "commit_pre_reveal_plan"}, "执行开牌前预排", None


def _plan_move(command, label, draft, side, hand, characters):
    """Normalize staging and attacks to the same source and target fields."""
    key = command.get("card_id")
    dest = command.get("target") or {}
    actor, number = dest.get("id"), dest.get("number")
    if key in hand:
        label = f"{hand[key]['name']} · {label}"
    if actor is not None:
        label += " " + characters.get((3 - side, actor), {}).get("name", actor)
    if number is not None:
        label += f" 常规交锋 {number}"
    kind = command["cmd"]
    return dict(id=f"{kind}:{key}:{actor}:{number}", kind=kind, card_id=key, label=label,
                character_id=actor, duel_number=draft or number, duel_kind="draft" if draft else "regular")


def choice_view(engine, side, frame, options, extras):
    """Return a selection contract. Only an ordered batch has a shared command."""
    authorized = _own_frame(side, frame)
    options = options if authorized else ()
    kinds = {move["kind"] for move in options}
    draw = frame.get("draw_select") if authorized else None
    prompt = frame.get("effect_choice") if authorized else None
    required = authorized and (side in engine.required_sides() or "decline" in kinds)
    players = frame["players"] if authorized else ()
    characters = _character_refs(engine, players, side, kinds)
    hand = {c.get("action_key") or c["id"]: c for p in players if p["side"] == side
            for c in p.get("hand") or () if not c.get("hidden")}
    # Game.auto_place_in_duel uses the first empty seat, including holes. Immediate
    # placements have their own explicit destination and can join a different slot.
    next_slot = engine.game.duelspace.locate_nearest_empty_duel(side) + 1 if "place" in kinds else None
    items = []
    for move in options:
        if move["kind"] == "place" and move.get("duel_number") is None:
            move = dict(move, duel_number=next_slot)
        items.append(_move_item(move, side, hand, characters, {"cmd": "act", "option_id": move["id"]}))
    command = None
    title = description = ""
    if draw and draw["side"] == side and required:
        title = _intent("draw_bottom")[1]
        prompt = fields(draw, "side", "keep", "discard_count")
        command = {"cmd": "draw_bottom", "card_ids": []}
        for card in draw["candidates"]:
            key = card["action_key"]
            move = dict(id=key, kind="draw_bottom", label=card["name"], target_card_id=key,
                        effect_target=dict(zone="draw", side=side, card=card))
            items.append(_move_item(move, side, hand, characters, None))
    elif prompt:
        title = prompt.get("title") or prompt.get("source_name") or ""
        description = prompt.get("description") or ""
    elif authorized:
        for action, label, draft in _plans(frame["mode"], extras, kinds):
            move = _plan_move(action, label, draft, side, hand, characters)
            items.append(_move_item(move, side, hand, characters, action))
    batch = command is not None
    source = "selection" if prompt or (items and frame.get("mode") == "skill_choice") else "actions"
    if source == "actions":
        _action_methods(engine.game, side, items)
    return dict(id=f"{side}:{engine.revision}:{source}", source=source, title=title, description=description,
                required=required, min=draw["discard_count"] if batch else int(required and bool(items)),
                max=draw["discard_count"] if batch else int(bool(items)), ordered=batch, items=items,
                command=command, prompt=prompt)
