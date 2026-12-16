"""Pure funding estimates against real game objects and the seat adapter."""

import unittest
from unittest.mock import patch

from battle_mcp.arena_costs import budget_view
from battle_mcp.engine import ArenaEngine, hand_key
from models.card import Card, CardState
from models.character import Character
from models.costs import CostBudget, placement_permission
from models.duel import DuelSlot
from models.opcode import OpCode
from models.pre_reveal import PreRevealDuel
from models.special_actions import SkillUse


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.engine = ArenaEngine(seed=37)
        self.game = self.engine.game
        self.player, self.opponent = self.game.players
        self.actor = self.player.characters[0]
        self.other = Character(dict(id="other", name="Other", rank="NORMAL", max_hp=10, skills=[]), self.player)
        self.player.characters.append(self.other)
        self.game.start_turn()

    def card(self, price, actor=None, **data):
        actor = actor or self.actor
        key = f"sample-{self.game.card_serial}"
        return Card(actor.player, dict(id=key, name=key, cost=price, dice=[], **data), actor)

    def hand(self, price, **data):
        card = self.card(price, **data)
        self.player.cardspace.hand.add_card(card)
        return card

    def slot(self, *cards):
        slot = DuelSlot(self.game)
        self.game.duelspace.append_new_duel(slot)
        for card in cards:
            slot.add_content(card.player.side, card)
        return slot

    def view(self, *, options=(), extras=None):
        return budget_view(self.engine, 1, self.engine.state(1), options, extras or {})

    def grant_permission(self, name):
        self.game.ability_rules["Access"] = {"permissions": [name]}
        self.other.apply_ability_delta("Access", 2)

    def test_regular_rear_declaration_consumes_one_permission_before_use(self):
        self.slot(self.card(2, self.other))
        incoming = self.hand(9, actor=self.other)
        self.game.placing = self.player
        self.game.placement_capacity = 2
        self.assertIsNone(placement_permission(incoming, special=False, rear=False))
        self.assertEqual(placement_permission(incoming, special=False, rear=True), "rear_duel")
        self.assertNotIn(incoming, self.game.legal_rear_placements())
        self.grant_permission("rear_duel")
        self.assertEqual(self.game.legal_rear_placements()[incoming], [0])
        self.assertTrue(self.game.submit_placement(self.player, incoming, rear_duel_index=0))
        self.assertEqual(self.other.ability_effects["Access"], 1)
        self.assertEqual((self.player.used_cost, self.other.used_independent_cost), (0, 0))

    def test_special_front_permission_is_spent_only_without_a_printed_grant(self):
        printed = self.hand(2, actor=self.other, anytime_play=["place"])
        regular = self.hand(2, actor=self.other)
        self.assertTrue(self.game.special.may_place(printed))
        self.assertFalse(self.game.special.may_place(regular))
        self.assertIsNone(placement_permission(printed, special=True, rear=False))
        self.assertEqual(placement_permission(regular, special=True, rear=False), "place")
        self.grant_permission("place")
        self.other.turn_duel_bonus = 2
        self.assertTrue(self.game.place_in_duel(1, printed, 0, special=True))
        self.assertEqual(self.other.ability_effects["Access"], 2)
        self.assertTrue(self.game.place_in_duel(1, regular, 1, special=True))
        self.assertEqual(self.other.ability_effects["Access"], 1)

    def test_special_rear_window_and_payment_can_have_different_requirements(self):
        slot = self.slot(self.card(2, self.other))
        slot.set_rear_capacity(1, 3)
        native = self.hand(1, actor=self.other, rear_duel=True)
        plain = self.hand(1, actor=self.other)
        self.assertTrue(self.game.may_place_rear(native))
        self.assertFalse(self.game.special.may_place_rear(native, 0))
        self.assertIsNone(placement_permission(native, special=True, rear=True))
        self.assertEqual(placement_permission(plain, special=True, rear=True), "rear_duel")
        self.grant_permission("rear_duel")
        self.assertTrue(self.game.special.may_place_rear(native, 0))
        self.assertTrue(self.game.place_in_duel(1, native, 0, special=True, rear=True))
        self.assertEqual(self.other.ability_effects["Access"], 2)
        self.assertTrue(self.game.place_in_duel(1, plain, 0, special=True, rear=True))
        self.assertEqual(self.other.ability_effects["Access"], 1)
        self.other.data["rear_duel"] = True
        from_actor = self.hand(1, actor=self.other)
        self.assertIsNone(placement_permission(from_actor, special=False, rear=True))
        self.assertIsNone(placement_permission(from_actor, special=True, rear=True))
        self.assertTrue(self.game.place_in_duel(1, from_actor, 0, special=True, rear=True))
        self.assertEqual(self.other.ability_effects["Access"], 1)

    def test_special_placement_rechecks_eligibility_after_payment_hooks(self):
        self.grant_permission("place")
        incoming = self.hand(2, actor=self.other)
        def invalidate(_):
            incoming.destroyed = True
        self.game.context.register_entries(self.other, [
            dict(trigger="AFTER SPEND_ABILITY_EFFECT", operation=invalidate)
        ])
        self.assertFalse(self.game.place_in_duel(1, incoming, 0, special=True))
        self.assertEqual(self.other.ability_effects["Access"], 1)
        self.assertFalse(self.game.duelspace.space)

    def test_real_cost_receipts_and_independent_offers(self):
        ctx = self.game.context
        ctx.eval_block([self.player, 2, OpCode.TURN_COST_ADD])
        ctx.eval_block([self.actor, 2, OpCode.TURN_COST_ADD])
        first, second = self.card(4), self.card(4, self.other)
        self.slot(first, second)
        SkillUse(second, discount=1).set_price()
        a, b = self.hand(2), self.hand(2)
        with ctx.collect_facts() as facts:
            before = ctx.mutation_serial
            view = self.view()
            self.assertEqual(view, self.view())
            self.assertEqual(ctx.mutation_serial, before)
            self.assertFalse(facts)
        self.assertEqual((view["available"], view["planned"], view["remaining"]), (7, 3, 4))
        for card in (a, b):
            self.assertEqual(view["offers"][hand_key(card)]["remaining"], 2)
        for card, use in zip((first, second), view["uses"], strict=True):
            result = ctx.pay_skill_cost(card, card.use_state.get("use_discount", 0))
            self.assertEqual((result["personal_paid"], result["common_paid"], self.player.available_cost),
                             (use["personal"], use["common"], use["remaining"]))

    def test_failed_use_never_reserves_personal_or_shared_money(self):
        self.slot(self.card(8), self.card(3))
        forecast = self.view()
        failed, paid = forecast["uses"]
        self.assertFalse(failed["affordable"])
        self.assertEqual(forecast["failed_count"], 1)
        self.assertEqual((failed["shortfall"], failed["remaining"]), (2, 5))
        self.assertEqual((paid["personal"], paid["common"], forecast["remaining"]), (1, 2, 3))

    def test_skips_ended_invalid_paid_and_resumed_uses(self):
        old = self.slot(self.card(3))
        self.game.pipeline._closed_slots.add(old)
        self.game.duelspace.current_duel_index = 1
        paid, invalid, tail, upcoming, rear = (self.card(2) for _ in range(5))
        invalid.state = CardState.NEGATED
        slot = self.slot(paid, invalid, tail, upcoming)
        slot.add_rear_content(1, rear)
        slot.dice_tails[tail] = (slot, tail.instantiated_dice)
        self.game.pipeline.start_duel_combat()
        pipe = self.game.pipeline.side_pipelines[1]
        pipe.card = paid
        pipe.paid = self.game.context.pay_skill_cost(paid)["paid"]
        self.game.used_cards.append(paid)
        view = self.view()
        self.assertEqual(view["spent"], 1)
        self.assertEqual([(x["instance_id"], x["lane"]) for x in view["uses"]],
                         [(rear.instance_id, "rear"), (upcoming.instance_id, "front")])
        self.assertTrue(view["uncertain"])
        self.assertEqual((slot.current_card_index, slot.rear_card_index), ({}, {}))

    def test_staging_precedes_regular_duels_and_is_only_an_estimate(self):
        regular = self.card(6)
        self.slot(regular)
        planned = self.hand(4, pre_reveal=True)
        target = dict(kind="character", id=self.opponent.characters[0].id)
        self.engine._pre_reveal_plan_action("stage_pre_reveal", self.player, hand_key(planned), target)
        checked = self.engine._validate_pre_reveal_plans(self.player)
        self.assertTrue(checked[0]["valid"] and checked[0]["affordable"])
        view = self.view(extras={"pre_reveal_plan": checked})
        self.assertEqual([row["series"] for row in view["uses"]], ["staged", "regular"])
        self.assertNotIn(hand_key(planned), view["offers"])
        self.assertEqual((view["planned"], view["remaining"]), (3, 2))
        self.assertFalse(view["uses"][1]["affordable"])
        self.game.context.eval_block([self.player, -5, OpCode.TURN_COST_ADD])
        checked = self.engine._validate_pre_reveal_plans(self.player)
        self.assertTrue(checked[0]["valid"])
        self.assertFalse(checked[0]["affordable"])

    def test_interrupt_then_pre_reveal_then_regular_without_invoking_effects(self):
        self.slot(self.card(1))
        early, instant = self.card(2), self.card(3)
        for card, slots in ((early, self.game.pre_reveal.space.space), (instant, self.game.special.duels)):
            slot = PreRevealDuel(self.game, card, self.opponent.characters[0], None, pre_reveal=card is early)
            slot.add_content(1, card)
            slots.append(slot)
        self.game.pipeline.queue_special_duels([slot])
        before = self.game.context.mutation_serial
        view = self.view()
        self.assertEqual([u["series"] for u in view["uses"]], ["instant", "pre_reveal", "regular"])
        self.assertEqual(self.game.context.mutation_serial, before)
        self.assertEqual(self.game.pipeline._pending_special_duels, [slot])
        self.assertIsNone(slot.resolved_target)

    def test_never_probe_rules_or_disclose_a_hidden_price_listener(self):
        mine = self.hand(3)
        hidden = self.card(4, self.opponent.characters[0])
        self.opponent.cardspace.hand.add_card(hidden)
        original = self.view()
        def fail(_):
            self.fail("A projection invoked a fee rule")
        listener = dict(trigger="BEFORE PAY_COST", operation=fail)
        self.game.context.register_entries(hidden, [listener])
        self.assertEqual(self.view(), original)
        self.game.context.register_entries(mine, [listener])
        self.assertTrue(self.view()["offers"][hand_key(mine)]["uncertain"])
        self.assertEqual((self.player.used_cost, self.actor.used_independent_cost), (0, 0))

    def test_team_resource_and_prepaid_are_separate(self):
        self.game.status_rules["Sample"] = {"pool": "team"}
        self.player.team_statuses["Sample"] = 3
        cost = dict(status="Sample", amount=2)
        first = self.card(2, resource_cost=cost)
        second = self.card(3, self.other, resource_cost=cost)
        SkillUse(first, prepaid=True).set_price()
        budget = CostBudget(self.player)
        paid = budget.quote(first, commit=True)
        failed = budget.quote(second, commit=True)
        self.assertEqual((paid["price"], paid["common"], paid["resource"]["amount"]), (0, 0, 2))
        self.assertEqual(failed["resource"]["shortfall"], 1)
        self.assertFalse(failed["affordable"])
        self.assertEqual(self.player.team_statuses["Sample"], 3)
        self.assertTrue(first.use_state["cost_prepaid"])

    def test_replacements_quote_each_position_before_its_original_charge(self):
        first = self.card(3)
        second = Card(self.player, first.printed_data, self.actor)
        self.actor.skills.extend([first, second])
        self.slot(first, second)
        replacement = self.hand(2, anytime_replace=True)
        options = [dict(option, id=str(i)) for i, option in enumerate(self.engine.options(1))
                   if option["kind"] == "special_replace" and option["card_id"] == hand_key(replacement)]
        self.assertEqual(len(options), 2)
        forecast = self.view(options=options)
        quotes = [forecast["by_option"][o["id"]] for o in options]
        self.assertEqual([(q["personal"], q["remaining"]) for q in quotes], [(1, 4), (0, 1)])
        self.assertEqual([q["plan_remaining"] for q in quotes], [1, 1])
        self.assertEqual(forecast["remaining"], 0)

    def test_first_empty_front_and_rear_are_not_always_the_queue_tail(self):
        self.slot(self.card(1, self.opponent.characters[0]))
        self.slot(self.card(2))
        self.slot(self.card(2))
        key = hand_key(self.hand(2))
        ordinary = dict(id="front", card_id=key, kind="place")
        rear = dict(id="rear", card_id=key, kind="place_rear", duel_number=2)
        result = self.view(options=[ordinary, rear])
        front_quote, rear_quote = (result["by_option"][key] for key in ("front", "rear"))
        self.assertEqual((front_quote["personal"], front_quote["remaining"]), (1, 4))
        self.assertEqual((rear_quote["personal"], rear_quote["remaining"]), (0, 2))
        self.assertEqual((front_quote["plan_remaining"], rear_quote["plan_remaining"]), (0, 0))
        self.assertEqual(result["remaining"], 2)
        self.assertEqual(result["offers"][key]["remaining"], 0)

    def test_instant_attack_preempts_the_same_cards_deferred_placement(self):
        self.slot(self.card(3))
        card = self.hand(2, anytime_play=["attack", "place"])
        options = [dict(option, id=option["kind"]) for option in self.engine.options(1)
                   if option.get("card_id") == hand_key(card)]
        quotes = self.view(options=options)["by_option"]
        self.assertEqual(quotes["special_attack"]["remaining"], 4)
        self.assertEqual(quotes["special_place"]["remaining"], 1)
        self.assertEqual(quotes["special_attack"]["plan_remaining"], 1)
        self.assertEqual(quotes["special_place"]["plan_remaining"], 1)

    def test_staged_card_moves_once_and_custom_declarations_have_no_fabricated_charge(self):
        staged = self.hand(2, pre_reveal=True)
        self.slot(self.card(3))
        key = hand_key(staged)
        result = self.view(options=[dict(id="custom", kind="special_custom", card_id=key),
                                    dict(id="attack", kind="attack", card_id=key)],
                           extras={"pre_reveal_plan": [dict(card_id=key, valid=True)]})
        self.assertNotIn("custom", result["by_option"])
        self.assertEqual(result["by_option"]["attack"]["plan_remaining"], result["remaining"])

    def test_pre_reveal_response_has_its_own_position_in_the_queue(self):
        early = self.card(3)
        first = PreRevealDuel(self.game, self.card(2, self.opponent.characters[0]), self.actor, None)
        first.add_content(2, first.attack_card)
        second = PreRevealDuel(self.game, early, self.opponent.characters[0], None)
        second.add_content(1, early)
        self.game.pre_reveal.space.space.extend((first, second))
        key = hand_key(self.hand(2))
        intercept = dict(id="reply", card_id=key, kind="intercept", response_number=1)
        attack = dict(id="attack", card_id=key, kind="attack")
        forecast = self.view(options=[intercept, attack])
        self.assertEqual(forecast["by_option"]["reply"]["remaining"], 4)
        self.assertEqual(forecast["by_option"]["attack"]["remaining"], 1)
        self.assertEqual(forecast["by_option"]["reply"]["plan_remaining"], 1)

    def test_equal_cost_replacements_share_the_same_remaining_plan(self):
        count = 40
        targets = [self.card(1) for _ in range(count)]
        for target in targets:
            self.slot(target)
        incoming = [self.hand(1, anytime_replace=True) for _ in range(count)]
        actions = [dict(id=f"{i}-{j}", card_id=hand_key(card), kind="special_replace",
                        effect_target=dict(card=dict(instance_id=target.instance_id)))
                   for i, card in enumerate(incoming) for j, target in enumerate(targets)]
        with patch.object(CostBudget, "quote", autospec=True, side_effect=CostBudget.quote) as quote:
            forecast = self.view(options=actions)
        self.assertEqual(len(forecast["by_option"]), count ** 2)
        self.assertEqual(forecast["failed_count"], count - 6)
        self.assertTrue(all(view["plan_remaining"] == 0 for view in forecast["by_option"].values()))
        self.assertLess(quote.call_count, len(actions) * 3)

    def test_fees_before_refill_and_after_spending_are_distinguishable(self):
        self.game.context.eval_block([self.player, 0, 0, OpCode.RESET_COST])
        self.assertFalse(self.view()["active"])
        self.game.context.eval_block([self.player, 5, 1, OpCode.RESET_COST])
        self.assertTrue(self.game.context.pay_skill_cost(self.card(6))["paid"])
        result = self.view()
        self.assertEqual((result["active"], result["spent"], result["remaining"]), (True, 5, 0))

    def test_private_projection_and_discounted_decision(self):
        card = self.hand(5)
        key = hand_key(card)
        self.slot(self.card(5), self.card(4, actor=self.opponent.characters[0]))
        option = dict(id="opaque", target_card_id=key, effect_target=dict(zone="hand", side=1),
                      use_preview=dict(cost=2, discount=3, resource_cost=None))
        result = self.view(options=[option])
        self.assertEqual(len(result["uses"]), 1)
        self.assertEqual(result["offers"][key], result["by_option"]["opaque"])
        self.assertEqual((result["offers"][key]["price"], result["offers"][key]["remaining"]), (2, 4))
        self.assertEqual(budget_view(self.engine, None, self.engine.state(None), [], {}), {})
        self.assertEqual(budget_view(self.engine, 1, self.engine.state(2), [], {}), {})
