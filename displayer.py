"""Read-only, JSON-ready views of a live match. Read between engine steps."""

from entry.effects import GRADE_NAMES, damage_part, independent_damage_part
from entry.predicates import compile_value, read_value
from game import Game
from models.card import COMPARISON_SIGNS, CardState, allows_interception, describe_entry, describe_range_traits
from models.dice import Dice
from models.conditions import skill_state_allows
from models.opcode import OpCode
from pipeline import pipeline_steps


_PHASES = {
    node.id: phase
    for phase, nodes in (
        ("turn_start", pipeline_steps.turn_start_steps),
        ("placement", pipeline_steps.placement_phase),
        ("reveal", pipeline_steps.reveal_phase),
        ("combat", [pipeline_steps.logic_start_duel_combat]),
        ("turn_end", pipeline_steps.turn_end_steps),
    )
    for node in nodes
}
for _node in pipeline_steps.reveal_phase:
    if _node.id == "logic_reveal":
        break
    _PHASES[_node.id] = "pre_reveal"


_DAMAGE_GRADE_SHORT = {
    "normal": "",
    "pierce": "穿甲",
    "concept": "超穿甲",
    "lightcore": "光点",
    "real": "真实",
}


def format_damage_part(amount, grade="normal", *, aoe=False):
    """Format a structured damage part concisely: '1', '1 真实', '群体 1', '群体 1 穿甲', '(能源值-1) 光点'."""
    short = _DAMAGE_GRADE_SHORT.get(grade, GRADE_NAMES.get(grade, ""))
    tokens = []
    if aoe:
        tokens.append("群体")
    tokens.append(str(amount))
    if short:
        tokens.append(short)
    return " ".join(tokens)


def _split_die_entries(entries):
    """Separate structured damage parts from textual trigger entries directly from engine data."""
    damage_parts = []
    rule_entries = []
    for entry in entries:
        if isinstance(entry, dict) and entry.get("hidden"):
            continue
        if isinstance(entry, dict) and isinstance(entry.get("damage_part"), dict):
            spec = entry["damage_part"]
            amount = spec.get("amount")
            grade = spec.get("grade", "normal")
            aoe = bool(spec.get("aoe", False))
            formatted = spec.get("text") or format_damage_part(amount, grade, aoe=aoe)
            damage_parts.append({
                "amount": amount,
                "grade": grade,
                "aoe": aoe,
                "text": formatted,
            })
            desc = (entry.get("description") or "").strip()
            if desc and desc not in (formatted, f"【命中时】{formatted}"):
                rule_entries.append(desc)
            continue
        if isinstance(entry, str):
            part = damage_part(entry)
            if part is not None:
                amount, grade = part
                damage_parts.append({
                    "amount": amount,
                    "grade": grade,
                    "aoe": False,
                    "text": format_damage_part(amount, grade),
                })
                continue
            independent = independent_damage_part(entry)
            if independent is not None:
                amount, opcode = independent
                grade = "lightcore" if opcode is OpCode.LIGHTCORE_DAMAGE else "real"
                damage_parts.append({
                    "amount": amount,
                    "grade": grade,
                    "aoe": False,
                    "text": format_damage_part(amount, grade),
                })
                continue
        text = describe_entry(entry)
        if text:
            rule_entries.append(text)
    damage_parts.sort(key=lambda p: (0 if p["grade"] == "normal" and not p.get("aoe") else 1 if p["grade"] == "normal" else 2))
    return damage_parts, rule_entries


def _printed_die(spec):
    # An unbound printed die uses the engine's aliases, defaults and custom roll_max.
    die = Dice(spec)
    damage_parts, rule_entries = _split_die_entries(die.entries)
    return {
        "type": die.type, "printed_level": None if die.type == "skip" else die.printed_level.value,
        "no_hit_carrier": spec.get("no_hit_carrier", False),
        "default_active": (die.type != "skip" and not spec.get("passive_activation")
                           and skill_state_allows({}, spec.get("requires_skill_state"))),
        "roll_max": None if die.type == "skip" else die.roll_max, "base_value": die.base_value,
        "range_traits": [*describe_range_traits(spec), *die.score_traits(),
                         *(["被动激活"] if spec.get("passive_activation") else [])],
        "resource_cost": dict(spec["resource_cost"]) if spec.get("resource_cost") else None,
        "multiplier": die.multiplier, "final_bonus": die.final_bonus, "formula": die.calc_formula,
        "damage_parts": damage_parts,
        "entries": (spec["printed_effects"] if "printed_effects" in spec else rule_entries),
        **({"printed_text": spec["printed_text"]} if "printed_text" in spec else {}),
    }


def _form_label(base_data, form_key, rules=None):
    if form_key is None:
        return "常态"
    condition = base_data.get("form_when")
    if isinstance(condition, dict) and condition.get("form") == form_key and condition.get("status"):
        key = condition["status"]
        status = (rules or {}).get(key, {}).get("display_name", key)
        if "op" in condition:
            return f"{status}{COMPARISON_SIGNS[condition['op']]}{condition['value']}"
        if form_key == "active":
            return "活化态"
        return f"持有{status}"
    if form_key == "active":
        return "活化态"
    key_str = str(form_key)
    return f"{key_str}态" if len(key_str) <= 2 and not key_str.endswith("态") else key_str


def _strip_forms(data):
    return {k: v for k, v in data.items() if k != "forms"}


def _build_dual_forms(base_data, *, active_key=None, rules=None):
    raw_forms = base_data.get("forms")
    if not raw_forms:
        return []
    clean_base = _strip_forms(base_data)
    result = [
        {
            **_printed_skill(clean_base, include_forms=False),
            "form_key": None,
            "form_label": _form_label(base_data, None),
            "is_active_form": active_key is None,
        }
    ]
    for key, form_spec in raw_forms.items():
        merged = {**clean_base, **form_spec}
        result.append({
            **_printed_skill(merged, include_forms=False),
            "form_key": key,
            "form_label": _form_label(base_data, key, rules),
            "is_active_form": active_key == key,
        })
    return result


def _printed_skill(data, *, include_forms=False, rules=None):
    raw_forms = data.get("forms") or {}
    return {
        "id": data["id"], "name": data["name"], "cost": data["cost"],
        "deck": data.get("deck", "draw"),
        "pre_reveal": data.get("pre_reveal", False),
        "pre_reveal_requires_status": dict(data.get("pre_reveal_requires_status", {})),
        "before_duel_attack": data.get("before_duel_attack", False),
        "pre_reveal_target": data.get("pre_reveal_target"),
        "pre_reveal_bind": data.get("pre_reveal_bind", "slot"),
        "resource_cost": dict(data["resource_cost"]) if data.get("resource_cost") else None,
        "form_when": dict(data["form_when"]) if data.get("form_when") else None,
        **({"unfold": dict(data["unfold"])} if data.get("unfold") else {}),
        **({"replace_targets": list(data["replace_targets"]) if isinstance(data["replace_targets"], list) else data["replace_targets"]}
           if "replace_targets" in data else {}),
        "requires_status": dict(data.get("requires_status", {})),
        "forms": [
            {**_printed_skill({**_strip_forms(data), **form}), "form_key": key, "form_label": _form_label(data, key, rules)}
            for key, form in raw_forms.items()
        ] if include_forms else [],
        "dual_forms": _build_dual_forms(data, active_key=None, rules=rules) if include_forms and raw_forms else [],
        "anytime_play": list(data.get("anytime_play", [])),
        "anytime_replace": data.get("anytime_replace", False),
        "interceptable": allows_interception(data, pre_reveal=True),
        "instant_interceptable": allows_interception(data, pre_reveal=False),
        "range_level": data.get("range_level", 0), "ignore_range": data.get("ignore_range", 0),
        "range_traits": describe_range_traits(data),
        "starts_out_of_combat": bool(data.get("out_of_combat")),
        "dice": [_printed_die(spec) for spec in data.get("dice", ())],
        "entries": data["description"].splitlines() if "description" in data else [describe_entry(entry) for entry in data.get("entries", ())
                    if not (isinstance(entry, dict) and entry.get("hidden"))],
    }


def _passives(specs):
    result = []
    for spec in specs:
        if isinstance(spec, dict) and "entries" in spec:
            if spec.get("hidden"):
                continue
            name = spec.get("name")
            description = spec.get("description")
            entries = [describe_entry(entry) for entry in spec["entries"]
                       if not (isinstance(entry, dict) and entry.get("hidden"))]
        else:
            name = description = None
            entries = [describe_entry(spec)]
        display_lines = (
            [line for line in description.splitlines() if line.strip()]
            if description and description.strip()
            else entries
        )
        result.append({
            "name": name, "description": description, "entries": entries,
            "display_lines": display_lines,
        })
    return result


def _effective_card_die_view(card, printed, spec, inst_for_pos):
    """Overlay pure read-only runtime die & card modifiers onto a printed die view."""
    out = dict(printed)
    out["ignore_range"] = max(card.effective_ignore_range, card.range_ignored(spec, card.range_opponent))
    if out["type"] == "skip":
        return out
    live = inst_for_pos[-1] if inst_for_pos else None
    if live is None:
        preview = Dice(spec, game=(card.player.game if card.player is not None else None))
        preview.card = card
    else:
        preview = live
    eff_type = "blank" if card.use_state.get("blank_skill") else preview.type
    eff_level = preview.level.value
    eff_roll_max = preview.roll_max
    eff_base = preview.effective_modifier(preview, "base_value")
    eff_mult = preview.multiplier
    eff_final = preview.effective_modifier(preview, "final_bonus")
    if not preview.fixed_scores:
        eff_final += preview.effective_modifier(card, "final_bonus")
        if card.character is not None and eff_type != "blank":
            eff_final += card.character.status_modifier("final_score")
    out["printed_roll_max"] = out["roll_max"]
    out["printed_base_value"] = out["base_value"]
    out["printed_final_bonus"] = out["final_bonus"]
    out["type"] = eff_type
    out["level"] = eff_level
    out["roll_max"] = eff_roll_max
    out["base_value"] = eff_base
    out["multiplier"] = eff_mult
    out["final_bonus"] = eff_final
    return out


def _visible_card(card):
    details = _printed_skill({**_strip_forms(card.data), "name": card.name, "dice": card.dice})
    raw_inst = list(card.instantiated_dice or ())
    inst = [die for die in raw_inst if die is not None]
    by_pos = {}
    for die in inst:
        if die.position is not None:
            by_pos.setdefault(die.position, []).append(die)
    details["dice"] = [
        _effective_card_die_view(card, printed, spec, by_pos.get(idx + 1, ()))
        for idx, (printed, spec) in enumerate(zip(details["dice"], card.dice))
    ]
    destroyed = sorted({die.position for die in inst if die.destroyed})
    live_dice = [_live_die(die, step_index=idx + 1) for idx, die in enumerate(raw_inst) if die is not None]
    used = bool(card.use_effects_resolved and not card.has_next_die())
    has_forms = bool(card.printed_data.get("forms"))
    if has_forms and card.printed_data.get("form_when") and not details.get("form_when"):
        details["form_when"] = dict(card.printed_data["form_when"])
    active_form = card._form if has_forms else None
    active_form_label = _form_label(card.printed_data, active_form, card.character.status_rules) if has_forms else None
    dual_forms = _build_dual_forms(card.printed_data, active_key=active_form, rules=card.character.status_rules) if has_forms else []
    for form_view in dual_forms:
        if form_view.get("is_active_form"):
            form_view["cost"] = card.cost
            form_view["name"] = card.name
            form_view["range_level"] = card.range_level
            form_view["ignore_range"] = card.ignore_range
            form_view["range_traits"] = list(details["range_traits"])
            form_view["entries"] = list(details["entries"])
            form_view["dice"] = [dict(d) for d in details["dice"]]
            form_view["live_dice"] = [dict(d) if d else None for d in live_dice]
            form_view["destroyed_die_positions"] = list(destroyed)
    return {
        **details,
        "dual_forms": dual_forms,
        "active_form": active_form,
        "active_form_label": active_form_label,
        "no_hit_carrier": bool(card.data.get("no_hit_carrier") or card.use_state.get("no_hit_carrier")),
        "pre_reveal": card.can_open_pre_reveal,
        "character_id": card.character.id,
        "borrowed": card.printed_owner is not card.character,
        "destroyed_die_positions": destroyed,
        "live_dice": live_dice,
        "destroyed": bool(card.destroyed),
        "temporary": bool(card.temporary),
        "range_deficit": card.range_deficit,
        "used": used,
        "skipped": card.state == CardState.NEGATED and not card.destroyed,
        "dissolved": bool(card.temporary and used),
        "instance_id": card.instance_id,
        "cost": card.cost,
        "state": card.state.name.lower(),
    }


def hand_key(card):
    """Legacy template IDs stay valid when they identify exactly one card in hand."""
    hand = card.player.cardspace.hand.content
    if sum(other.id == card.id for other in hand) > 1:
        return f"instance:{card.instance_id}"
    return card.id


def _live_die(die, *, step_index=None):
    if die is None:
        return None
    is_skip = die.type == "skip"
    return {
        "position": die.position,
        "step_index": step_index,
        "is_repeat": bool(die.is_repeat),
        "type": die.type,
        "printed_level": None if is_skip else die.printed_level.value,
        "level": None if is_skip else die.level.value,
        "roll_max": None if is_skip else die.roll_max,
        "base_value": die.effective_modifier(die, "base_value"),
        "multiplier": die.multiplier,
        "final_bonus": die.effective_modifier(die, "final_bonus"),
        "rolled_value": die.value or None,
        "final_score": die.final_score,
        "clash_score": die.clash_score,
        "result": die.clash_result,
        "win_branch_skipped": die.win_branch_skipped,
        "critical": die.critical,
        "destroyed": die.destroyed,
        "hit_index": die.hit_index,
        "landed_hits": die.landed_hits,
    }


_TIMINGS = {
    "turn_start": "回合开始", "draw_cards": "回合抽牌", "resolve_speed": "速度判定",
    "place": "常规置卡", "reveal": "统一开牌", "before_reveal_phase_start": "开牌前阶段开始",
    "before_reveal_phase_end": "开牌前阶段结束", "near_before_reveal": "即将开牌",
    "duel_start": "交锋开始", "skill_use": "技能使用", "dice_use": "用骰",
    "dice_clash": "拼点", "clash_win": "拼点胜利", "clash_lose": "拼点失败",
    "clash_draw": "拼点平局", "clash_skip": "跳过拼点", "dice_hit": "命中",
    "duel_end": "交锋结束", "turn_end": "回合结束",
}


_SPECIAL_TIMINGS = {
    "clash_scores_ready": "拼点点数已确定，尚未判胜负",
    "before_skill_choice": "技能使用前，可换卡", "near_before_reveal": "即将开牌",
    "logic_draw_cards": "回合抽牌后", "logic_resolve_speed": "速度判定后",
    "logic_skill_use": "费用结算后", "logic_dice_clash": "掷出骰面后",
    "logic_resolve_clash_result": "拼点结果确定后", "logic_dice_hit": "命中结算后",
}


def timing_label(nodes):
    """Name the step just reached; queue bookkeeping does not open a new decision."""
    labels = []
    for node in nodes if isinstance(nodes, tuple) else (nodes,):
        if not node:
            continue
        prefix, _, step = node.partition("_")
        if node in _SPECIAL_TIMINGS:
            label = _SPECIAL_TIMINGS[node]
        elif step in _TIMINGS and prefix in ("before", "on", "after"):
            label = _TIMINGS[step] + {"before": "前", "on": "时", "after": "后"}[prefix]
        else:
            continue
        if label not in labels:
            labels.append(label)
    return " / ".join(labels)


def special_seats(game):
    """Only public rules and statuses determine whether to offer the shared table."""
    if game.is_over:
        return []
    pending = game.special.pending_attack
    if game.special.decision_owner is not None:
        return [game.special.decision_owner]
    if game.turn_number <= game.turn_count:
        return []
    if pending is not None:
        return sorted(game.players, key=lambda p: p.side == pending.attacking_side)
    for player in game.players:
        for actor in player.characters:
            if not actor.is_alive:
                continue
            if (actor.ability_permission("place") or actor.ability_permission("replace")
                    or actor.ability_permission("rear_duel")
                    or any(game.special.window_open(a["window"]) for a in actor.action_specs())
                    or any(s.get("anytime_play") or s.get("anytime_replace") or s.get("replace_targets")
                           or s.get("before_duel_attack") and game.special.window_open("before_duel")
                           for s in actor.skill_data)):
                return game.players.copy()
    return []


_DUEL_NAMES = {"regular": "常规交锋", "pre_reveal": "开牌前交锋", "instant": "即时交锋"}


def board_location_label(target):
    if target.get("lane") == "rear":
        return f"{_DUEL_NAMES[target['kind']]} {target['number']} · 后置第 {target['position']} 张"
    return f"{_DUEL_NAMES[target['kind']]} {target['number']} · 第 {target['position']} 张"


def _card_choice_view(card, viewer):
    game = card.player.game
    hand = card.player.cardspace.hand.content
    if card in hand:
        position = hand.index(card) + 1
        target = {"zone": "hand", "side": card.player.side, "position": position}
        if viewer is not card.player:
            return {"effect_target": target, "label": f"对方第 {position} 张手牌"}
        target["card"] = _visible_card(card)
        borrowed = "（取自对手）" if card.printed_owner is not card.character else ""
        view = {"effect_target": target, "label": f"{card.name}{borrowed}（{card.cost} 费）"}
        choice = game.special.card_decision
        discount = None
        if choice and choice.player is viewer:
            preview = choice.specification.get("preview", {})
            key = preview.get("skill_discount")
            if key is not None:
                discount = choice.event["bindings"].get(key)
        if discount is not None:
            cost = max(0, card.cost - discount)
            extra = card.data.get("resource_cost")
            resource = {**extra, "available": card.character.statuses.get(extra["status"], 0)} if extra else None
            view["use_preview"] = {"base_cost": card.cost, "discount": discount, "cost": cost, "resource_cost": resource}
            label = f"{card.name}{borrowed} · 预计 {cost} 费"
            if resource:
                label += f" + {resource['amount']} {resource['status']}（现有 {resource['available']}）"
            view["label"] = label
        return view
    target = _board_card_target(card, viewer)
    name = card.name if "card" in target else "扣置技能"
    return {"effect_target": target, "label": f"{board_location_label(target)} · {name}"}


def _board_card_target(card, viewer):
    game = card.player.game
    for kind, slots in (("regular", game.duelspace.space), ("pre_reveal", game.pre_reveal.space.space),
                        ("instant", game.special.duels)):
        for number, slot in enumerate(slots, 1):
            for lane, cards in (("front", slot.get_content(card.player.side)),
                                ("rear", slot.get_rear_content(card.player.side))):
                if card in cards:
                    position = cards.index(card) + 1
                    target = {
                        "zone": "board", "side": card.player.side, "kind": kind, "number": number,
                        "lane": lane, "position": position,
                        "character_id": card.character.id, "character_name": card.character.name,
                    }
                    visible = kind != "regular" or _board_visible_to(card, viewer)
                    if visible:
                        target["card"] = _visible_card(card)
                    return target
    raise ValueError("所选技能已离开候选区域。")


def _board_visible_to(card, viewer):
    return card.player is viewer or card.state == CardState.PLACED_FACE_UP or (
        card.player.game.cards_revealed and card.state != CardState.PLACED_FACE_DOWN)


def special_action_label(action):
    if action.label is not None:
        return action.label
    if action.kind == "decline_card":
        return "放弃此次选牌"
    if action.kind == "decline_option":
        return "放弃此次选择"
    if action.kind == "decline_character":
        return "放弃此次选择"
    if action.kind == "choose_slot":
        location = f"{_DUEL_NAMES[action.duel_kind]} {action.duel_index + 1}"
        return f"{action.card.name} · {location}" if action.card else location
    if action.kind == "choose_card":
        card = action.target_card
        chooser = card.player.game.special.decision_owner
        return _card_choice_view(card, chooser)["label"] if chooser else "选择技能"
    if action.kind == "ability":
        spec = next(s for s in action.character.action_specs() if s["id"] == action.ability_id)
        label = f"{action.character.name} · {spec['name']}"
        if action.duel_index is not None:
            slot = action.target_card.player.game.duelspace.space[action.duel_index]
            side = action.target_card.player.side
            if action.target_card in slot.get_rear_content(side):
                cards = slot.get_rear_content(side)
                return f"{label} · 常规交锋 {action.duel_index + 1} 后置交锋的第 {cards.index(action.target_card) + 1} 张扣牌"
            cards = slot.get_content(side)
            return f"{label} · 常规交锋 {action.duel_index + 1} 的第 {cards.index(action.target_card) + 1} 张扣牌"
        if action.target_card:
            borrowed = "（取自对手）" if action.target_card.printed_owner is not action.target_card.character else ""
            return f"{label} · {action.target_card.name}{borrowed}"
        return label
    if action.kind == "pass_intercept":
        return f"放行即时交锋 {action.response_number}"
    card = action.card
    skill = f"{card.name}（{card.cost} 费）"
    if card in card.player.cardspace.hand.content and card.character.skill_restricted(card):
        skill += "〔限制中〕"
    if action.kind == "place":
        return f"{skill}置入常规交锋 {action.duel_index + 1}"
    if action.kind == "place_rear":
        return f"{skill}置入常规交锋 {action.duel_index + 1} 的后置交锋"
    if action.kind == "replace":
        return f"用{skill}换下{action.target_card.name}"
    if action.kind == "attack":
        target = action.character.name if action.character else f"常规交锋 {action.duel_index + 1}"
        return f"用{skill}进攻{target}"
    if action.kind == "intercept":
        return f"用{skill}迎击即时交锋 {action.response_number}"
    return f"按牌面打出{skill}"


def seat_action_view(action, player):
    """Describe one action offered to this seat, retaining concealed target identities."""
    target = action.target_card
    target_id = None
    if target and target.player is player:
        target_id = hand_key(target) if target in player.cardspace.hand.content else target.id
    details = _card_choice_view(target, player) if action.kind == "choose_card" else {"label": special_action_label(action)}
    if action.kind == "replace" or (action.kind == "ability" and action.duel_index is not None):
        details["effect_target"] = _board_card_target(target, player)
    if action.kind == "choose_slot":
        details["effect_target"] = {
            "zone": "board", "side": player.side, "kind": action.duel_kind, "number": action.duel_index + 1,
        }
    if action.kind == "choose_option":
        decision = player.game.special.option_decision
        opt = next((o for o in decision.options if o.id == action.option_id), None) if decision else None
        details["option_id"] = action.option_id
        if opt is not None:
            if opt.description:
                details["description"] = opt.description
            if opt.preview:
                details["preview"] = opt.preview
    if action.kind == "choose_character" and action.character is not None:
        char = action.character
        shield_parts = [f"{char.shield} 护盾"] if char.shield else []
        if char.reinforced_shield:
            shield_parts.append(f"{char.reinforced_shield} 强化护盾")
        if char.concept_shield:
            shield_parts.append(f"{char.concept_shield} 概念护盾")
        status_text = " · ".join([f"生命 {char.hp}/{char.max_hp}", *shield_parts])
        details["description"] = status_text
        details["hp"] = char.hp
        details["max_hp"] = char.max_hp
    return {"kind": action.kind, **details,
            "card_id": hand_key(action.card) if action.card else None, "ability_id": action.ability_id,
            "target_card_id": target_id, "character_id": action.character.id if action.character else None,
            "duel_number": action.duel_index + 1 if action.duel_index is not None else None,
            "response_number": action.response_number}


class Displayer:
    """Use one instance per audience. None is public, a side sees its private zones."""

    def __init__(self, game: Game, *, viewer_side=None):
        self._game = game
        self._viewer = None
        if viewer_side is not None:
            self._viewer = next((p for p in game.players
                                 if type(p.side) is type(viewer_side) and p.side == viewer_side), None)
            if self._viewer is None:
                raise ValueError(f"未知的玩家阵营 {viewer_side!r}")

    def snapshot(self) -> dict:
        """Return a detached frame made entirely of JSON values."""
        game = self._game
        pipe = game.pipeline
        index = pipe.current_step_index
        node = pipe.step_list[index].id if 0 <= index < len(pipe.step_list) else None
        if game.is_over:
            phase = "finished"
        elif game.pre_reveal.phase in ("attack", "intercept", "ready", "resolving"):
            phase = "pre_reveal"
        elif pipe.in_duel_phase:
            phase = "combat"
        elif node is not None:
            phase = _PHASES.get(node, "other")
        elif game.cards_revealed:
            phase = "reveal"
        elif game.placing is not None:
            phase = "placement"
        else:
            phase = "turn_start" if game.turn_number else "setup"

        return {
            "turn": game.turn_number, "phase": phase, "node": node,
            "viewer_side": self._viewer.side if self._viewer is not None else None,
            "first_side": game.first_player.side if game.first_player is not None else None,
            "placing_side": game.placing.side if game.placing is not None else None,
            "cards_revealed": game.cards_revealed, "is_over": game.is_over,
            "winner_side": game.winner.side if game.winner is not None else None,
            "players": [self._player(p) for p in game.players],
            "duels": [
                {"number": number, "sides": [
                    {
                        "side": p.side,
                        "cards": [self._board_card(c) for c in slot.get_content(p.side)],
                        "rear_cards": [self._board_card(c) for c in slot.get_rear_content(p.side)],
                        "rear_capacity": slot.get_rear_capacity(p.side),
                    }
                    for p in game.players
                ]}
                for number, slot in enumerate(game.duelspace.space, 1)
            ],
            "pre_reveal": self._pre_reveal(),
            "special_duels": [self._declared_slot(n, slot) for n, slot in enumerate(game.special.duels, 1)],
            "combat": self._combat() if pipe.in_duel_phase and not game.is_over else None,
        }

    def _pre_reveal(self):
        phase = self._game.pre_reveal
        duels = [self._declared_slot(n, slot) for n, slot in enumerate(phase.space.space, 1)]
        return {"phase": phase.phase, "duels": duels,
                "eligible_sides": [p.side for p in phase.eligible_players()],
                "actor_side": phase.actor.side if phase.actor else None,
                "attacking_side": phase.attacker.side if phase.attacker else None}

    def _declared_slot(self, number, slot):
        if slot.intercept_card is not None:
            target = {"kind": "intercept", "name": slot.intercept_card.name}
        elif slot.target_duel_index is not None:
            target = {"kind": "duel", "number": slot.target_duel_index + 1}
        else:
            target = {"kind": "character", "name": slot.target_character.name}
        return {
            "number": number, "ready": slot.ready, "interceptable": slot.interceptable,
            "attacking_side": slot.attacking_side, "target": target,
            "attack_card_id": slot.attack_card.id,
            "pulled_card_id": slot.pulled_card.id if slot.pulled_card else None,
            "resolved_target_id": slot.resolved_target.id if slot.resolved_target else None,
            "sides": [{"side": p.side, "cards": [
                {**_visible_card(c), "play_mode": slot.play_mode(c)} for c in slot.get_content(p.side)],
                "rear_cards": [
                {**_visible_card(c), "play_mode": slot.play_mode(c)} for c in slot.get_rear_content(p.side)],
                "rear_capacity": slot.get_rear_capacity(p.side)}
                      for p in self._game.players],
        }

    def special_actions(self):
        """Private choices, in the same order as this revision's engine options."""
        if self._viewer is None:
            return []
        return [seat_action_view(a, self._viewer) for a in self._game.special.options(self._viewer)]

    def effect_choice(self):
        special = self._game.special
        if self._viewer is None or special.decision_owner is not self._viewer:
            return None
        opt_choice = special.option_decision
        char_choice = None if opt_choice else special.character_decision
        card_choice = None if (opt_choice or char_choice) else special.card_decision
        choice = opt_choice or char_choice or card_choice or special.slot_decision
        selection = "option" if opt_choice else "character" if char_choice else "slot"
        if card_choice:
            selection = "hand" if all(in_hand for _, in_hand in choice.origins.values()) else "board"
        entry = choice.invocation.entry
        source = entry.owning_card
        visible = source is None or source.player is self._viewer or source.state == CardState.PLACED_FACE_UP
        prompt_choice = opt_choice or char_choice
        description = (choice.description if prompt_choice and choice.description else None) or (entry.choice_prompt if visible else None)
        fallback = (
            "请选择一项效果。" if selection == "option"
            else "请选择一名角色。" if selection == "character"
            else "选择要追加技能的交锋。" if selection == "slot"
            else "选择一张技能牌。"
        )
        name = (choice.title if prompt_choice and choice.title else None) or getattr(entry.owner, "name", "技能效果")
        if source and not (prompt_choice and choice.title):
            name = source.name if visible else "扣置技能"
        return {
            "selection": selection, "optional": getattr(choice, "optional", False),
            "description": description or fallback,
            "source_name": name,
            "source_card_id": source.id if source and visible else None,
            "die_position": getattr(entry.owner, "position", None) if visible else None,
        }

    def catalog(self, rosters=None) -> dict:
        """Public printed rules for the selected roster, independent of card locations."""
        if rosters is None:
            rosters = {p.side: [dict(c.data, id=c.id, name=c.name, skills=c.skill_data,
                                     passive_skills=c.passive_skill_data) for c in p.characters]
                       for p in self._game.players}
        actions = {action["id"]: action["name"] for team in rosters.values() for c in team
                   for action in c.get("actions", ())}
        actions.update({action["id"]: action["name"] for rule in self._game.ability_rules.values()
                        if (action := rule.get("action"))})
        statuses = {name: [describe_entry(e) for e in entries]
                    for name, entries in self._game.status_entries.items()}
        for name, rule in self._game.status_rules.items():
            if description := rule.get("description"):
                printed = {description, *description.splitlines()}
                extra = [line for line in statuses.get(name, ()) if line not in printed]
                statuses[name] = [description, *extra]
        return {
            "players": [{
                "side": side,
                "characters": [{
                    "id": c["id"], "name": c["name"],
                    "passives": _passives(c.get("passive_skills", ())),
                    "faction_passives": _passives(c.get("faction_passives", ())),
                    "skills": [_printed_skill(skill, include_forms=True, rules=c.get("status_rules", self._game.status_rules)) for skill in c.get("skills", ())],
                } for c in team],
            } for side, team in rosters.items()],
            "statuses": statuses,
            "actions": actions,
            "ability_effects": {name: rule.get("description", "") for name, rule in self._game.ability_rules.items()},
        }

    def _team_status_details(self, player):
        details = {}
        anchor = next((c for c in player.characters if c.is_alive), player.characters[0] if player.characters else None)
        if anchor is None:
            return details
        for name in player.team_statuses:
            fields = self._game.status_rules.get(name, {}).get("display_fields")
            if not fields:
                continue
            lines = []
            for spec in fields:
                val = read_value(compile_value(spec["value"]), anchor, {})
                formatted = self._format_status_field(spec, val, self._game.status_rules)
                if formatted is not None:
                    label = spec.get("label")
                    lines.append(f"{label}：{formatted}" if label else formatted)
            if lines:
                details[name] = lines
        return details

    def _player(self, player):
        own = player is self._viewer
        zones = player.cardspace
        return {
            "side": player.side, "name": player.name, "speed": player.speed,
            "team_statuses": dict(player.team_statuses),
            "team_status_details": self._team_status_details(player),
            "cost": {"available": player.available_cost, "refill": player.max_cost, "spent": player.used_cost},
            "placement_ended": player in self._game.ended_player,
            "characters": [self._character(c, own) for c in player.characters],
            "draw_count": len(zones.draw.content), "hand_count": len(zones.hand.content),
            "decisive_count": len(zones.decisive.content) if any(c.deck_name == "decisive"
                for actor in player.characters for c in actor.skills) else None,
            "delayed_discard_count": len(zones.delayed_discard.content),
            "out_of_combat_count": len(zones.out_of_combat.content),
            "hand": [{**_visible_card(c), "action_key": hand_key(c), "use_restricted": c.character.skill_restricted(c)}
                     for c in zones.hand.content] if own else None,
            "delayed_discard": [_visible_card(c) for c in zones.delayed_discard.content] if own else None,
            "out_of_combat": [_visible_card(c) for c in zones.out_of_combat.content] if own else None,
        }

    @staticmethod
    def _format_status_field(spec, value, rules):
        fmt = spec.get("format", "plain")
        empty = spec.get("empty")
        if fmt == "status_map":
            if not isinstance(value, dict):
                return empty
            excluded = set(spec.get("exclude", ()))
            parts = [f"{rules.get(k, {}).get('display_name', k)} {v}" for k, v in value.items() if k not in excluded and v]
            return "、".join(parts) if parts else (empty if empty is not None else "无")
        if value is None:
            return empty
        return str(value)

    @classmethod
    def _status_details(cls, c):
        details = {}
        for name in c.statuses:
            if name in c.team_statuses:
                continue
            fields = c.status_rules.get(name, {}).get("display_fields")
            if not fields:
                continue
            lines = []
            for spec in fields:
                val = read_value(compile_value(spec["value"]), c, {})
                formatted = cls._format_status_field(spec, val, c.status_rules)
                if formatted is not None:
                    label = spec.get("label")
                    lines.append(f"{label}：{formatted}" if label else formatted)
            if lines:
                details[name] = lines
        return details

    def _character(self, c, own):
        passive_values = {
            spec["name"]: value for spec in c.passive_skill_data
            if isinstance(spec, dict) and "display_value" in spec
            and (value := read_value(compile_value(spec["display_value"]), c, {})) is not None
        }
        stored_dice = {}
        for passive in c.passive_skill_data:
            if not isinstance(passive, dict) or "display_die" not in passive:
                continue
            fields = passive["display_die"]
            face = c.rule_state.get(fields["printing"])
            stored_dice[passive["name"]] = {
                "die": _printed_die(face) if face else None,
                "label": c.rule_state.get(fields["label"]), "turn": c.rule_state.get(fields["turn"]),
            }
        return {
            "id": c.id, "printed_id": c.data["id"], "name": c.name, "title": c.data.get("title"), "faction": c.faction,
            "rank": c.rank.name, "alive": c.is_alive, "hp": c.hp, "max_hp": c.max_hp, "speed": c.speed,
            "lightcore_hp": c.lightcore_hp, "max_lightcore_hp": c.max_lightcore_hp,
            "initial_max_lightcore_hp": c.initial_lightcore_max(c.original_max_hp),
            "shields": {"normal": c.shield, "reinforced": c.reinforced_shield, "concept": c.concept_shield},
            "statuses": {k: n for k, n in c.statuses.items() if k not in c.team_statuses},
            "status_details": self._status_details(c),
            "passive_values": passive_values,
            **({"stored_dice": stored_dice} if stored_dice else {}),
            "bleed_burst": "Bleed" in c.active_statuses,
            "ability_effects": dict(c.ability_effects),
            "reserved_dice": [{"skill": reserve.template.card.name, "position": reserve.template.position,
                               "remaining": reserve.remaining}
                              for reserve in c.reserved_dice],
            "status_overflow": {name: {"amount": n, "threshold": c.status_rules.get(name, {}).get("overflow_threshold")}
                                for name, n in c.status_overflow.items()},
            "cost": {"available": c.available_cost, "refill": c.independent_cost, "spent": c.used_independent_cost},
            "duels": {"max": c.max_duels, "used": c.used_duels if own or self._game.cards_revealed else None},
        }

    def _board_visible(self, card):
        return _board_visible_to(card, self._viewer)

    def _board_card(self, card):
        return _visible_card(card) if self._board_visible(card) else {"hidden": True}

    def _suspended(self):
        game = self._game
        result = []
        for space, card, die, source in game.pipeline.suspended_uses():
            number = None
            if space is None:
                index = game.pipeline.current_step_index
                node = game.pipeline.step_list[index].id if index >= 0 else None
                kind = _PHASES.get(node, "turn_start")
            else:
                number = space.current_duel_index + 1
                if space is game.duelspace:
                    kind = "regular"
                elif space is game.pre_reveal.space:
                    kind = "pre_reveal"
                else:
                    kind = "instant"
                    number = game.special.duels.index(space.space[number - 1]) + 1
            visible = card is not None and self._board_visible(card)
            result.append({"kind": kind, "duel_number": number, "side": card.player.side if card else None,
                           "card_id": card.id if visible else None, "card_name": card.name if visible else None,
                           "die_position": die.position if die and visible else None, "source_name": source})
        return result

    def _combat(self):
        game = self._game
        space = game.active_duelspace
        index = space.current_duel_index
        early = space is game.pre_reveal.space
        instant = space is game.pipeline.interrupt_space
        pipes = game.pipeline.side_pipelines
        rear_pipes = game.pipeline.rear_side_pipelines
        all_pipes = [*pipes.values(), *rear_pipes.values()]
        if not early and not instant and (not game.cards_revealed or any(
                pipe.card is not None and not self._board_visible(pipe.card) for pipe in all_pipes)):
            return None
        sides = []
        for player in game.players:
            pipe = pipes[player.side]
            card, die = pipe.card, pipe.die
            target = die.attack_target if die is not None and die.attack_redirected else pipe.target
            rear_pipe = rear_pipes.get(player.side)
            r_card = rear_pipe.card if rear_pipe is not None else None
            r_die = rear_pipe.die if rear_pipe is not None else None
            r_target = (r_die.attack_target if r_die is not None and r_die.attack_redirected
                        else rear_pipe.target if rear_pipe is not None else None)
            rear_view = {
                "node": rear_pipe.current_node.id if rear_pipe and rear_pipe.current_node else None,
                "waiting_at": rear_pipe.blocked_at.id if rear_pipe and rear_pipe.blocked_at else None,
                "card_id": r_card.id if r_card is not None else None,
                "card_instance_id": r_card.instance_id if r_card is not None else None,
                "play_mode": "rear",
                "range_deficit": r_card.range_deficit if r_card is not None else 0,
                "character_id": r_card.character.id if r_card is not None else None,
                "target_id": r_target.id if r_target is not None and r_card is not None else None,
                "die_number": r_card.current_dice_index + 1 if r_die is not None else None,
                "die": _live_die(r_die, step_index=r_card.current_dice_index + 1 if r_die is not None and r_card is not None else None),
            } if (r_card is not None or r_die is not None) else None
            sides.append({
                "side": player.side, "node": pipe.current_node.id if pipe.current_node else None,
                "waiting_at": pipe.blocked_at.id if pipe.blocked_at else None,
                "card_id": card.id if card is not None else None,
                "card_instance_id": card.instance_id if card is not None else None,
                "play_mode": space.space[index].play_mode(card) if (early or instant) and card is not None else None,
                "range_deficit": card.range_deficit if card is not None else 0,
                "character_id": card.character.id if card is not None else None,
                "target_id": target.id if target is not None and card is not None else None,
                "die_number": card.current_dice_index + 1 if die is not None else None,
                "die": _live_die(die, step_index=card.current_dice_index + 1 if die is not None and card is not None else None),
                "rear": rear_view,
            })
        number = index + 1 if 0 <= index < len(space.space) else None
        if instant and number is not None:
            slot = space.space[index]
            if slot in game.special.duels:
                number = game.special.duels.index(slot) + 1
        return {"kind": "instant" if instant else "pre_reveal" if early else "regular", "duel_number": number,
                "round_id": game.pipeline.round_id, "sides": sides, "suspended": self._suspended()}
