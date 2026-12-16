from decimal import Decimal
import operator
import random

from entry.authority import action_by, trait_rank
from entry.entry import Entry, EntryExecution, TriggerType, character_of, kind_of
from entry.effects import GRADE_RANK
from entry.play_conditions import record_card_play
from entry.program import adjusted_value
from entry.scheduling import schedule_effect
from pipeline import timings
from models.card import Card, CardState
from models.costs import placement_permission, split_price
from models.character import SHIELD_FIELDS, _public_amount
from models.die_response import DieResponse, SkillDieTemplate
from models.duel import DuelSlot, remaining_for_side, slot_offset
from models.actions import Internal, Parameter, Signature, implicit, on, option
from models.adjustment import pending_before
from models.opcode import OpCode
from models.values import ValueBounds


def handle_add(ctx):
    b, a = ctx.pop(), ctx.pop()
    ctx.push(a + b)


def handle_sub(ctx):
    b, a = ctx.pop(), ctx.pop()
    ctx.push(a - b)


def handle_mul(ctx):
    b, a = ctx.pop(), ctx.pop()
    ctx.push(a * b)


def handle_clamp(ctx):
    hi, lo, value = ctx.pop(), ctx.pop(), ctx.pop()
    ctx.push(max(lo, min(hi, value)))


_BINARY_OPERATIONS = {
    OpCode.DIVIDE: operator.truediv, OpCode.MAX: max,
    OpCode.PAIR: lambda left, right: (left, right), OpCode.IS: operator.is_, OpCode.FLOOR_DIV: operator.floordiv, OpCode.MIN: min,
    OpCode.COALESCE: lambda value, default: default if value is None else value,
    OpCode.ALL_IN: lambda members, collection: all(item in collection for item in members),
    OpCode.LT: operator.lt, OpCode.LE: operator.le, OpCode.GT: operator.gt,
    OpCode.GE: operator.ge, OpCode.EQ: operator.eq, OpCode.AND: lambda a, b: bool(a and b), OpCode.OR: lambda a, b: bool(a or b),
}


def handle_binary(ctx):
    right, left = ctx.pop(), ctx.pop()
    ctx.push(_BINARY_OPERATIONS[ctx.current_op](left, right))


def handle_when(ctx):
    block, condition = ctx.pop(), ctx.pop()
    if condition:
        return ctx.eval_block(block)


def handle_if_else(ctx):
    otherwise, then, condition = ctx.pop(), ctx.pop(), ctx.pop()
    return ctx.eval_block(then if condition else otherwise)


VALUE_RESOLVERS = (OpCode.RESOLVE_DIE_LEVEL, OpCode.RESOLVE_FINAL_SCORE, OpCode.RESOLVE_CLASH_SCORE)


def handle_resolve_value(ctx):
    value, die = ctx.pop(), ctx.pop()
    return die.record_value(ctx.current_op, ctx.event["value_ref"].apply(value))


def handle_range_deficit(ctx):
    value, card = ctx.pop(), ctx.pop()
    deficit = min(3, max(0, int(ctx.event["value_ref"].apply(value))))
    if deficit == 3:
        # Two levels still apply if a protection intercepts the blanking at level three.
        card.range_deficit = 2
        ctx.push(card)
        ctx.execute_op(OpCode.NEGATE_SKILL, invalidation="range")
    else:
        card.range_deficit = deficit
    return card.range_deficit


def handle_value_bound(ctx):
    bound, value_ref = ctx.pop(), ctx.pop()
    if ctx.current_op == OpCode.VALUE_FLOOR:
        value_ref.set_floor(bound)
    else:
        value_ref.set_ceiling(bound)


def _usable_component(component):
    card = getattr(component, "card", component)
    return not component.destroyed and (card is None or (
        not card.destroyed and card.state != CardState.NEGATED
        and (card.character is None or card.character.is_alive)))


def handle_final_add(ctx):
    amount, component = ctx.pop(), ctx.pop()
    if _usable_component(component):
        if not getattr(component, "fixed_scores", False):
            component.positive_modifiers["final_bonus"] = component.positive_modifiers.get("final_bonus", 0) + max(0, amount)
            component.final_bonus += amount
        return component.final_bonus


def handle_die_base_add(ctx):
    amount, die = ctx.pop(), ctx.pop()
    if _usable_component(die):
        if not die.fixed_scores:
            die.positive_modifiers["base_value"] = die.positive_modifiers.get("base_value", 0) + max(0, amount)
            die.base_value += amount
        return die.base_value


def handle_skill_level_add(ctx):
    amount, card = ctx.pop(), ctx.pop()
    if _usable_component(card):
        card.positive_modifiers["level_bonus"] = card.positive_modifiers.get("level_bonus", 0) + max(0, amount)
        card.level_bonus += amount
        for die in ctx.side_active_dice(card.player.side) if card.player else ():
            if die is not None and die.card is card:
                die.refresh_resolved_level()
        return card.level_bonus


def handle_die_level_add(ctx):
    amount, die = ctx.pop(), ctx.pop()
    if _usable_component(die):
        die.add_levels(amount)
        return die.level.value


def handle_repeat_die(ctx):
    die = ctx.pop()
    return die.card is not None and _usable_component(die) and die.request_repeat()


def handle_capture_skill_die(ctx):
    position, card = ctx.pop(), ctx.pop()
    ctx.push(SkillDieTemplate.capture(card, position))


def handle_grant_die_response(ctx):
    amount, stage, through_turn, trigger = ctx.pop(), ctx.pop(), ctx.pop(), ctx.pop()
    count, template, holder = ctx.pop(), ctx.pop(), ctx.pop()
    if template is None or not holder.is_alive or count <= 0:
        return False
    holder.reserved_dice.append(DieResponse(template, trigger, count, through_turn, stage, amount))
    return True


def handle_prepend_printed_die(ctx):
    count, printing, card = ctx.pop(), ctx.pop(), ctx.pop()
    if card is not None and _usable_component(card):
        card.prepend_printed_die(printing, count, extra_entries=ctx.event["extra_entries"])


def handle_next_die_on_card(ctx):
    card = ctx.pop()
    ctx.push(next(card.planned_dice(ctx.game, after_current=True), None) if card else None)


def handle_queue_hit(ctx):
    targeted = ctx.current_op == OpCode.QUEUE_TARGET_HIT
    target = ctx.pop() if targeted else None
    origin, mode, die = ctx.pop(), ctx.pop(), ctx.pop()
    if mode not in ("full", "damage_only", "effects_only"):
        raise ValueError(f"未知命中结算方式 {mode!r}")
    if die is not None and die.is_attack and _usable_component(die):
        if targeted and (target is None or not target.is_alive):
            return False
        recipient = target if targeted else die.hit_target
        die.queued_hits.append((mode, origin, recipient) if recipient is not None else (mode, origin))
        return True
    return False


def handle_skip_round(ctx):
    die = ctx.pop()
    pair = ctx.game.pipeline.current_clash_pair
    if pair is not None and die in pair.all_dice():
        pair.skipped = True
        return True
    return False


def handle_draw_clash(ctx):
    die = ctx.pop()
    pair = ctx.game.pipeline.current_clash_pair
    if pair and die in pair.all_dice() and not die.destroyed:
        pair.drawn = True
        return True
    return False


def handle_unopposed_result(ctx):
    result, die = ctx.pop(), ctx.pop()
    if result not in ("win", "lose", "draw"):
        raise ValueError(f"未知的拼点结果 {result!r}")
    pair = ctx.game.pipeline.current_clash_pair
    if pair is not None and die in pair.all_dice() and not die.destroyed:
        pair.unopposed_results[die] = result
        return True
    return False


def handle_choose_card(ctx):
    specification, candidates = ctx.pop(), ctx.pop()
    return ctx.game.special.choose_card(ctx, candidates, specification)


def handle_choose_option(ctx):
    specification = ctx.pop()
    return ctx.game.special.choose_option(ctx, specification)


def handle_choose_character(ctx):
    specification, candidates = ctx.pop(), ctx.pop()
    return ctx.game.special.choose_character(ctx, candidates, specification)


def handle_insert_skill(ctx):
    anchor, use = ctx.pop(), ctx.pop()
    return ctx.game.special.insert_skill(use, anchor, ctx)


def handle_set_component_state(ctx):
    value, key, component = ctx.pop(), ctx.pop(), ctx.pop()
    if component is not None and _usable_component(component):
        if isinstance(component, Card) and key == "blank_skill":
            # Older packs authored a seal through the generic skill-state opcode.
            if value:
                ctx.push(component)
                return ctx.execute_op(OpCode.NEGATE_SKILL, invalidation="blank")
            component.seal_actions = ()
        else:
            component.use_state[key] = value
        return value


def handle_set_status_overflow(ctx):
    value, name, holder = ctx.pop(), ctx.pop(), ctx.pop()
    if type(value) is not int or value < 0:
        raise ValueError("状态累计溢出量须为非负整数")
    if holder is None:
        return
    if value:
        holder.status_overflow[name] = value
    else:
        holder.status_overflow.pop(name, None)
    return value


def handle_set_character_state(ctx):
    value, key, actor = ctx.pop(), ctx.pop(), ctx.pop()
    if actor is not None and actor.is_alive:
        state = actor.turn_state if ctx.current_op == OpCode.SET_TURN_STATE else actor.rule_state
        state[key] = value
        return value


def handle_set_sustained_stacks(ctx):
    amount, source, name, holder = ctx.pop(), ctx.pop(), ctx.pop(), ctx.pop()
    if holder is not None and holder.is_alive:
        return holder.set_sustained_stacks(name, source, amount)


def handle_map_or_filter(ctx):
    block, items = ctx.pop(), ctx.pop()
    filtering = ctx.current_op == OpCode.FILTER
    result = []
    for item in tuple(items):
        if ctx.executions and ctx.executions[-1].cancelled:
            break
        surrounding, ctx.stack = ctx.stack, []
        try:
            with ctx.binding(item=item):
                ctx.eval_block(block)
            if ctx.executions and ctx.executions[-1].cancelled:
                break
            if len(ctx.stack) != 1:
                raise ValueError("集合表达式必须产生一个结果")
            value = ctx.pop()
        finally:
            ctx.stack = surrounding
        if not filtering or value:
            result.append(item if filtering else value)
    ctx.push(result)


def handle_lookup(ctx):
    default, key, source = ctx.pop(), ctx.pop(), ctx.pop()
    if source is None:
        ctx.push(default)
        return
    try:
        ctx.push(source[key])
    except (KeyError, IndexError):
        ctx.push(default)


def handle_zone_cards(ctx):
    name, player = ctx.pop(), ctx.pop()
    ctx.push(player.cardspace.zone(name).content if player is not None else ())


def handle_place_in_duel(ctx):
    slot, card = ctx.pop(), ctx.pop()
    space = ctx.game.active_duelspace.space
    if card is not None and slot in space:
        return ctx.game.place_in_duel(card.player.side, card, space.index(slot))
    return False


def handle_slot_cards(ctx):
    side, slot = ctx.pop(), ctx.pop()
    if slot is None:
        ctx.push([])
        return
    if ctx.current_op == OpCode.REAR_SLOT_CARDS:
        ctx.push(list(slot.get_rear_content(side)))
        return
    if ctx.current_op == OpCode.REMAINING_CARDS:
        ctx.push(remaining_for_side(slot, side))
        return
    ctx.push(slot.all_side_cards(side))


def handle_rear_capacity(ctx):
    if ctx.current_op == OpCode.SET_REAR_CAPACITY:
        amount, side, slot = ctx.pop(), ctx.pop(), ctx.pop()
        if slot is None:
            return None
        return slot.set_rear_capacity(side, amount)
    side, slot = ctx.pop(), ctx.pop()
    ctx.push(slot.get_rear_capacity(side) if slot is not None else 0)


def handle_opponent(ctx):
    player = ctx.pop()
    if player not in ctx.game.players:
        raise ValueError("查询对手需要对局中的一个席位")
    ctx.push(next(other for other in ctx.game.players if other is not player))


def handle_slot_offset(ctx):
    offset, space = ctx.pop(), ctx.pop()
    ctx.push(slot_offset(space, offset))


def handle_skill_restricted(ctx):
    card, character = ctx.pop(), ctx.pop()
    ctx.push(character.skill_restricted(card))


def handle_with_bindings(ctx):
    block, names = ctx.pop(), ctx.pop()
    if (not isinstance(names, (list, tuple))
            or not all(isinstance(name, str) and name.isidentifier() and not name.startswith("_") for name in names)
            or len(set(names)) != len(names)):
        raise ValueError("绑定需要一组互不重复的公开字段名")
    values = [ctx.pop() for _ in names]
    bindings = {**ctx.event.get("bindings", {}), **dict(zip(names, reversed(values)))}
    with ctx.binding(bindings=bindings):
        return ctx.eval_block(block)


def handle_each(ctx):
    action, items = ctx.pop(), ctx.pop()
    for item in tuple(items):
        if ctx.executions and ctx.executions[-1].cancelled:
            break
        with ctx.binding(item=item):
            ctx.eval_block(action)


def handle_publish(ctx):
    fields, name = ctx.pop(), ctx.pop()
    if not isinstance(name, str) or not isinstance(fields, dict):
        raise ValueError("发布事件需要事件名和具名字段")
    ctx.publish(name, fields)


def handle_first_in_order(ctx):
    first, items = ctx.pop(), ctx.pop()
    ctx.push(sorted(items, key=lambda item: item is not first))


def handle_skill_use_count(ctx):
    skill_id, actor = ctx.pop(), ctx.pop()
    ctx.push(ctx.game.turn_history.skill_uses[actor, skill_id])


def handle_clash_count(ctx):
    position, result, subject = ctx.pop(), ctx.pop(), ctx.pop()
    ctx.push(ctx.game.turn_history.clash_count(subject, result, position))


def handle_duel_offset(ctx):
    offset = ctx.pop()
    series, index = ctx.game.duel_position()
    ctx.push((series, index + offset))


def handle_round_trigger_count(ctx):
    key, character = ctx.pop(), ctx.pop()
    ctx.push(character.round_triggers[key])


def handle_record_round_trigger(ctx):
    key, character = ctx.pop(), ctx.pop()
    character.round_triggers[key] += 1


def handle_set_skill_form(ctx):
    key, card = ctx.pop(), ctx.pop()
    if card is not None and _usable_component(card):
        card.set_form(key)


def handle_split_clash(ctx):
    die = ctx.pop()
    pair = ctx.game.pipeline.current_clash_pair
    if pair is not None and die in pair.all_dice():
        pair.split = True


def handle_transfer_remaining_dice(ctx):
    receiving, giving = ctx.pop(), ctx.pop()
    if giving is not None and _usable_component(giving) and _usable_component(receiving):
        receiving.take_remaining_dice(giving)


def handle_take_hand_card(ctx):
    receiver, target = ctx.pop(), ctx.pop()
    if target is None or not target.is_alive or not receiver.is_alive:
        return None
    from entry.collection_operations import random_item
    if target.player is receiver.player:
        return None
    ctx.eval_block(random_item(tuple(target.player.cardspace.hand.content)))
    if ctx.executions and ctx.executions[-1].cancelled:
        return None
    card = ctx.pop()
    if card is not None:
        return ctx.eval_block([target.player, card, receiver, OpCode.TRANSFER_HAND_CARD])


def handle_transfer_hand_card(ctx):
    receiver, card, giver = ctx.pop(), ctx.pop(), ctx.pop()
    if receiver is None or not receiver.is_alive or card is None or card.player is not giver:
        return None
    hand = giver.cardspace.hand
    if card not in hand.content:
        return None
    if card.character is receiver:
        return card
    destination = receiver.player.cardspace.hand
    card.set_controller(receiver)
    if hand is not destination:
        hand.move_card_to(card, destination)
    ctx.record("hand_card_taken", receiver=receiver.combat_name, from_side=giver.side)
    return card


def handle_choose_slot(ctx):
    continuation, candidates, subject = ctx.pop(), ctx.pop(), ctx.pop()
    return ctx.game.special.choose_slot(ctx, subject, candidates, continuation)


def handle_next_turn_duels(ctx):
    amount, target = ctx.pop(), ctx.pop()
    if target.is_alive:
        target.next_turn_duels += amount
        return target.next_turn_duels


def handle_turn_duels_add(ctx):
    amount, target = ctx.pop(), ctx.pop()
    if target.is_alive:
        target.turn_duel_bonus += amount
        return target.max_duels


def handle_turn_cost_add(ctx):
    amount, pool = ctx.pop(), ctx.pop()
    if getattr(pool, "is_alive", True):
        pool.turn_cost_adjustment += max(-pool.available_cost, amount)
        return pool.available_cost


def handle_turn_draw_count(ctx):
    count = ctx.pop()
    ctx.pop()  # drawing player
    return max(0, count)


def handle_draw(ctx):
    count, player = ctx.pop(), ctx.pop()
    draw = player.cardspace.draw
    moved = 0
    for _ in range(min(max(0, count), len(draw.content))):
        if not draw.content:
            break
        draw.move_card_to(0, player.cardspace.hand)
        moved += 1
    ctx.event["moved"] = moved
    if moved:
        ctx.record("cards_drawn", side=player.side, count=moved)


def handle_reset_cost(ctx):
    """Replace one team's common and personal budgets and reset the spent counters."""
    personal, common, player = ctx.pop(), ctx.pop(), ctx.pop()
    if common < 0 or personal < 0:
        raise ValueError("费用额度不能为负数")
    ctx.event.update(common=common, personal=personal)
    player.max_cost = common
    player.used_cost = 0
    player.turn_cost_adjustment = 0
    for character in player.characters:
        character.independent_cost = personal
        character.used_independent_cost = 0
        character.turn_cost_adjustment = 0


def handle_pay_cost(ctx):
    """Charge the amount left on the stack after BEFORE PAY_COST, personal funds first."""
    amount, card = ctx.pop(), ctx.pop()
    prepaid = bool(card.use_state.pop("cost_prepaid", False))
    cost = 0 if prepaid else max(0, amount)
    ctx.event.update(amount=cost, prepaid=prepaid)
    player, character = card.player, card.character
    if (character is None or character.player is not player or not character.is_alive
            or character.skill_restricted(card)
            or card.destroyed or card.state == CardState.NEGATED):
        ctx.event["failure_reason"] = "技能当前不可使用"
        return False
    personal, common = split_price(cost, character.available_cost)
    if common > player.available_cost:
        ctx.event["failure_reason"] = f"费用不足（需 {cost}，现有 {personal + max(0, player.available_cost)}）"
        return False
    extra = card.data.get("resource_cost")
    if extra and not card.blanked and not card.ignore_conditions:
        ctx.stack.extend((character, extra["status"], extra["amount"]))
        spend = ctx.execute_op(OpCode.SPEND_STATUS, require_full=True, result_field=None)
        if not spend or spend["result"] is None or not spend.get("paid_in_full"):
            key = spend["status"] if spend else extra["status"]
            status = character.status_rules.get(key, {}).get("display_name", key)
            available = spend.get("available_before") if spend else None
            needed = spend.get("amount") if spend else None
            if isinstance(needed, int) and available is not None and available < needed:
                ctx.event["failure_reason"] = f"{status}不足（需 {needed}，现有 {available}）"
            else:
                ctx.event["failure_reason"] = f"{status}支付受阻"
            return False
        ctx.event["resource_paid"] = {"status": spend["status"], "amount": spend["result"]}
        if not character.is_alive or card.destroyed or card.state == CardState.NEGATED:
            ctx.event["failure_reason"] = "技能当前不可使用"
            return False
        personal, common = split_price(cost, character.available_cost)
        if common > player.available_cost:
            ctx.event["failure_reason"] = f"费用不足（需 {cost}，现有 {personal + max(0, player.available_cost)}）"
            return False
    character.used_independent_cost += personal
    player.used_cost += common
    ctx.event.update(paid=True, personal_spent=personal, common_spent=common)
    if ctx.event.get("use_discount"):
        ctx.record("discount_used", card=card.name, discount=ctx.event["use_discount"], paid=cost)
    return True


def handle_next_turn_cost(ctx):
    amount, player = ctx.pop(), ctx.pop()
    player.next_turn_common_cost += amount
    return player.next_turn_common_cost


def handle_set_card_face(ctx):
    face, card = ctx.pop(), ctx.pop()
    states = {"up": CardState.PLACED_FACE_UP, "down": CardState.PLACED_FACE_DOWN}
    if face not in states:
        raise ValueError(f"未知卡牌朝向 {face!r}")
    if card.state in states.values() and card.state != states[face]:
        card.state = states[face]
        ctx.record("card_face_changed", card=card.name if face == "up" else None, face=face)


def handle_placement_lock(ctx):
    locked, card = ctx.pop(), ctx.pop()
    if type(locked) is not bool:
        raise ValueError("位置锁定需要布尔值")
    locks = ctx.game.special.locked_cards
    if (card in locks) != locked:
        if locked:
            locks.add(card)
        else:
            locks.discard(card)
        ctx.record("placement_lock", locked=locked,
                   card=card.name if card.state == CardState.PLACED_FACE_UP else None)


def handle_place(ctx):
    card, idx, side = ctx.pop(), ctx.pop(), ctx.pop()
    game = ctx.game
    if idx < 0:
        raise ValueError("交锋索引不能为负")
    if (getattr(card, "destroyed", False) or card.player.side != side
            or not card.character.is_alive or not card.meets_use_requirements()
            or any(card in placed.all_side_cards(side) for placed in game.board_slots())):
        return False
    rear = ctx.event.get("rear_placement") is card
    special = ctx.event.get("special_placement") is card
    if special and not rear and (card not in card.player.cardspace.hand.content
                                 or not game.special.may_place(card)
                                 or game.special.first_open_slot(side) != idx):
        return False
    if special and rear and (card not in card.player.cardspace.hand.content
                             or not game.special.may_place_rear(card, idx)):
        return False
    queued = ctx.event.get("queued_placement") is card
    space = game.duelspace if special or queued or ctx.event.get("regular_placement") else game.active_duelspace
    # Opening a new numbered pre-reveal duel requires a player's attack declaration.
    if (space is not game.duelspace or rear) and idx >= len(space.space):
        return False
    if rear and not space.space[idx].can_accept_rear(side):
        return False
    # Regular rear placement pays at submission. Only special declarations pay here.
    if special and (permission := placement_permission(card, special=True, rear=rear)):
        owner = card.character
        if not owner.spend_ability_effect(owner.ability_permission(permission)):
            return False
        if not owner.is_alive or card.destroyed or card not in owner.player.cardspace.hand.content:
            return False
        if rear:
            if not space.space[idx].can_accept_rear(side):
                return False
        elif owner.used_duels >= owner.max_duels or game.special.first_open_slot(side) != idx:
            return False
    zones = card.player.cardspace
    record_card_play(card, from_hand=card in zones.hand.content)
    while idx >= len(space.space):
        space.append_new_duel(DuelSlot(game))
    slot = space.space[idx]
    side_cards = slot.all_side_cards(side)
    if (space is game.duelspace and card.character and not (rear and queued)
            and not any(c.character is card.character for c in side_cards if isinstance(c, Card))):
        card.character.used_duels += 1
    if rear:
        slot.add_rear_content(side, card)
    else:
        slot.add_content(side, card)
    face_up = game.cards_revealed or space is not game.duelspace
    card.state = CardState.PLACED_FACE_UP if face_up else CardState.PLACED_FACE_DOWN
    for zone in zones.piles():
        if card in zone.content:
            zone.remove_card(zone.content.index(card))
            break
    return True


def handle_replace_skill(ctx):
    old_card, card = ctx.pop(), ctx.pop()
    return ctx.game.special.exchange(card, old_card)


def handle_roll_update(ctx):
    amount, mode, die = ctx.pop(), ctx.pop(), ctx.pop()
    if mode not in ("set", "add"):
        raise ValueError(f"未知的掷骰修正 {mode!r}")
    if die.fixed_scores:
        return
    if ctx.current_op == OpCode.QUEUE_ROLL_UPDATE:
        ctx.roll_adjustments.setdefault(die, []).append((mode, amount))
    else:
        updated = amount if mode == "set" else die.value + amount
        die.value = min(updated, die.value) if die.increases_suppressed else updated


class RankedDamageModifier(tuple):
    """Keep the public (kind, amount, grade) while retaining the issuing action."""

    def __new__(cls, values, action):
        mod = super().__new__(cls, values)
        mod.action = action
        return mod

    def __getnewargs__(self):
        return tuple(self), self.action


def handle_damage_modifier(ctx):
    grade, amount, kind, channel = ctx.pop(), ctx.pop(), ctx.pop(), ctx.pop()
    ctx.pop()  # Subject of the range/authority check.
    if not isinstance(channel, list):
        raise ValueError("修正需要待结算的命中或伤害通道")
    if kind not in ("damage_add", "damage_multiply", "armor") or grade not in GRADE_RANK:
        raise ValueError(f"无效的伤害修正 {kind!r} / {grade!r}")
    modifier = (kind, amount, grade)
    if is_damage_reduction(kind, amount):
        modifier = RankedDamageModifier(modifier, ctx.action_authority())
    channel.append(modifier)


def is_damage_reduction(kind, value):
    return (kind == "armor" and value > 0 or kind == "damage_add" and value < 0
            or kind == "damage_multiply" and value < 1)


def reduction_blocked(protections, action):
    return any(not action.overcomes(guard.authority, guard.player) for guard in protections)


def handle_shield_defense(ctx):
    rule, holder, channel = ctx.pop(), ctx.pop(), ctx.pop()
    if not isinstance(channel, list):
        raise ValueError("护盾防卫需要待结算的防卫通道")
    if not isinstance(rule, (list, tuple)):
        raise ValueError("护盾防卫需要可执行的规则代码块")
    channel.append((holder, rule, ctx.event.get("authority", 0), ctx.event.get("_authority_owner")))


def _apply_shield_settlement(ctx, holder, shield_kind, requested, *, blocked=None):
    settlement = ctx.event.get("_shield_settlement")
    if settlement is None:
        raise ValueError("护盾结算指令只能在伤害护盾结算期间使用")
    if holder is None or not holder.is_alive:
        return 0
    field = SHIELD_FIELDS[shield_kind]
    balance = Decimal(str(getattr(holder, field)))
    req = max(Decimal(0), Decimal(str(requested)))
    spent = min(balance, req)
    if blocked is not None:
        cap = min(settlement["remaining"], max(Decimal(0), Decimal(str(blocked))))
        if spent < req:
            cap = min(cap, (spent * max(Decimal(0), Decimal(str(blocked)))) // req)
        if cap <= 0:
            return 0
        setattr(holder, field, _public_amount(balance - spent))
        settlement["remaining"] -= cap
        settlement["absorbed"][field] = _public_amount(Decimal(str(settlement["absorbed"].get(field, 0))) + cap)
        if holder is not settlement["target"]:
            settlement["borrowed_absorbed"].append({
                "holder": holder.combat_name, "field": field,
                "spent": _public_amount(spent), "blocked": _public_amount(cap),
            })
        return _public_amount(cap)
    if spent <= 0:
        return 0
    setattr(holder, field, _public_amount(balance - spent))
    settlement["eroded"][field] = _public_amount(Decimal(str(settlement["eroded"].get(field, 0))) + spent)
    if holder is not settlement["target"]:
        settlement["borrowed_eroded"].append({
            "holder": holder.combat_name, "field": field, "worn": _public_amount(spent),
        })
    return _public_amount(spent)


def handle_shield_absorb(ctx):
    blocked_damage, shield_cost, shield_kind, holder = ctx.pop(), ctx.pop(), ctx.pop(), ctx.pop()
    return _apply_shield_settlement(ctx, holder, shield_kind, shield_cost, blocked=blocked_damage)


def handle_shield_erode(ctx):
    amount, shield_kind, holder = ctx.pop(), ctx.pop(), ctx.pop()
    return _apply_shield_settlement(ctx, holder, shield_kind, amount)


def handle_skip_shield_erosion(ctx):
    shield_kind = ctx.pop()
    settlement = ctx.event.get("_shield_settlement")
    if settlement is None:
        raise ValueError("SKIP_SHIELD_EROSION 只能在伤害护盾结算期间使用")
    field = SHIELD_FIELDS[shield_kind]
    if field in settlement["erode_pools"]:
        settlement["erode_pools"].remove(field)
        return True
    return False


def handle_roll(ctx):
    die, bonus, high, low = ctx.pop(), ctx.pop(), ctx.pop(), ctx.pop()
    ctx.stack.extend((die, low, high, bonus))
    rolled = ctx.execute_op(OpCode.SAMPLE_ROLL_VALUE)
    if rolled is None:
        ctx.current_op = None
        return
    if ctx.event.get("clash_roll"):
        ctx.stack.extend((die, rolled))
        rolled = ctx.execute_op(OpCode.SELECT_ROLL_VALUE, low=low, high=high, bonus=bonus)
        if rolled is None:
            ctx.current_op = None
            return
    die.value = rolled if die.fixed_scores else max(low, min(high, rolled))
    for mode, amount in ctx.roll_adjustments.pop(die, ()):
        ctx.eval_block([die, mode, amount, OpCode.UPDATE_ROLL])
    if getattr(die, "card", None) is not None:
        ctx.dispatch_pipeline(timings.ON_VARIABLE_VALUE_SET, source=die.card.character, die=die,
                              card=die.card, value=die.value, duel=ctx.event.get("duel"))
    return die.value


def handle_reroll_die(ctx):
    die = ctx.pop()
    pair = ctx.game.pipeline.current_clash_pair
    if die is None or not _usable_component(die):
        return False
    if pair is None:
        if not ctx.event.get("solo_score_ready") or ctx.event.get("die") is not die:
            return False
        fields = dict(target=ctx.event.get("target"))
    else:
        if ctx.event.get("clash_pair") is not pair or die not in pair.all_dice():
            return False
        opponent = next((other for side, other in pair.dice_dict.items() if side != die.card.player.side), None)
        if opponent is None or not _usable_component(opponent):
            return False
        fields = dict(target=opponent.card.character, opponent_card=opponent.card, opponent_die=opponent)
    previous = die.value, die.final_score, die.clash_score
    ctx.stack.extend((1, die.roll_max, 0, die))
    if ctx.execute_op(OpCode.ROLL, clash_roll=False) is None:
        return False
    final = die.resolve_value(OpCode.RESOLVE_FINAL_SCORE, die.calculate_final_score(), **fields)
    if final is None or (pair is not None and die.resolve_value(OpCode.RESOLVE_CLASH_SCORE, final, **fields) is None):
        die.value, die.final_score, die.clash_score = previous
        return False
    if pair is not None:
        pair.rerolls += 1
        pair.compare_scores()
    ctx.record("die_rerolled", previous=previous[0], value=die.value)
    return True


def handle_sample_roll_value(ctx):
    bonus, high, low, die = ctx.pop(), ctx.pop(), ctx.pop(), ctx.pop()
    if die.fixed_scores:
        low, high, bonus = 1, die.roll_max, 0
    ctx.stack.extend((die, getattr(ctx.game, "rng", random).randint(low, high)))
    raw = ctx.execute_op(OpCode.RESOLVE_RAW_ROLL, low=low, high=high)
    if raw is None:
        ctx.current_op = None
        return
    ctx.stack.extend((die, raw))
    value = ctx.execute_op(OpCode.RESOLVE_ROLL_VALUE, low=low, high=high)
    if value is None:
        ctx.current_op = None
        return
    return max(low, min(high, value + bonus))


def handle_roll_value(ctx):
    value, die = ctx.pop(), ctx.pop()
    if ctx.current_op == OpCode.RESOLVE_ROLL_VALUE and die.fixed_scores:
        return ctx.event["value"]
    return value


def handle_defer_remaining_dice(ctx):
    slot, card = ctx.pop(), ctx.pop()
    return ctx.game.pipeline.defer_remaining_dice(card, slot)


def handle_pair_skill_copy(ctx):
    sample, card = ctx.pop(), ctx.pop()
    return ctx.game.pipeline.pair_skill_copy(card, sample)


def handle_move_card(ctx):
    zone, card = ctx.pop(), ctx.pop()
    if (card is None or card.destroyed and not ctx.event.get("allow_destroyed")
            or not card.character.is_alive or ctx.game.special.is_locked(card)):
        return False
    zones = card.player.cardspace
    destination = zones.zone(zone)
    if card in destination.content:
        return False
    for slot in ctx.game.board_slots():
        if slot.remove_card(card):
            ctx.game.pipeline.retire_moved_skill(slot, card)
            if zone == "out_of_combat":
                card.return_to_printed_owner()
                card.player.cardspace.out_of_combat.add_card(card)
            else:
                card.reset_for_draw()
                destination.add_card(card)
            return True
    for pile in zones.piles():
        if card in pile.content:
            if pile is zones.hand and ctx.event["play_from_hand"]:
                record_card_play(card)
            pile.move_card_to(card, destination)
            return True
    return False


def target_is_protected(ctx, die, target):
    duel = ctx.event.get("duel")
    if not getattr(duel, "preserve_target", False) or duel.attack_card is not die.card or target is duel.resolved_target:
        return False
    protection = trait_rank(die.card.data, "preserve_pre_reveal_target")
    return (not die.card.effect_disabled(protection, protected=True)
            and not ctx.action_authority().overcomes(protection, die.card.player))


def handle_route_die_attack(ctx):
    target, die = ctx.pop(), ctx.pop()
    if not die.is_attack or not _usable_component(die):
        return False
    if target_is_protected(ctx, die, target):
        return False
    die.attack_redirected = True
    die.attack_target = target
    return True


def handle_redirect_attack(ctx):
    new_target, die = ctx.pop(), ctx.pop()
    if die is None or not die.is_attack or not _usable_component(die):
        return False
    attacker = character_of(die)
    if new_target is not None and (
        not getattr(new_target, "is_alive", False)
        or getattr(new_target, "player", None) is getattr(attacker, "player", None)
    ):
        return False
    if target_is_protected(ctx, die, new_target):
        return False
    old_target = die.attack_target if die.attack_redirected else ctx.event.get("target")
    die.attack_redirected = True
    die.attack_target = new_target
    ctx.event["target"] = new_target
    ctx.record(
        "attack_redirected",
        actor=getattr(attacker, "combat_name", None),
        old_target=getattr(old_target, "combat_name", None),
        target=getattr(new_target, "combat_name", None),
    )
    return True


def handle_select_skill_target(ctx):
    card = ctx.pop()
    ctx.push(ctx.game.pipeline.resolve_skill_target(card))


def handle_for_each_target(ctx):
    block, targets = ctx.pop(), ctx.pop()
    primary = ctx.event.get("primary_target", ctx.event.get("target"))
    source, die = ctx.event.get("source"), ctx.event.get("die")
    for target in tuple(targets):
        if (source is not None and not source.is_alive
                or die is not None and not _usable_component(die)
                or ctx.executions and ctx.executions[-1].cancelled):
            break
        live = _usable_component(target) if kind_of(target) in ("card", "die") else target.is_alive
        if live:
            with ctx.binding(target=target, primary_target=primary):
                ctx.eval_block(block)


def _damage_amount(ctx, value):
    return max(0, value if ctx.event.get("keep_fraction") else int(value))


def handle_attempt_hit(ctx):
    target, die = ctx.pop(), ctx.pop()
    return target.is_alive and _usable_component(die)


def handle_resolve_damage(ctx):
    amount = _damage_amount(ctx, ctx.pop())
    target = ctx.pop()
    ctx.stack.extend((target, amount))
    amount = ctx.execute_op(OpCode.FINALIZE_DAMAGE, base_amount=ctx.event["base_amount"])
    if amount is None:
        ctx.current_op = None
        return
    ctx.event.update(amount=amount, damage_amount=amount)
    return amount


def handle_finalize_damage(ctx):
    amount = ctx.pop()
    ctx.pop()  # target
    final = _damage_amount(ctx, ctx.event["value_ref"].apply(amount))
    final = _damage_amount(ctx, adjusted_value(ctx, "final_damage", final))
    if ctx.executions and ctx.executions[-1].cancelled:
        ctx.current_op = None
        return
    ctx.event.update(amount=final, damage_amount=final)
    return final


def handle_mark_damage_dealt(ctx):
    die = ctx.pop()
    die.did_deal_damage = True


def handle_check_death(ctx):
    target = ctx.pop()
    if target.is_alive and (target.hp == 0 or ctx.event.get("lethal")):
        target.hp = 0
        target._die()
        return True
    return False


def handle_instant_death(ctx):
    target = ctx.pop()
    if target is None or not target.is_alive:
        return False
    ctx.push(target)
    return bool(ctx.execute_op(OpCode.CHECK_DEATH, lethal=True))


def handle_change_lightcore_max(ctx):
    delta, target = ctx.pop(), ctx.pop()
    if target is not None and target.is_alive:
        previous = target.max_lightcore_hp
        target.max_lightcore_hp = max(0, target.max_lightcore_hp + delta)
        target.lightcore_hp = min(target.lightcore_hp, target.max_lightcore_hp)
        if target.max_lightcore_hp != previous:
            target.record("lightcore_max_changed", hp=target.lightcore_hp, maximum=target.max_lightcore_hp)
        return target.max_lightcore_hp


def handle_set_hp(ctx):
    amount, target = ctx.pop(), ctx.pop()
    if target is not None and target.is_alive:
        target.hp = min(target.max_hp, max(0, amount))
        target.check_death()
        return target.hp


def handle_set_max_hp(ctx):
    amount, target = ctx.pop(), ctx.pop()
    if target is not None and target.is_alive:
        target.max_hp = max(0, amount)
        target.hp = min(target.exact_hp, target.max_hp)
        target.check_death()
        return target.max_hp


def handle_restore_status_stacks(ctx):
    amount, name, holder = ctx.pop(), ctx.pop(), ctx.pop()
    if holder is not None and holder.is_alive:
        return holder.restore_personal_stacks(name, amount)


def handle_end_duel(ctx):
    duel = ctx.pop()
    if duel is not None and duel is ctx.game.resolving_duel:
        duel.end_requested = True
        return True
    return False


def handle_select_enemy_character(ctx):
    player = ctx.pop()
    ctx.push(player.choose_one_sided_target(ctx.game.pre_reveal.opponent(player)))


def handle_random_int(ctx):
    high, low = ctx.pop(), ctx.pop()
    roll = ctx.game.rng.randint(low, high)
    if ctx.current_op == OpCode.RANDOM_INT:
        source = ctx.event.get("source")
        ctx.record("random_check", source=getattr(source, "combat_name", None), low=low, high=high, roll=roll)
    ctx.push(roll)


def damage_adjustments(modifiers, grade, multiplier, protections=()):
    fixed = 0
    for modifier in modifiers:
        kind, value, defense_grade = modifier
        if is_damage_reduction(kind, value) and (GRADE_RANK[defense_grade] < GRADE_RANK[grade]
                or protections and reduction_blocked(protections, getattr(modifier, "action", action_by(None)))):
            continue
        if kind == "damage_multiply":
            multiplier *= value
        else:
            fixed += -value if kind == "armor" else value
    return multiplier, fixed


def handle_damage_base(ctx):
    percentage, grade, amount = ctx.pop(), ctx.pop(), ctx.pop()
    if grade not in GRADE_RANK or type(percentage) is not bool:
        raise ValueError("伤害段须指定有效的穿甲等级与百分比伤害标记")
    return amount, grade, percentage


def handle_damage_status(ctx):
    factor, grade = ctx.pop(), ctx.pop()
    ctx.pop()
    ctx.pop()
    if grade not in GRADE_RANK or not isinstance(factor, (int, float)) or factor < 0:
        raise ValueError("状态伤害修正需要有效的伤害等级与非负倍率")
    ctx.event["penetration"] = grade
    return factor


def handle_damage(ctx):
    _attack_type, grade, amount, target = ctx.pop(), ctx.pop(), ctx.pop(), ctx.pop()
    if target == "target":
        target = ctx.event.get("target")
    if target is None or not target.is_alive:
        ctx.current_op = None
        return None
    source = ctx.event.get("source")
    ctx.event["base_amount"] = amount
    precomputed = ctx.event["damage_precomputed"]
    source_modifiers = () if precomputed else ctx.event["modifiers"]
    outgoing = (item for item in source_modifiers if item[0] != "armor")
    protections = ctx.event["reduction_protections"]
    mult, add = damage_adjustments(outgoing, grade, 1, protections)
    if not precomputed:
        mult = adjusted_value(ctx, "damage_multiplier", mult)
    ctx.event["outgoing_amount"] = _damage_amount(ctx, amount * mult + add)
    modifiers = () if precomputed else [*source_modifiers, *ctx.event["incoming_modifiers"]]
    status_factor = 1
    suppressed = []
    for name in tuple(target.statuses):
        factor = target.status_rules.get(name, {}).get("incoming_damage_multiplier")
        if factor is None or precomputed:
            continue
        multiplier, fixed = damage_adjustments(modifiers, grade, status_factor, protections)
        preview = _damage_amount(ctx, amount * adjusted_value(ctx, "damage_multiplier", multiplier) + fixed)
        ctx.stack.extend((target, name, grade, factor))
        receipt = ctx.execute_op(OpCode.RESOLVE_DAMAGE_STATUS, result_field=None, incoming=preview)
        if receipt is None or receipt["result"] is None:
            suppressed.append(name)
        else:
            grade = receipt["penetration"]
            factor = receipt["result"]
            if factor >= 1 or not reduction_blocked(protections, action_by(target)):
                status_factor *= factor
    ctx.event.update(suppressed_damage_statuses=suppressed, penetration=grade)
    multiplier, fixed = damage_adjustments(modifiers, grade, status_factor, protections)
    if not precomputed:
        multiplier = adjusted_value(ctx, "damage_multiplier", multiplier)
        if ctx.executions and ctx.executions[-1].cancelled:
            ctx.current_op = None
            return
    proposed = _damage_amount(ctx, amount * multiplier + fixed)
    ctx.stack.extend((target, proposed))
    damage = ctx.execute_op(OpCode.RESOLVE_DAMAGE, base_amount=amount)
    if damage is None or not target.is_alive or (ctx.executions and ctx.executions[-1].cancelled):
        ctx.current_op = None
        return None
    ctx.event["damage_multiplier"] = multiplier
    ctx.stack.extend((target, damage, grade))
    receipt = ctx.execute_op(OpCode.APPLY_DAMAGE, result_field=None)
    if receipt is None or receipt.get("result") is None:
        ctx.current_op = None
        return
    hp_lost, damage, grade = receipt["result"], receipt["amount"], receipt["penetration"]
    ctx.event.update(amount=damage, damage_amount=damage, penetration=grade, hp_lost=hp_lost,
                     damage_dealt=True, damage_received=damage > 0)
    damage_die = ctx.event["damage_die"]
    if damage_die is not None:
        damage_die.did_deal_damage = True
    ctx.record(
        "direct_damage",
        source=ctx.event.get("damage_cause") or getattr(source, "combat_name", None),
        source_id=getattr(source, "id", None),
        source_side=getattr(getattr(source, "player", None), "side", None),
        target=target.combat_name,
        target_id=target.id,
        target_side=target.player.side,
        base_amount=amount,
        outgoing_amount=ctx.event["outgoing_amount"],
        multiplier=multiplier,
        amount=damage,
        grade=grade,
        lost=hp_lost,
        hp=target.hp,
        maximum=target.max_hp,
        alive=target.is_alive,
        card_id=getattr(ctx.event.get("card"), "id", None),
        card_name=getattr(ctx.event.get("card"), "name", None),
    )
    if ctx.event.get("damage_part") and target.is_alive:
        target.after_damage_part()
    return damage


def handle_heal(ctx):
    amount, target = ctx.pop(), ctx.pop()
    actual = target.heal(amount)
    if actual:
        ctx.record("healed", target=target.combat_name, amount=actual, hp=target.hp,
                   maximum=target.max_hp, alive=target.is_alive)
    return actual


def handle_heal_lightcore(ctx):
    amount, target = ctx.pop(), ctx.pop()
    if target is None or not target.is_alive:
        return 0
    recovered = min(max(0, amount), target.max_lightcore_hp - target.lightcore_hp)
    if recovered:
        target.lightcore_hp += recovered
        target.record("lightcore_healed", amount=recovered, hp=target.lightcore_hp, maximum=target.max_lightcore_hp)
    return recovered


def handle_lightcore_damage(ctx):
    amount, target = max(0, int(ctx.pop())), ctx.pop()
    if target == "target":
        target = ctx.event.get("target")
    if target is None or not target.is_alive:
        ctx.current_op = None
        return
    source, die = ctx.event.get("source"), ctx.event.get("damage_die")
    remaining = amount
    fact = "lightcore_damage"
    ctx.event.update(amount=amount, lightcore_lost=0, lightcore_collapsed=False)
    while True:
        lost = min(target.lightcore_hp, remaining)
        target.lightcore_hp -= lost
        ctx.event["lightcore_lost"] += lost
        kind = ctx.event.get("lightcore_type")
        subtype = {"lightcore_type": kind, "attribute": ctx.event.get("attribute")} if kind else {}
        target.record(fact, source=getattr(source, "combat_name", None), target=target.combat_name,
                      amount=remaining, lost=lost, hp=target.lightcore_hp, maximum=target.max_lightcore_hp, **subtype)
        if lost:
            ctx.dispatch_pipeline(timings.ON_LIGHTCORE_LOST, source=source, target=target, die=die,
                                  card=getattr(die, "card", None), lost=lost, maximum=target.max_lightcore_hp)
        if not lost or target.lightcore_hp > 0:
            break

        ctx.event["lightcore_collapsed"] = True
        hp_before, max_hp_before = target.exact_hp, target.max_hp
        excess = remaining - lost
        target.record("lightcore_collapse", target=target.combat_name)
        with ctx.binding(source=target, damage_cause="光点形态群崩塌"):
            ctx.eval_block([target, (target.original_max_hp + 1) // 2, OpCode.REAL_DAMAGE])
        target.max_lightcore_hp = max(0, target.max_lightcore_hp - 4)
        target.lightcore_hp = target.max_lightcore_hp
        target.record("lightcore_restored", target=target.combat_name, hp=target.lightcore_hp,
                      maximum=target.max_lightcore_hp)

        # Only a collapse entry can carry part of this segment into the restored bar.
        carry = ValueBounds()
        carry.set_ceiling(excess)
        ctx.dispatch_pipeline(timings.AFTER_LIGHTCORE_COLLAPSE, source=source, target=target, die=die,
                              card=getattr(die, "card", None), hp_before_collapse=hp_before,
                              max_hp_before_collapse=max_hp_before, overflow=excess, carry=carry)
        remaining = int(carry.apply(0))
        if remaining <= 0 or not target.is_alive or not target.lightcore_hp:
            break
        fact = "lightcore_overflow"
    return amount


def handle_real_damage(ctx):
    amount, target = max(0, int(ctx.pop())), ctx.pop()
    if target == "target":
        target = ctx.event.get("target")
    if target is None or not target.is_alive:
        ctx.current_op = None
        return
    lost = target.lose_hp(amount)
    if not target.is_alive and ctx.game.is_over:
        ctx.close_combat_effects()
    ctx.event.update(amount=amount, hp_lost=lost)
    source = ctx.event.get("source")
    ctx.record("real_damage", source=ctx.event.get("damage_cause") or getattr(source, "combat_name", None),
               source_id=getattr(source, "id", None), source_side=getattr(getattr(source, "player", None), "side", None),
               target=target.combat_name, target_id=target.id, target_side=target.player.side,
               amount=amount, lost=lost, hp=target.hp, maximum=target.max_hp, alive=target.is_alive)
    return amount


def handle_lose_hp(ctx):
    amount, target = ctx.pop(), ctx.pop()
    lost = target.lose_hp(amount)
    ctx.event["hp_lost"] = lost
    if lost:
        ctx.record("hp_lost", target=target.combat_name, lost=lost, hp=target.hp,
                   maximum=target.max_hp, alive=target.is_alive)
    return lost


def handle_hit(ctx):
    target, die = ctx.pop(), ctx.pop()
    return ctx.execute_hit_parts(die, target)


def handle_shield(ctx):
    amount, kind, target = ctx.pop(), ctx.pop(), ctx.pop()
    total = target.add_shield(kind, amount)
    ctx.record("shield_changed", target=target.combat_name, shield=kind, total=total)
    return total


def handle_activate_status(ctx):
    name, target = ctx.pop(), ctx.pop()
    spec = target.status_rules.get(name, {}).get("activation") if target is not None else None
    if not (spec and target.is_alive and target.statuses.get(name) and name not in target.activating_statuses):
        ctx.current_op = None
        return
    owner = ctx.event.get("activation_owner") or target
    origin = ctx.event["activation_origin"]
    status_name = None
    if origin == "status":
        status_name = ctx.executions[-1].entry.status_name if ctx.event.get("activation_owner") else name
    entry = Entry(owner, TriggerType.PIPELINE, "activate_status", spec["operation"],
                  origin=origin, damage_cause=spec.get("label", name), status_name=status_name,
                  adjustments=spec.get("adjustments"), call_adjustments=ctx.event["adjustments"])
    target.activating_statuses.add(name)
    try:
        source = character_of(owner)
        if ctx.event.get("activation_kind"):
            ctx.record("status_activated", source=source.combat_name, origin=origin, status=status_name,
                       card=owner.card.name if origin == "die" else getattr(owner, "name", None),
                       position=getattr(owner, "position", None), target=target.combat_name,
                       effect=entry.damage_cause, count=target.statuses[name])
        with ctx.binding(source=source, target=target, side=source.player.side, damage_part=False,
                         hit_modifiers=(), activation_entry=entry):
            if not ctx._invoke(entry):
                ctx.current_op = None
                return
            if spec.get("remove_after"):
                if target.is_alive:
                    ctx.eval_block([target, name, "all", OpCode.SPEND_STATUS])
                else:
                    target.clear_status(name)
        return True
    finally:
        target.activating_statuses.remove(name)


def handle_ability_effect(ctx):
    amount, name, target = ctx.pop(), ctx.pop(), ctx.pop()
    if not target.is_alive:
        ctx.current_op = None
        return None
    old = target.ability_effects.get(name, 0)
    ctx.event["amount"] = amount
    if ctx.current_op == OpCode.SPEND_ABILITY_EFFECT:
        paid = amount if amount > 0 and old >= amount else 0
        if not paid and ctx.event["require_full"]:
            ctx.current_op = None
            return 0
        total = target.apply_ability_delta(name, -paid)
        ctx.event.update(previous_stacks=old, current_stacks=total, actual_delta=-paid, paid_in_full=paid > 0)
        if paid:
            ctx.record("ability_spent", target=target.combat_name, name=name, amount=paid, total=total)
        return paid
    opposite = target.ability_rules[name].get("opposes")
    offset = min(max(0, amount), target.ability_effects.get(opposite, 0))
    if offset:
        remaining = target.apply_ability_delta(opposite, -offset)
        ctx.record("ability_changed", target=target.combat_name, name=opposite, total=remaining)
    total = target.apply_ability_delta(name, amount - offset)
    ctx.event["offset_amount"] = offset
    ctx.event.update(previous_stacks=old, current_stacks=total, actual_delta=total - old)
    ctx.record("ability_changed", target=target.combat_name, name=name, total=total)
    return total


def handle_resolve_status_amount(ctx):
    amount = ctx.pop()
    ctx.pop()
    ctx.pop()
    return ctx.event["value_ref"].apply(amount)


def handle_status(ctx):
    amount, name, target = ctx.pop(), ctx.pop(), ctx.pop()
    if target is None or not target.is_alive:
        ctx.current_op = None
        return
    proposed = ctx.event["amount"]
    if amount > 0 and any(e.trigger is OpCode.RESOLVE_STATUS_AMOUNT for e in ctx.entries):
        ctx.stack.extend((target, name, amount))
        amount = ctx.execute_op(OpCode.RESOLVE_STATUS_AMOUNT)
        if amount is None:
            ctx.current_op = None
            return
    ctx.event["amount"] = amount
    old = target.statuses.get(name, 0)
    total = target.apply_status_delta(name, amount, notify=False)
    cap = target.status_cap(name)
    overflow = max(0, old + amount - cap) if cap is not None and target.is_alive else 0
    ctx.event.update(previous_stacks=old, current_stacks=total, actual_delta=total-old,
                     status_overflow=overflow)
    if amount == 0 and isinstance(proposed, (int, float)) and proposed > 0:
        ctx.record("status_blocked", target=target.status_holder_name(name), name=name)
    else:
        ctx.record("status_changed", target=target.status_holder_name(name), name=name, previous=old, total=total)
    target.notify_status_change(name, old, total)
    return total


def handle_spend_status(ctx):
    """Apply a spend after price modifiers, preserving the balance on a failed conditional payment."""
    requested, name, target = ctx.pop(), ctx.pop(), ctx.pop()
    balance = target.spendable_status(name)
    ctx.event.update(status=name, amount=requested, paid_in_full=False, available_before=balance)
    require_full = ctx.event["require_full"]
    if requested == "all" and balance and not target.is_alive and not require_full:
        target.clear_status(name)
        ctx.event["paid_in_full"] = True
        ctx.record("status_cleared", target=target.status_holder_name(name), name=name, amount=balance)
        return balance
    cost = balance if requested == "all" else requested
    if (not target.is_alive or not balance or not isinstance(cost, int) or cost <= 0
            or (require_full and balance < cost)):
        if require_full:
            ctx.current_op = None
        return 0
    paid = min(cost, balance)
    previous = target.statuses.get(name, 0)
    deferred = ctx.event["defer_spend_effects"]
    remaining = target.apply_status_delta(name, -paid, notify=False, defer_effects=deferred)
    ctx.event.update(paid_in_full=paid == cost, previous_stacks=previous, current_stacks=remaining)
    ctx.record("status_spent", target=target.status_holder_name(name), name=name, amount=paid, cost=cost, total=remaining)
    if not deferred:
        target.notify_status_change(name, previous, remaining)
    return paid


def handle_stagger(ctx):
    return ctx.pop().trigger_stagger()


def handle_destroy(ctx):
    target = ctx.pop()
    if target is None:
        return False
    if isinstance(target, EntryExecution):
        # A contradictory protection can intercept DESTROY before it executes.
        target.cancelled = True
    elif isinstance(target, Card):
        if target.destroyed:
            return False
        ctx.record(
            "card_destroyed",
            card=target.name,
            card_id=target.id,
            instance_id=target.instance_id,
            side=target.player.side if target.player else None,
            character_id=target.character.id if target.character else None,
            character_name=target.character.name if target.character else None,
        )
        target.destroyed = True
        target.state = CardState.NEGATED
        publish_disabled_skill(ctx, target, "destroy")
        if target.player is not None and hasattr(ctx.game, "board_slots"):
            for slot in ctx.game.board_slots():
                if target in slot.get_content(target.player.side):
                    slot.sync_rear_validity(target.player.side, ctx)
    elif hasattr(target, "card") and hasattr(target, "roll"):
        if not target.destroyed:
            owning_card = getattr(target, "card", None)
            owner = getattr(owning_card, "character", None)
            player = getattr(owning_card, "player", None)
            ctx.record(
                "die_destroyed",
                position=getattr(target, "position", None),
                die_type=getattr(target, "type", None),
                card=owning_card.name if owning_card else None,
                card_id=owning_card.id if owning_card else None,
                side=player.side if player else None,
                character_id=owner.id if owner else None,
                character_name=owner.name if owner else None,
            )
            target.keep_position = ctx.event.get("keep_position", False)
        target.destroyed = True
    else:
        raise ValueError("摧毁只能作用于技能、骰子或一次词条执行")
    return True


def publish_disabled_skill(ctx, card, reason):
    opponent = card.range_opponent
    if opponent is None and ctx.event.get("card") is card:
        opponent = ctx.event.get("opponent_card")
    issuer = ctx.event.get("issuer")
    causing_card = issuer.owning_card if issuer is not None else None
    if opponent is None and causing_card is not None and causing_card.player is not card.player:
        opponent = causing_card
    enemy = opponent.character if opponent else None
    die = ctx.event.get("die")
    if enemy is None and getattr(die, "card", None) is card:
        enemy = die.hit_target
    ctx.dispatch_pipeline(timings.ON_SKILL_DISABLED, source=card.character, card=card,
                          opponent_card=opponent, target=enemy, reason=reason)


def handle_negate_skill(ctx):
    card = ctx.pop()
    if not isinstance(card, Card) or card.destroyed or card.state == CardState.NEGATED:
        return False
    mode = ctx.event["invalidation"]
    if mode == "range":
        card.range_deficit = 3
        return True
    if not card.apply_blank(ctx.action_authority(), seal=mode == "blank"):
        return False
    if mode == "blank":
        return True
    if not card.has_surviving_effect():
        card.state = CardState.NEGATED
    publish_disabled_skill(ctx, card, "negate")
    if card.player is not None and hasattr(ctx.game, "board_slots"):
        for slot in ctx.game.board_slots():
            if card in slot.get_content(card.player.side):
                slot.sync_rear_validity(card.player.side, ctx)
    return True


def handle_discard(ctx):
    card, player = ctx.pop(), ctx.pop()
    hand = player.cardspace.hand
    if card is not None and not isinstance(card, Card):
        raise ValueError("弃置对象必须是实体手牌")
    if card is not None and card in hand.content:
        hand.move_card_to(card, player.cardspace.delayed_discard)
        return card


def handle_place_empty_regular(ctx):
    card = ctx.pop()
    if card is None or card not in card.home_deck.content:
        return False
    side = card.player.side
    index = ctx.game.special.first_open_slot(side)
    return ctx.game.place_in_duel(side, card, index, regular=True)


def handle_stage_pre_attack(ctx):
    target, card = ctx.pop(), ctx.pop()
    from models.special_actions import SkillCopy, SkillUse
    if isinstance(card, SkillUse) and isinstance(card.card, SkillCopy):
        spec = card.card
        if (not spec.owner.is_alive or target is None or not target.is_alive or ctx.game.is_over
                or target not in ctx.game.pre_reveal.opponent(spec.owner.player).characters
                or ctx.game.pre_reveal.phase != "idle"):
            return False
        copy = spec.instantiate()
        SkillUse(copy, card.discount, card.prepaid).set_price()
        ctx.game.pre_reveal.stage_attack(copy, target, None, None)
        return True
    if (card is None or card.destroyed or card not in card.home_deck.content or target is None
            or not target.is_alive or target.player is card.player or ctx.game.pre_reveal.phase != "idle"):
        return False
    ctx.game.pre_reveal.stage_attack(card, target, None, card.home_deck)
    return True


def handle_join_duel(ctx):
    slot, card = ctx.pop(), ctx.pop()
    if (card is None or card.destroyed or card not in card.home_deck.content
            or slot is None or slot is not ctx.game.resolving_duel or slot.next_combat_card(card.player.side, advance=False)):
        return False
    record_card_play(card, from_hand=False)
    card.home_deck.remove_card(card.home_deck.content.index(card))
    slot.add_content(card.player.side, card)
    card.state = CardState.PLACED_FACE_UP
    return True


def handle_apply_damage(ctx):
    grade, amount, target = ctx.pop(), ctx.pop(), ctx.pop()
    ctx.event.update(amount=amount, penetration=grade)
    duel = getattr(ctx.game, "resolving_duel", None)
    if duel is not None:
        duel.damage_taken[target] = duel.damage_taken.get(target, 0) + amount
    return target.apply_resolved_damage(amount, grade)


def handle_take_board_card(ctx):
    ignore_conditions, deck, card, actor = ctx.pop(), ctx.pop(), ctx.pop(), ctx.pop()
    if deck not in ("draw", "decisive") or type(ignore_conditions) is not bool:
        raise ValueError("收牌需要普通或决战牌堆及是否忽略使用条件。")
    if card is None or card.temporary or actor is None or not actor.is_alive or card.destroyed:
        return False
    slot = next((s for s in ctx.game.board_slots() if card in s.all_side_cards(card.player.side)), None)
    if slot is None or actor.player is card.player or ctx.game.special.is_locked(card):
        return False
    slot.remove_card(card)
    ctx.game.pipeline.retire_moved_skill(slot, card)
    card.reset_for_draw()
    card.set_controller(actor)
    card.deck_owner, card.deck_name = actor, deck
    card.ignore_conditions = ignore_conditions
    card.home_deck.add_card(card)
    return True


DISPATCH_TABLE = {
    OpCode.PLACE_EMPTY_REGULAR: handle_place_empty_regular, OpCode.STAGE_PRE_ATTACK: handle_stage_pre_attack,
    OpCode.JOIN_DUEL: handle_join_duel, OpCode.TAKE_BOARD_CARD: handle_take_board_card,
    OpCode.APPLY_DAMAGE: handle_apply_damage,
    OpCode.PUBLISH: handle_publish,
    OpCode.SAMPLE_INT: handle_random_int,
    OpCode.TRANSFER_HAND_CARD: handle_transfer_hand_card,
    OpCode.SET_STATUS_OVERFLOW: handle_set_status_overflow,
    OpCode.UPDATE_ROLL: handle_roll_update, OpCode.QUEUE_ROLL_UPDATE: handle_roll_update,
    OpCode.ADD_DAMAGE_MODIFIER: handle_damage_modifier,
    OpCode.ADD_SHIELD_DEFENSE: handle_shield_defense,
    OpCode.SHIELD_ABSORB: handle_shield_absorb, OpCode.SHIELD_ERODE: handle_shield_erode,
    OpCode.SKIP_SHIELD_EROSION: handle_skip_shield_erosion,
    OpCode.WINDOW_OPEN: lambda ctx: ctx.push(ctx.game.special.window_open(ctx.pop())),
    OpCode.SET_CARD_FACE: handle_set_card_face, OpCode.SET_PLACEMENT_LOCK: handle_placement_lock,
    OpCode.WITH_BINDINGS: handle_with_bindings,
    OpCode.FILTER: handle_map_or_filter, OpCode.MAP: handle_map_or_filter,
    OpCode.FLATTEN: lambda ctx: ctx.push([item for group in ctx.pop() for item in group]),
    OpCode.FIRST: lambda ctx: ctx.push(next(iter(ctx.pop()), None)), OpCode.LOOKUP: handle_lookup,
    OpCode.OPPONENT: handle_opponent,
    OpCode.BOARD_SLOTS: lambda ctx: ctx.push(tuple(ctx.game.board_slots())),
    OpCode.ZONE_CARDS: handle_zone_cards, OpCode.PLACE_IN_DUEL: handle_place_in_duel,
    OpCode.SLOT_CARDS: handle_slot_cards, OpCode.REMAINING_CARDS: handle_slot_cards,
    OpCode.REAR_SLOT_CARDS: handle_slot_cards,
    OpCode.REAR_CAPACITY: handle_rear_capacity, OpCode.SET_REAR_CAPACITY: handle_rear_capacity,
    OpCode.SLOT_AT_OFFSET: handle_slot_offset, OpCode.SKILL_RESTRICTED: handle_skill_restricted,
    OpCode.CAN_JOIN_DUEL: lambda ctx: ctx.push(ctx.game.pipeline.can_join(ctx.pop())),
    OpCode.NEXT_PLANNED_DIE: lambda ctx: ctx.push(ctx.game.pipeline.next_planned_die(ctx.pop())),
    OpCode.DIE_VALUE: lambda ctx: ctx.push(ctx.pop().get_value()),
    OpCode.SIZE: lambda ctx: ctx.push(len(ctx.pop())),
    OpCode.EACH: handle_each, OpCode.FIRST_IN_ORDER: handle_first_in_order,
    OpCode.SKILL_USE_COUNT: handle_skill_use_count, OpCode.CLASH_COUNT: handle_clash_count,
    OpCode.DUEL_OFFSET: handle_duel_offset,
    OpCode.ROUND_TRIGGER_COUNT: handle_round_trigger_count,
    OpCode.RECORD_ROUND_TRIGGER: handle_record_round_trigger,
    OpCode.CAPTURE_SKILL_DIE: handle_capture_skill_die, OpCode.GRANT_DIE_RESPONSE: handle_grant_die_response,
    OpCode.PREPEND_PRINTED_DIE: handle_prepend_printed_die, OpCode.NEXT_DIE_ON_CARD: handle_next_die_on_card,
    OpCode.HEAL_LIGHTCORE: handle_heal_lightcore,
    OpCode.ACTIVATE_STATUS: handle_activate_status, OpCode.SET_DIE_STATE: handle_set_component_state,
    OpCode.SET_CHARACTER_STATE: handle_set_character_state,
    OpCode.SET_TURN_STATE: handle_set_character_state,
    OpCode.PROTECT_DAMAGE_AMOUNT: lambda ctx: ctx.pop().append(ctx.action_authority()),
    OpCode.REROLL_DIE: handle_reroll_die, OpCode.SET_MAX_HP: handle_set_max_hp,
    OpCode.SET_SUSTAINED_STACKS: handle_set_sustained_stacks,
    OpCode.CHOOSE_CARD: handle_choose_card, OpCode.CHOOSE_OPTION: handle_choose_option,
    OpCode.CHOOSE_CHARACTER: handle_choose_character,
    OpCode.INSERT_SKILL: handle_insert_skill,
    OpCode.QUEUE_HIT: handle_queue_hit, OpCode.SKIP_ROUND: handle_skip_round,
    OpCode.QUEUE_TARGET_HIT: handle_queue_hit, OpCode.DRAW_CLASH: handle_draw_clash, OpCode.SET_UNOPPOSED_RESULT: handle_unopposed_result,
    OpCode.SCHEDULE_EFFECT: schedule_effect,
    OpCode.SET_SKILL_FORM: handle_set_skill_form, OpCode.SPLIT_CLASH: handle_split_clash,
    OpCode.TRANSFER_REMAINING_DICE: handle_transfer_remaining_dice,
    OpCode.DEFER_REMAINING_DICE: handle_defer_remaining_dice, OpCode.RESOLVE_ROLL_VALUE: handle_roll_value,
    OpCode.SAMPLE_ROLL_VALUE: handle_sample_roll_value, OpCode.SELECT_ROLL_VALUE: handle_roll_value,
    OpCode.RESOLVE_RAW_ROLL: handle_roll_value,
    OpCode.PAIR_SKILL_COPY: handle_pair_skill_copy, OpCode.RESOLVE_DAMAGE_STATUS: handle_damage_status,
    OpCode.TAKE_HAND_CARD: handle_take_hand_card, OpCode.CHOOSE_SLOT: handle_choose_slot,
    OpCode.CHECK_DEATH: handle_check_death, OpCode.RANDOM_INT: handle_random_int,
    OpCode.RESOLVE_DAMAGE: handle_resolve_damage, OpCode.FINALIZE_DAMAGE: handle_finalize_damage,
    OpCode.MARK_DAMAGE_DEALT: handle_mark_damage_dealt,
    OpCode.RESOLVE_RANGE_DEFICIT: handle_range_deficit,
    OpCode.LOSE_HP: handle_lose_hp, OpCode.TURN_COST_ADD: handle_turn_cost_add,
    OpCode.TURN_DUELS_ADD: handle_turn_duels_add,
    **dict.fromkeys(VALUE_RESOLVERS, handle_resolve_value),
    OpCode.VALUE_FLOOR: handle_value_bound, OpCode.VALUE_CEILING: handle_value_bound,
    **dict.fromkeys(_BINARY_OPERATIONS, handle_binary),
    OpCode.ADD: handle_add, OpCode.SUB: handle_sub, OpCode.MUL: handle_mul,
    OpCode.NOT: lambda ctx: ctx.push(not ctx.pop()), OpCode.WHEN: handle_when, OpCode.IF_ELSE: handle_if_else,
    OpCode.CLAMP: handle_clamp, OpCode.DUP: lambda ctx: ctx.dup(),
    OpCode.POP: lambda ctx: ctx.pop(), OpCode.SWAP: lambda ctx: ctx.swap(),
    OpCode.EVAL: lambda ctx: ctx.eval_block(ctx.pop()),
    OpCode.RESOLVE_TURN_DRAW_COUNT: handle_turn_draw_count,
    OpCode.DRAW: handle_draw, OpCode.PLACE: handle_place, OpCode.ROLL: handle_roll,
    OpCode.REPLACE_SKILL: handle_replace_skill,
    OpCode.MOVE_CARD: handle_move_card, OpCode.ROUTE_DIE_ATTACK: handle_route_die_attack,
    OpCode.REDIRECT_ATTACK: handle_redirect_attack,
    OpCode.SELECT_SKILL_TARGET: handle_select_skill_target,
    OpCode.FOR_EACH_TARGET: handle_for_each_target,
    OpCode.RESET_COST: handle_reset_cost, OpCode.PAY_COST: handle_pay_cost,
    OpCode.NEXT_TURN_COST: handle_next_turn_cost,
    OpCode.SKILL_FINAL_ADD: handle_final_add, OpCode.SKILL_LEVEL_ADD: handle_skill_level_add,
    OpCode.DIE_FINAL_ADD: handle_final_add, OpCode.DIE_LEVEL_ADD: handle_die_level_add,
    OpCode.DIE_BASE_ADD: handle_die_base_add,
    OpCode.REPEAT_DIE: handle_repeat_die, OpCode.NEXT_TURN_DUELS: handle_next_turn_duels,
    OpCode.SET_SKILL_STATE: handle_set_component_state,
    OpCode.DAMAGE: handle_damage, OpCode.RESOLVE_DAMAGE_BASE: handle_damage_base,
    OpCode.LIGHTCORE_DAMAGE: handle_lightcore_damage,
    OpCode.CHANGE_LIGHTCORE_MAX: handle_change_lightcore_max, OpCode.INSTANT_DEATH: handle_instant_death,
    OpCode.SET_HP: handle_set_hp, OpCode.END_DUEL: handle_end_duel,
    OpCode.RESTORE_STATUS_STACKS: handle_restore_status_stacks,
    OpCode.BLANK_DIE: lambda ctx: ctx.pop().make_blank(ctx.action_authority()), OpCode.SELECT_ENEMY_CHARACTER: handle_select_enemy_character,
    OpCode.REAL_DAMAGE: handle_real_damage, OpCode.HEAL: handle_heal, OpCode.SHIELD: handle_shield,
    OpCode.ATTEMPT_HIT: handle_attempt_hit, OpCode.RESOLVE_HIT: handle_hit, OpCode.CLASH: lambda ctx: ctx.pop().clash_check(),
    OpCode.RESOLVE_STATUS_AMOUNT: handle_resolve_status_amount, OpCode.STATUS: handle_status, OpCode.STAGGER: handle_stagger,
    OpCode.SPEND_STATUS: handle_spend_status,
    OpCode.ABILITY_EFFECT: handle_ability_effect, OpCode.SPEND_ABILITY_EFFECT: handle_ability_effect,
    OpCode.DESTROY: handle_destroy, OpCode.DISCARD: handle_discard,
    OpCode.NEGATE_SKILL: handle_negate_skill,
}


def _nonzero(vm, fields):
    """除数不能为零。"""
    if fields["b"] == 0:
        raise ValueError("除数不能为零")


def _compare(vm, fields):
    from models.observations import compatible, value_type

    a, b = map(value_type, fields.values())
    if a != "None" and not compatible(a, b):
        raise ValueError(f"不能混用 {a} 和 {b}")


def _range(vm, fields):
    """下限不能超过上限。"""
    if fields["low"] > fields["high"]:
        raise ValueError("数值下限不能超过上限")


def _payment(vm, fields):
    """只有绑定角色的卡牌可以支付费用。"""
    if fields["card"].character is None:
        raise ValueError("未绑定角色的卡牌不能支付费用")


def _shield_window(vm, fields):
    """需要正在结算的护盾。"""
    if vm.event.get("_shield_settlement") is None:
        raise ValueError("需要正在结算的护盾")


def _bounds(vm, fields):
    """接收对象须为结算前或速度掷骰前正在使用的 ValueRef。"""
    frame = vm.event.get("_value_frame")
    editable = (pending_before(vm) and frame == (len(vm.op_stack) - 1, False)
                or vm.event.get("node_id") == timings.BEFORE_SPEED_ROLL and frame == (len(vm.op_stack), True))
    if fields["value_ref"] is not vm.event.get("value_ref") or not editable:
        raise ValueError("只能在结算前调整当前值的边界")


def _damage(vm, fields):
    """省略攻击类型时沿用当前骰子的类型。当前没有骰子时使用 none。"""
    if fields["attack_type"] is None:
        die = vm.event.get("die")
        fields["attack_type"] = die.type if die is not None else "none"


def _modifier(vm, fields):
    """需要当前命中的修正通道，或 BEFORE DAMAGE 事件的伤害修正通道。"""
    channel = fields["channel"]
    if channel is vm.event.get("hit_modifiers"):
        if not any(channel is current for current in vm.hit_modifiers.values()):
            raise ValueError("需要当前命中的修正通道")
    elif not pending_before(vm, OpCode.DAMAGE):
        raise ValueError("需要伤害结算前的修正通道")


def _event_protection(vm):
    """仅限 BEFORE DAMAGE，自动使用当前事件的保护记录。"""
    if not pending_before(vm, OpCode.DAMAGE):
        raise ValueError("需要伤害结算前的修正通道")
    return vm.event["reduction_protections"]


def _own_zone(vm, fields):
    """只有词条所属玩家可以查看自己的牌区。"""
    from entry.entry import character_of

    owner = character_of(vm.executions[-1].entry.owner) if vm.executions else None
    if owner is None or owner.player is not fields["seat"]:
        raise ValueError("牌区内容仅对所属玩家可见")


def _placement(vm, fields):
    """位置不能超过当前对局的交锋区长度。"""
    if fields["duel_index"] > len(vm.game.active_duelspace.space):
        raise ValueError("交锋位置不在当前对局中")


def _current_die(vm, fields):
    """仅限当前事件中正在使用的骰子。"""
    die = fields["die"]
    if die.card is None or die is not vm.event.get("die"):
        raise ValueError("此时没有正在使用的骰子")


def _named_event(vm, fields):
    """事件名使用英文字母、数字和下划线，以字母开头。发布时不附加自定义字段。"""
    if not fields["name"].isascii() or not fields["name"].isidentifier() or fields["name"].startswith("_"):
        raise ValueError("命名事件需要有效的英文标识")


# OPERANDS is the native positional contract. Internal operands stay in their native frame.
# The names, argument order, types and result channel are declared together.
_numeric = Signature(a="number", b="number", out="number", pushed=1)
_comparison = Signature(a="number", b="number", out="bool", pushed=1)
_logical = Signature(a="bool", b="bool", out="bool", pushed=1)
_value = Parameter("dynamic", nullable=True)
_count = Parameter("int", minimum=0)
_positive = Parameter("int", minimum=1)
_side = Parameter("int", domain="side")
_grade = option(*GRADE_RANK, default="normal")
_shield = option("normal", "reinforced", "concept")
_effect = Parameter("str", domain="effect")
_ability = Parameter("str", domain="ability")
_channel = Parameter("str", choices=("hit_modifiers", "modifiers", "incoming_modifiers"), domain="channel")
_zone = Parameter("str", domain="zone")
_mode = option("full", "damage_only", "effects_only")
_roll_mode = option("set", "add")
_outcome = option("win", "lose", "draw")
_optional_tag = Parameter("str", nullable=True, default=None)
_before = ("BEFORE",)
_after = ("AFTER",)
_both = _before + _after


OPERANDS = {
    OpCode.PLACE_EMPTY_REGULAR: Signature(card=on("Card"), out="bool"),
    OpCode.STAGE_PRE_ATTACK: Signature(card=on("Card"), target="Character", out="bool"),
    OpCode.JOIN_DUEL: Signature(card=on("Card"), slot="DuelSlot", out="bool"),
    OpCode.TAKE_BOARD_CARD: Signature(
        receiver=on("Character"),
        card="Card",
        deck=option("draw", "decisive"),
        ignore_conditions="bool",
        out="bool",
    ),
    OpCode.APPLY_DAMAGE: Internal("settlement", "target", "amount", "penetration", listeners=_after),
    OpCode.PUBLISH: Signature(name="str", fields=implicit(lambda vm: {}), validate=_named_event),
    OpCode.SAMPLE_INT: Signature(low="int", high="int", out="int", pushed=1, validate=_range),
    OpCode.TRANSFER_HAND_CARD: Signature(giver="Player", card="Card", receiver=on("Character"), out="Card"),
    OpCode.SET_STATUS_OVERFLOW: Signature(target=on("Character"), status=_effect, amount=_count, out="int"),
    OpCode.UPDATE_ROLL: Signature(die=on("Dice"), mode=_roll_mode, amount="int"),
    OpCode.QUEUE_ROLL_UPDATE: Signature(die=on("Dice"), mode=_roll_mode, amount="int"),
    OpCode.ADD_DAMAGE_MODIFIER: Signature(
        target=on("Character"),
        channel=_channel,
        kind=option("damage_add", "damage_multiply", "armor"),
        amount="number",
        grade=_grade,
        validate=_modifier,
    ),
    OpCode.ADD_SHIELD_DEFENSE: Internal("block", "channel", "holder", "rule"),
    OpCode.SHIELD_ABSORB: Signature(
        holder=on("Character"),
        shield_kind=_shield,
        shield_cost="number",
        blocked_damage="number",
        out="number",
        validate=_shield_window,
    ),
    OpCode.SHIELD_ERODE: Signature(
        holder=on("Character"),
        shield_kind=_shield,
        amount="number",
        out="number",
        validate=_shield_window,
    ),
    OpCode.SKIP_SHIELD_EROSION: Signature(shield_kind=_shield, out="bool", validate=_shield_window),
    OpCode.WINDOW_OPEN: Signature(
        window=option("turn_start", "before_reveal", "placement", "before_duel"), out="bool", pushed=1
    ),
    OpCode.SET_CARD_FACE: Signature(card=on("Card"), face=option("up", "down")),
    OpCode.SET_PLACEMENT_LOCK: Signature(card=on("Card"), locked="bool"),
    OpCode.WITH_BINDINGS: Internal("block", "names", "block"),
    OpCode.MAP: Internal("block", "collection", "expression"),
    OpCode.FLATTEN: Signature(collection="list[list[dynamic]]", out="list[dynamic]", pushed=1),
    OpCode.FIRST: Signature(collection="list[dynamic]", out="dynamic", pushed=1),
    OpCode.LOOKUP: Signature(
        collection="list[dynamic]",
        key="int",
        default=Parameter("dynamic", nullable=True, default=None),
        out="dynamic",
        pushed=1,
    ),
    OpCode.OPPONENT: Signature(seat=on("Player"), out="Player", pushed=1),
    OpCode.BOARD_SLOTS: Signature(out="list[DuelSlot]", pushed=1),
    OpCode.ZONE_CARDS: Signature(
        seat=on("Player"),
        zone=_zone,
        out="list[Card]",
        pushed=1,
        validate=_own_zone,
    ),
    OpCode.PLACE_IN_DUEL: Signature(card=on("Card"), slot="DuelSlot", out="bool"),
    OpCode.SLOT_CARDS: Signature(slot=on("DuelSlot"), side=_side, out="list[Card]", pushed=1),
    OpCode.REMAINING_CARDS: Signature(slot=on("DuelSlot"), side=_side, out="list[Card]", pushed=1),
    OpCode.REAR_SLOT_CARDS: Signature(slot=on("DuelSlot"), side=_side, out="list[Card]", pushed=1),
    OpCode.REAR_CAPACITY: Signature(slot=on("DuelSlot"), side=_side, out="int", pushed=1),
    OpCode.SET_REAR_CAPACITY: Signature(slot=on("DuelSlot"), side=_side, amount=_count, out="int"),
    OpCode.SLOT_AT_OFFSET: Signature(space=on("DuelSpace"), offset="int", out="DuelSlot", pushed=1),
    OpCode.SKILL_RESTRICTED: Signature(holder=on("Character"), skill="Card", out="bool", pushed=1),
    OpCode.CAN_JOIN_DUEL: Signature(slot=on("DuelSlot"), out="bool", pushed=1),
    OpCode.NEXT_PLANNED_DIE: Signature(holder=on("Character"), out="Dice", pushed=1),
    OpCode.DIE_VALUE: Signature(component=on("Dice"), out="number", pushed=1),
    OpCode.SIZE: Signature(collection="list[dynamic]", out="int", pushed=1),
    OpCode.FILTER: Internal("block", "collection", "predicate"),
    OpCode.EACH: Internal("block", "collection", "block"),
    OpCode.FIRST_IN_ORDER: Signature(
        collection="list[dynamic]",
        first="dynamic",
        out="list[dynamic]",
        pushed=1,
    ),
    OpCode.SKILL_USE_COUNT: Signature(actor=on("Character"), skill_id="str", out="int", pushed=1),
    OpCode.CLASH_COUNT: Signature(
        subject=on("Player|Character"),
        outcome=_outcome,
        position=Parameter("list[dynamic]", nullable=True, default=None),
        out="int",
        pushed=1,
    ),
    OpCode.DUEL_OFFSET: Signature(offset="int", out="list[dynamic]", pushed=1),
    OpCode.ROUND_TRIGGER_COUNT: Signature(character=on("Character"), key="str", out="int", pushed=1),
    OpCode.RECORD_ROUND_TRIGGER: Signature(character=on("Character"), key="str"),
    OpCode.CAPTURE_SKILL_DIE: Signature(
        card=on("Card"),
        position=_positive,
        out="SkillDieTemplate",
        pushed=1,
    ),
    OpCode.PREPEND_PRINTED_DIE: Signature(
        card=on("Card"),
        printing=Parameter("PrintedDie|SkillDieTemplate", domain="printing"),
        count=_positive,
    ),
    OpCode.NEXT_DIE_ON_CARD: Signature(holder=on("Card"), out="Dice", pushed=1),
    OpCode.HEAL_LIGHTCORE: Signature(target=on("Character"), amount=_count, out="number"),
    OpCode.GRANT_DIE_RESPONSE: Signature(
        target=on("Character"),
        template="SkillDieTemplate",
        count=_count,
        trigger="str",
        through_turn=Parameter("int", nullable=True),
        spend_on=option("use", "attempt"),
        spend_amount=_count,
        out="bool",
    ),
    OpCode.ACTIVATE_STATUS: Signature(listeners=_both, activation=True, target=on("Character"), status=_effect, out="bool"),
    OpCode.SET_DIE_STATE: Signature(
        memory="Dice", memory_state="use_state",
        die=on("Dice"), key=Parameter("str", domain="memory"), value=_value, out="dynamic"
    ),
    OpCode.SET_CHARACTER_STATE: Signature(
        memory="Character", memory_state="rule_state",
        target=on("Character"),
        key=Parameter("str", domain="memory"),
        value=_value,
        out="dynamic",
    ),
    OpCode.SET_TURN_STATE: Signature(
        memory="TurnMemory", memory_state="turn_state",
        target=on("Character"),
        key=Parameter("str", domain="memory"),
        value=_value,
        out="dynamic",
    ),
    OpCode.PROTECT_DAMAGE_AMOUNT: Signature(protections=implicit(_event_protection)),
    OpCode.REROLL_DIE: Signature(die=on("Dice"), out="bool"),
    OpCode.SET_MAX_HP: Signature(target=on("Character"), amount=_count, out="number"),
    OpCode.SET_SUSTAINED_STACKS: Signature(
        target=on("Character"),
        status=_effect,
        grant_source="str",
        amount=_count,
        out="number",
    ),
    OpCode.CHOOSE_CARD: Internal("continuation", "candidates", "specification"),
    OpCode.CHOOSE_OPTION: Internal("continuation", "specification"),
    OpCode.CHOOSE_CHARACTER: Internal("continuation", "candidates", "specification"),
    OpCode.INSERT_SKILL: Signature(
        use=on("Card|SkillCopy|SkillUse"),
        anchor=option(
            "respond_to_die",
            "slot_tail",
            "rear_duel",
            "before_skill",
            "after_skill",
            "before_die",
            "after_die",
            "replace_position",
        ),
        out="bool",
    ),
    OpCode.QUEUE_HIT: Signature(die=on("Dice"), mode=_mode, origin=_optional_tag, out="bool"),
    OpCode.SKIP_ROUND: Signature(die=on("Dice"), out="bool"),
    OpCode.QUEUE_TARGET_HIT: Signature(
        die=on("Dice"),
        mode=_mode,
        origin=Parameter("str", nullable=True),
        target="Character",
        out="bool",
    ),
    OpCode.DRAW_CLASH: Signature(die=on("Dice"), out="bool"),
    OpCode.SET_UNOPPOSED_RESULT: Signature(die=on("Dice"), result_value=_outcome, out="bool"),
    OpCode.SCHEDULE_EFFECT: Internal("continuation", "source", "target", "capture", "terms", "block"),
    OpCode.SET_SKILL_FORM: Signature(card=on("Card"), form=Parameter("str", nullable=True, domain="form")),
    OpCode.SPLIT_CLASH: Signature(die=on("Dice")),
    OpCode.TRANSFER_REMAINING_DICE: Signature(target="Card", receiving_card=on("Card")),
    OpCode.DEFER_REMAINING_DICE: Signature(card=on("Card"), slot="DuelSlot", out="bool"),
    OpCode.RESOLVE_ROLL_VALUE: Internal("settlement", "die", "value", adjustment="Roll", listeners=_before),
    OpCode.SAMPLE_ROLL_VALUE: Internal("settlement", "die", "low", "high", "bonus"),
    OpCode.SELECT_ROLL_VALUE: Internal("settlement", "die", "value"),
    OpCode.RESOLVE_RAW_ROLL: Internal("settlement", "die", "value", adjustment="Roll", listeners=_before),
    OpCode.PAIR_SKILL_COPY: Signature(
        card=on("Card"), sample=Parameter("Card|SkillCopy", domain="copy"), out="bool"
    ),
    OpCode.RESOLVE_DAMAGE_STATUS: Internal("settlement", "target", "status", "penetration", "factor"),
    OpCode.TAKE_HAND_CARD: Signature(target="Character", receiver=on("Character"), out="Card"),
    OpCode.CHOOSE_SLOT: Internal("continuation", "subject", "candidates", "continuation"),
    OpCode.CHECK_DEATH: Signature(target=on("Character"), out="bool"),
    OpCode.RANDOM_INT: Signature(low="int", high="int", out="int", pushed=1, validate=_range),
    OpCode.RESOLVE_DAMAGE: Internal("settlement", "target", "amount", adjustment="Amount", listeners=_before),
    OpCode.FINALIZE_DAMAGE: Internal("settlement", "target", "amount", adjustment="Amount", listeners=_before),
    OpCode.MARK_DAMAGE_DEALT: Internal("settlement", "die"),
    OpCode.RESOLVE_RANGE_DEFICIT: Internal("settlement", "card", "value", adjustment="Range", listeners=_before),
    OpCode.LOSE_HP: Signature(target=on("Character"), amount="number", out="number"),
    OpCode.TURN_DUELS_ADD: Signature(target=on("Character"), amount="int", out="int"),
    OpCode.TURN_COST_ADD: Signature(pool=on("Player|Character"), amount="int", out="int"),
    **{op: Internal("settlement", "die", "value", listeners=_before,
                    adjustment=op.name.removeprefix("RESOLVE_").removeprefix("DIE_").title().replace("_", ""))
       for op in VALUE_RESOLVERS},
    OpCode.VALUE_FLOOR: Signature(value_ref=on("ValueBounds"), bound="number", validate=_bounds),
    OpCode.VALUE_CEILING: Signature(value_ref=on("ValueBounds"), bound="number", validate=_bounds),
    OpCode.DIVIDE: Signature(a="number", b="number", out="number", pushed=1, validate=_nonzero),
    OpCode.FLOOR_DIV: Signature(a="number", b="number", out="number", pushed=1, validate=_nonzero),
    OpCode.PAIR: Signature(a=_value, b=_value, out="list[dynamic]", pushed=1),
    OpCode.IS: Signature(a=_value, b=_value, out="bool", pushed=1),
    OpCode.EQ: Signature(a=_value, b=_value, out="bool", pushed=1, validate=_compare),
    OpCode.COALESCE: Signature(a=_value, b=_value, out="dynamic", pushed=1, validate=_compare),
    OpCode.ALL_IN: Signature(a="list[dynamic]", b="list[dynamic]", out="bool", pushed=1),
    OpCode.LT: _comparison,
    OpCode.LE: _comparison,
    OpCode.GT: _comparison,
    OpCode.GE: _comparison,
    OpCode.AND: _logical,
    OpCode.OR: _logical,
    OpCode.MIN: _numeric,
    OpCode.MAX: _numeric,
    OpCode.ADD: _numeric,
    OpCode.SUB: _numeric,
    OpCode.MUL: _numeric,
    OpCode.NOT: Signature(value="bool", out="bool", pushed=1),
    OpCode.WHEN: Internal("block", "condition", "block"),
    OpCode.IF_ELSE: Internal("block", "condition", "then_block", "else_block"),
    OpCode.CLAMP: Signature(
        value="number",
        low="number",
        high="number",
        out="number",
        pushed=1,
        validate=_range,
    ),
    OpCode.DUP: Internal("stack", "value"),
    OpCode.POP: Internal("stack", "value"),
    OpCode.SWAP: Internal("stack", "a", "b"),
    OpCode.EVAL: Internal("block", "block"),
    OpCode.RESOLVE_TURN_DRAW_COUNT: Internal("settlement", "player", "amount", adjustment="Amount"),
    OpCode.DRAW: Signature(player=on("Player"), amount=_count, out="int", receipt="moved"),
    OpCode.DISCARD: Signature(player=on("Player"), discarded_card="Card", out="Card"),
    OpCode.RESET_COST: Signature(player=on("Player"), common=_count, personal=_count),
    OpCode.PAY_COST: Signature(listeners=_both, adjustment="Cost", card=on("Card"), amount=_count, out="bool", validate=_payment),
    OpCode.NEXT_TURN_COST: Signature(player=on("Player"), amount="int", out="int"),
    OpCode.SKILL_FINAL_ADD: Signature(card=on("Card"), amount="int", out="number"),
    OpCode.SKILL_LEVEL_ADD: Signature(card=on("Card"), amount="int", out="number"),
    OpCode.DIE_FINAL_ADD: Signature(die=on("Dice"), amount="int", out="number"),
    OpCode.DIE_LEVEL_ADD: Signature(die=on("Dice"), amount="int", out="number"),
    OpCode.DIE_BASE_ADD: Signature(die=on("Dice"), amount="int", out="number"),
    OpCode.REPEAT_DIE: Signature(die=on("Dice"), out="bool"),
    OpCode.NEXT_TURN_DUELS: Signature(target=on("Character"), amount="int", out="int"),
    OpCode.SET_SKILL_STATE: Signature(
        memory="Card", memory_state="use_state",
        card=on("Card"), key=Parameter("str", domain="memory"), value=_value, out="dynamic"
    ),
    OpCode.PLACE: Signature(side=_side, duel_index=_count, card=on("Card"), out="bool", validate=_placement),
    OpCode.ROLL: Signature(low="int", high="int", bonus="int", die=on("Dice"), out="int", validate=_range),
    OpCode.REPLACE_SKILL: Signature(card=on("Card"), target="Card", out="bool"),
    OpCode.MOVE_CARD: Signature(card=Parameter("Card", receiver=True, nullable=True), zone=_zone, out="bool"),
    OpCode.ROUTE_DIE_ATTACK: Signature(die=on("Dice"), target=Parameter("Character",nullable=True), out="bool"),
    OpCode.REDIRECT_ATTACK: Signature(
        die=on("Dice"),
        new_target=Parameter("Character", nullable=True),
        out="bool",
    ),
    OpCode.SELECT_SKILL_TARGET: Signature(card=on("Card"), out="Character", pushed=1),
    OpCode.FOR_EACH_TARGET: Internal("block", "targets", "block"),
    OpCode.DAMAGE: Signature(
        percentage="amount", credit=True, listeners=_both,
        target=on("Character"),
        amount="number",
        penetration=_grade,
        attack_type=Parameter(
            "str", choices=("none", "slash", "pierce", "blunt"), nullable=True, default=None
        ),
        out="number",
        receipt="hp_lost",
        validate=_damage,
    ),
    OpCode.RESOLVE_DAMAGE_BASE: Internal("settlement", "amount", "penetration", "percentage_damage"),
    OpCode.LIGHTCORE_DAMAGE: Signature(target=on("Character"), amount=_count, out="number"),
    OpCode.REAL_DAMAGE: Signature(target=on("Character"), amount=_count, out="number"),
    OpCode.CHANGE_LIGHTCORE_MAX: Signature(target=on("Character"), amount="int", out="number"),
    OpCode.INSTANT_DEATH: Signature(target=on("Character"), out="bool"),
    OpCode.SET_HP: Signature(target=on("Character"), amount=_count, out="number"),
    OpCode.END_DUEL: Signature(duel=on("DuelSlot"), out="bool"),
    OpCode.RESTORE_STATUS_STACKS: Signature(
        adjustment="Restore", listeners=_before,
        target=on("Character"),
        status=_effect,
        amount=_count,
        out="number",
    ),
    OpCode.BLANK_DIE: Signature(die=on("Dice")),
    OpCode.SELECT_ENEMY_CHARACTER: Signature(player=on("Player"), out="Character", pushed=1),
    OpCode.HEAL: Signature(percentage="amount", target=on("Character"), amount="number", out="number"),
    OpCode.RESOLVE_STATUS_AMOUNT: Internal("settlement", "target", "status", "amount", adjustment="Amount", listeners=_before),
    OpCode.STATUS: Signature(
        adjustment="Amount", listeners=_both,
        target=on("Character"),
        status=_effect,
        amount="int",
        out="number",
        receipt="actual_delta",
    ),
    OpCode.SPEND_STATUS: Signature(
        full=True, listeners=_both,
        adjustment="Amount",
        target=on("Character"),
        status=_effect,
        amount=Parameter("int|str", domain="spend"),
        out="number",
    ),
    OpCode.ABILITY_EFFECT: Signature(target=on("Character"), ability=_ability, amount="int", out="int"),
    OpCode.SPEND_ABILITY_EFFECT: Signature(
        target=on("Character"),
        ability=_ability,
        amount=_positive,
        out="int",
    ),
    OpCode.SHIELD: Signature(target=on("Character"), shield_kind=_shield, amount="number", out="number"),
    OpCode.STAGGER: Signature(target=on("Character"), out="bool"),
    OpCode.DESTROY: Signature(listeners=_before, target=Parameter("Card|Dice", receiver=True, nullable=True), out="bool"),
    OpCode.NEGATE_SKILL: Signature(target=on("Card"), out="bool"),
    OpCode.CLASH: Internal("settlement", "clash_pair"),
    OpCode.ATTEMPT_HIT: Signature(die=on("Dice"), target="Character", out="bool", validate=_current_die),
    OpCode.RESOLVE_HIT: Internal("settlement", "die", "target", listeners=_after),
}
