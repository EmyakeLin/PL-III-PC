"""PLScript cross-checks against the actual rules, hooks and owner of each object."""
import random
import unittest
from unittest.mock import patch

from entry.entry import Entry
from entry.pls.binding import GROUP_ROOTS
from entry.pls.native import Native
from game import Game
from loader import load_characters_from_packs
from models.actions import actions, activation_action
from models.adjustment import windows
from models.card import Card
from models.die_response import DieResponse, SkillDieTemplate
from models.observations import ContractError, Event, View, spelling
from models.opcode import OpCode
from models.pre_reveal import PreRevealDuel
from models.special_actions import SkillCopy, SpecialAction
from models.values import ValueBounds
from pipeline.timings import community_entry_triggers
from player.player import Player
from tests.test_pls_interfaces import actor, pls
from tests.test_pls_operations import battle


class Exposure(unittest.TestCase):
    def setUp(self):
        self.g, self.a, self.b, self.c, self.d, self.e, self.od, self.duel = battle()
        self.vm = Native(self.g)
        self.view = View(self.a.player)
        self.ctx = self.g.context

    def test_native_fact_projections_are_repeatable_and_pure(self):
        g, a, b, c, duel = self.g, self.a, self.b, self.c, self.duel
        duel.add_content(1, c)
        instant = PreRevealDuel(g, c, b, 0)
        response = DieResponse(SkillDieTemplate.capture(c, 1), "test", 1, 1, "use", 1)
        bounds = ValueBounds()
        bounds.set_ceiling(5)
        probes = (
            (c, "belongs_to", (a,)), (c, "has_surviving_effect", ()),
            (g.duelspace, "is_empty_duel", (1, 0)), (g.duelspace, "locate_nearest_empty_duel", (1,)),
            (duel, "play_mode", (c,)), (instant, "play_mode", (c,)),
            (duel, "has_valid_front_anchor", (1,)), (duel, "has_started_front", (1,)),
            (duel, "can_accept_rear", (1,)), (duel, "has_next_card", (1,)),
            (duel, "get_current_card", (1,)), (duel, "get_current_rear_card", (1,)),
            (duel, "tail_is_live", (c,)), (g.special, "first_open_slot", (1,)),
            (g.special, "may_place", (c,)), (g.special, "may_place_rear", (c, 0)),
            (g.special, "may_replace", (c, duel, c)), (g.pre_reveal, "pending_for", (a.player,)),
            (g.pre_reveal, "eligible_players", ()),
            (g.pre_reveal, "can_attack", (a.player,)), (g.special, "is_locked", (c,)),
            (g.special, "window_open", ("placement",)), (response, "available", ("test", 1)),
            (g.pipeline, "can_join", (duel,)), (g.pipeline, "can_replace", (duel, c)),
            (g.pipeline, "before_use", (duel, c)), (g.pipeline, "in_use", (duel, c)),
            (bounds, "apply", (7,)),
        )
        scope = self.vm.scope
        before = (self.ctx.mutation_serial, tuple(self.ctx.entries), self.g.rng.getstate())
        with (patch.object(self.ctx, "execute_op", side_effect=AssertionError("查询触发了结算")),
              patch.object(self.g, "init_dice", side_effect=AssertionError("查询实例化了骰子")),
              patch.object(Card, "__init__", side_effect=AssertionError("查询实例化了牌"))):
            for receiver, method, args in probes:
                key = spelling(method)
                with self.subTest(model=type(receiver).__name__, name=key):
                    self.assertIn(key, self.view.discover(receiver))
                    self.assertIn("Status." + key, scope.complete(
                        "Get Inst1 Status.", instances={"Inst1": receiver}, view=self.view))
                    expected = getattr(receiver, method)(*args)
                    if isinstance(expected, list):
                        expected = tuple(expected)
                    for _ in range(2):
                        self.assertEqual(self.view.read(receiver, key, *args), expected)
        self.assertEqual(before, (self.ctx.mutation_serial, tuple(self.ctx.entries), self.g.rng.getstate()))
        self.assertEqual(duel.current_card_index, {})
        self.assertEqual(self.view.read(instant, "PlayMode", c), "active")
        self.assertEqual(self.view.read(bounds, "Apply", 8), 5)
        self.assertEqual(bounds.maximum, 5)
        hidden = self.b.player.cardspace.hand.content[0]
        for receiver, key, args in ((hidden, "BelongsTo", (b,)), (g.special, "IsLocked", (hidden,)),
                                    (g.special, "MayPlace", (hidden,)), (g.pipeline, "CanReplace", (duel, hidden)),
                                    (g.special, "MayReplace", (c, duel, hidden)), (duel, "TailIsLive", (hidden,)),
                                    (g.duelspace, "IsEmptyDuel", (1, -1)), (duel, "HasNextCard", (True,)),
                                    (g.special, "OptionDecision", ()), (g.pipeline, "Frames", ())):
            with self.subTest(key=key), self.assertRaises(ContractError):
                self.view.read(receiver, key, *args)
        self.ctx.register_entries(a, [pls("Get @C Status.BelongsTo @S -> Bool1 | "
            "Get @C Status.HasSurvivingEffect -> Bool2 | Cancel If Bool1 == False | Apply Effect.Burn +1 -> @T If Bool2")])
        self.ctx.dispatch_pipeline("on_turn_start", source=a, target=b, card=c, side=1)
        self.assertEqual(b.statuses["Burn"], 1)

    def test_a_retained_die_becomes_private_when_its_card_returns_to_hand(self):
        self.assertTrue(self.view.visible(self.od))
        self.b.player.cardspace.hand.add_card(self.e)
        self.assertFalse(self.view.visible(self.od))
        self.assertFalse(self.view.discover(self.od))
        self.assertTrue(View(self.b.player).visible(self.od))
        with self.assertRaises(ContractError):
            self.view.read(self.od, "Position")
        with self.assertRaises(ContractError):
            self.view.write(self.ctx, self.od, "Val-Private", 1)

    def test_native_arguments_keep_lists_and_quoted_text_intact(self):
        self.g.turn_history.record_skill(self.a, "A, B -> C + D")
        self.ctx.register_entries(self.a, [pls(
            'Get @G Status.TurnHistory | Get Inst Status.Uses @S, "A, B -> C + D" -> Val1 | '
            'Operate Contains [1 + 1, 3], 2 | Log -> Bool1 | '
            'Set List1 = [[1, 2], [3, 4]] | Set Status.List-Pairs = List1 -> @S | '
            'Apply Effect.Burn +Val1 -> @T If Bool1')])
        self.ctx.dispatch_pipeline("on_turn_start", source=self.a, target=self.b, side=1)
        self.assertEqual(self.b.statuses["Burn"], 1)
        self.assertEqual(self.view.read(self.a, "List-Pairs"), ((1, 2), (3, 4)))

    def test_native_cancellation_is_not_a_keyword_or_plscript_cancel(self):
        for old in ({"op": "destroy", "target": "card"}, {"op": "program", "code": ["$full_hp"]}):
            with self.subTest(old=old), self.assertRaises(ValueError):
                Entry.from_spec(self.a, dict(trigger="BEFORE PAY_COST", operation=old))
        for old in ("cancel", "Cancel"):
            g, a, b, c, *_ = battle()
            g.start_turn()
            g.context.register_entries(a, [dict(trigger="BEFORE PAY_COST", operation=old)])
            with g.context.binding(source=a, target=b), self.assertRaisesRegex(ValueError, "未知词条关键词"):
                a.player.pay_skill_cost(c)
        self.g.start_turn()
        self.ctx.register_entries(self.a, [pls("Cancel | Adjust Cost 0", "BEFORE PAY_COST")])
        self.assertTrue(self.a.player.pay_skill_cost(self.c))
        self.assertEqual(self.a.used_independent_cost + self.a.player.used_cost, self.c.cost)

    def test_keyword_uses_its_registered_action_and_conflicts_are_not_advertised(self):
        scope = self.vm.scope
        self.assertIn("Ignite", scope.complete("Operate "))
        self.assertEqual(scope.signature("Ignite"), (actions()[activation_action()], ()))
        self.assertEqual(scope.signature("Draw"), (actions()["Draw"], actions()["Draw"].inputs))
        self.assertEqual(scope.complete("Operate Ignite "), [])
        usage = scope.usage("Ignite")
        self.assertEqual(usage.variables, {})
        self.ctx.register_entries(self.a, [pls("Apply Effect.Burn +2 -> @T | " + usage.source +
                                               " | Set Status.Bool-Done = Bool-Result -> @S")])
        self.ctx.dispatch_pipeline("on_turn_start", source=self.a, target=self.b, side=1)
        self.assertTrue(self.view.read(self.a, "Bool-Done"))
        with patch.dict(self.g.status_rules, {"AnotherBurn": self.g.status_rules["Burn"]}):
            self.assertNotIn("Ignite", scope.complete("Operate "))
            for call in (lambda: scope.usage("Ignite"), lambda: scope.signature("Ignite"),
                         lambda: self.vm.entry(pls("Operate Ignite -> @T"))):
                with self.assertRaises(ContractError):
                    call()

    def test_named_memory_is_typed_scoped_and_not_a_frame_store(self):
        scope = self.vm.scope
        self.view.write(self.ctx, self.a, "Val-Record", 4)
        self.assertEqual(scope.complete("Get @S Status.Val-R", view=self.view, instances={"@S": self.a}),
                         ["Status.Val-Record"])
        for token in GROUP_ROOTS:
            self.assertIn("Char.List", scope.complete("Get " + token + " Char."))
            self.vm.entry(pls("Get " + token + " Char.List"))
        self.assertEqual(scope.complete("Get @C Target:"), ["Target:Select"])
        self.assertEqual(scope.complete("Get @D Target:"), [])
        for prefix in ("Get @G Status.Event -> Inst1", "Get @S Status.TurnState -> Inst1"):
            for write in ("Set Status.List-Record = List1 -> @S", 'Operate SetCharacterState "List-Record", List1 -> @S'):
                with self.subTest(write=write), self.assertRaisesRegex(ContractError, "临时读取上下文"):
                    self.vm.entry(pls(prefix + " | Set List1 = [Inst1] | " + write))
        event = Event.snapshot(dict(opcode_frame=1, opcode="STATUS", _authority_owner=self.b, raw={"a": 2}))
        self.assertEqual(set(self.view.discover(event)), {"Opcode"})
        with self.assertRaises(ContractError):
            self.view.write(self.ctx, self.a, "List-Record", (2, (event,)))
        self.assertIsNone(self.view.read(self.a, "List-Record"))

    def test_adjust_amount_at_settlement_preserves_guards_bounds_and_order(self):
        self.assertIn("BEFORE FINALIZE_DAMAGE", community_entry_triggers())
        self.assertIn(OpCode.FINALIZE_DAMAGE, windows()["Amount"])
        for guard, delta, expected in ((False, "-3", 3), (False, "+4", 7), (True, "-3", 5)):
            with self.subTest(guard=guard, delta=delta):
                g, a, b, *_ = battle()
                ctx = g.context
                ctx.stack[:] = [42]
                if guard:
                    ctx.register_entries(a, [dict(pls("Operate ProtectDamageAmount", "BEFORE DAMAGE"), subject="any")])
                ctx.register_entries(b, [dict(pls(
                    "Get @G Status.Event | Get Inst Status.ValueRef -> Inst1 | Operate ValueFloor 3 -> Inst1 | "
                    "Operate ValueCeiling 7 -> Inst1 | Adjust Amount " + delta, "BEFORE FINALIZE_DAMAGE"),
                    subject="target")])
                ctx.deal_damage(a, b, 5)
                self.assertEqual(b.hp, 24 - expected)
                self.assertEqual(ctx.stack, [42])

    def test_turn_draw_adjust_is_native_only_and_cannot_touch_another_frame(self):
        self.assertNotIn("BEFORE RESOLVE_TURN_DRAW_COUNT", community_entry_triggers())
        spec = dict(pls("Adjust Amount 0", "BEFORE RESOLVE_TURN_DRAW_COUNT"), subject="any")
        with self.assertRaises(ContractError):
            Native(self.g, community=True).entry(spec)
        self.ctx.register_entries(self.a, [spec])
        hand = self.a.player.cardspace.hand.content
        self.a.player.draw_for_turn()
        self.assertEqual(len(hand), 1)
        self.ctx.unregister_entries(self.a)
        self.a.player.draw_for_turn()
        self.assertEqual(len(hand), 2)
        self.ctx.register_entries(self.a, [dict(pls("Adjust Amount 0", "AFTER RESOLVE_TURN_DRAW_COUNT"), subject="any")])
        self.ctx.stack[:] = [13, 17]
        with self.assertRaises(ContractError):
            self.a.player.draw_for_turn()
        self.assertEqual(self.ctx.stack, [13, 17])

    def test_bounds_are_attached_to_the_current_not_an_enclosing_frame(self):
        line = "Get @G Status.Event | Get Inst Status.ValueRef -> Inst1 | Operate ValueCeiling 1 -> Inst1"
        for trigger in ("BEFORE RESOLVE_FINAL_SCORE", "before_speed_roll"):
            with self.subTest(trigger=trigger):
                g, a, b, c, d, *_ = battle()
                ctx = g.context
                ctx.register_entries(a, [dict(pls("Operate Draw 1", trigger), subject="any"),
                                         dict(pls(line, "BEFORE DRAW"), subject="any")])
                with self.assertRaisesRegex(ContractError, "当前值的边界"):
                    if trigger == "before_speed_roll":
                        a.roll_speed()
                    else:
                        ctx.stack.extend((d, 5))
                        ctx.execute_op(OpCode.RESOLVE_FINAL_SCORE)
                self.assertFalse(ctx.op_stack)
        self.ctx.register_entries(self.a, [pls(line, "before_speed_roll")])
        limits = ValueBounds()
        self.ctx.dispatch_pipeline("before_speed_roll", source=self.a, side=1, value_ref=limits)
        self.assertEqual(limits.maximum, 1)

    def test_an_answer_cannot_reopen_a_completed_damage_window(self):
        for trigger, action in (
                ("BEFORE FINALIZE_DAMAGE", "Adjust Amount -3"),
                ("BEFORE FINALIZE_DAMAGE", "Get @G Status.Event | Get Inst Status.ValueRef -> Inst1 | "
                                           "Operate ValueCeiling 1 -> Inst1"),
                ("BEFORE DAMAGE", "Operate ProtectDamageAmount"),
                ("BEFORE DAMAGE", "Operate AddDamageModifier modifiers, armor, 2 -> @T")):
            with self.subTest(action=action):
                g, a, b, *_ = battle()
                ctx = g.context
                op = dict(plscript="Choose Menu | " + action + " | Set Status.Val-Done = 1 -> @S",
                          choices={"Menu": dict(options=[dict(id="test", then=dict(plscript="Set Val1 = 1"))])})
                ctx.register_entries(b, [dict(trigger=trigger, subject="target", operation=op)])
                ctx.deal_damage(a, b, 5)
                self.assertEqual(b.hp, 19)
                with self.assertRaises(ContractError):
                    g.special.apply(b.player, SpecialAction("choose_option", option_id="test"))
                self.assertEqual(b.hp, 19)
                self.assertIsNone(View(b.player).read(b, "Val-Done"))
                self.assertFalse(ctx.stack)
                self.assertFalse(ctx.executions)


class EventContinuations(unittest.TestCase):
    def setUp(self):
        p, q = Player(1, "P"), Player(2, "Q")
        self.g = Game([p, q], rng=random.Random(32))
        self.g.first_player = p
        self.g.deploy_rosters([[actor("A"), actor("C")], [actor("B"), actor("D")]])
        self.a, self.c = p.characters
        self.b, self.d = q.characters
        self.ctx = self.g.context
        self.ctx.stack[:] = [41, 42]
        self.view = View(q)
        self.card = Card(p, dict(id="Demo", name="Demo", cost=1, dice=[dict(type="slash", level=2)]), self.a)
        self.die = self.card.get_current_die(self.g)

    def tearDown(self):
        self.assertEqual(self.ctx.stack, [41, 42])
        self.assertFalse(self.ctx.executions)
        self.assertFalse(self.ctx.scheduled_effects)

    def attach(self, line, option=None):
        op = dict(plscript=line)
        if option:
            op["choices"] = {"Menu": dict(options=[dict(id="test", then=dict(plscript=option))])}
        self.ctx.register_entries(self.b, [dict(trigger="on_dice_hit", subject="target", operation=op)])

    def hit(self, source=None, target=None):
        self.ctx.dispatch_pipeline("on_dice_hit", source=source or self.a, target=target or self.b, side=1,
                                   card=self.card, die=self.die)

    def choose(self):
        self.assertTrue(self.g.special.apply(self.b.player, SpecialAction("choose_option", option_id="test")))

    @staticmethod
    def capture(label):
        return ("Get @G Status.Event | Get Inst Status.Source -> Inst-Src | "
                "Set Status.Inst-" + label + " = Inst-Src -> @S")

    def test_branches_loops_and_choice_share_one_event_but_keep_action_issuer(self):
        self.attach(self.capture("Flat"))
        self.attach("Check True | True: | " + self.capture("Branch") + " | Check-End | Loop [1] | " +
                    self.capture("Loop") + " | Loop-End | Choose Menu | " + self.capture("Tail") +
                    " | Apply Effect.Burn +1 -> @T", self.capture("Menu") +
                    " | Get @G Status.Event | Get Inst Status.ChosenOption -> Inst-Option | "
                    "Set Status.Inst-Option = Inst-Option -> @S")
        issuers = []
        self.ctx.register_entries(self.b, [dict(trigger="BEFORE STATUS", subject="target",
                                              operation=lambda vm: issuers.append(vm.event["source"]))])
        self.hit()
        with self.ctx.binding(source=self.c, target=self.d):
            self.choose()
        for label in ("Flat", "Branch", "Loop", "Menu", "Tail"):
            self.assertIs(self.view.read(self.b, "Inst-" + label), self.a)
        self.assertEqual(self.view.read(self.b, "Inst-Option"), "test")
        self.assertEqual(issuers, [self.b])
        self.assertEqual(self.b.statuses["Burn"], 1)

    def test_wait_uses_new_publisher_and_target_then_cancel_stops_only_this_chain(self):
        self.attach("Set Val1 = 2 | On Pulse: | Choose Menu | Apply Effect.Burn +9 -> @T",
                    self.capture("Publisher") + " | Apply Effect.Burn +Val1 -> @T | Cancel")
        self.attach("On Pulse: | Apply Effect.Burn +1 -> @T")
        self.hit()
        self.ctx.publish("Pulse", {"source": self.c, "target": self.d})
        self.choose()
        self.assertIs(self.view.read(self.b, "Inst-Publisher"), self.c)
        self.assertEqual(self.d.statuses["Burn"], 3)
        self.assertNotIn("Burn", self.b.statuses)

    def test_payload_free_publish_does_not_steal_the_publishers_target(self):
        self.attach("On Pulse: | " + self.capture("Publisher") + " | Apply Effect.Burn +2 -> @T")
        self.hit()
        self.ctx.register_entries(self.c, [pls("Publish Pulse")])
        self.ctx.dispatch_pipeline("on_turn_start", source=self.c, target=self.a, side=1)
        self.assertIs(self.view.read(self.b, "Inst-Publisher"), self.c)
        self.assertEqual(self.b.statuses["Burn"], 2)
        self.assertNotIn("Burn", self.a.statuses)

    def test_wait_replaces_the_observed_pipeline_event(self):
        self.attach("On Dice.Hit: | " + self.capture("Next") + " | Apply Effect.Burn +2 -> @T")
        self.hit()
        self.hit(self.c, self.d)
        self.assertIs(self.view.read(self.b, "Inst-Next"), self.c)
        self.assertEqual(self.d.statuses["Burn"], 2)

    def test_owner_departure_drops_wait_and_menu_but_preserves_a_paid_delay(self):
        self.attach("On Pulse: | Apply Effect.Burn +7 -> @T")
        self.attach("Choose Menu", "Apply Effect.Burn +6 -> @T")
        self.attach("Get @G Status.Event | Get Inst Status.Source -> Inst1 | Set Val1 = 2 | "
                    "Apply Effect.Burn +Val1 -> Inst1 After Turn +1 | Set Val1 = 9 | "
                    "Apply Effect.Burn +Val1 -> @S After Turn +1")
        self.hit()
        self.assertIsNotNone(self.g.special.option_decision)
        self.b.hp = 0
        self.b.check_death()
        self.assertFalse(self.g.is_over)
        self.assertIsNone(self.g.special.option_decision)
        self.ctx.publish("Pulse", {"source": self.c, "target": self.d})
        self.g.turn_number += 1
        self.ctx.dispatch_pipeline("on_turn_prepared", player=self.b.player, side=2)
        self.assertEqual(self.a.statuses["Burn"], 2)
        self.assertNotIn("Burn", self.d.statuses)
        self.assertNotIn("Burn", self.b.statuses)


class PlanBHands(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pool = {c["id"]: c for c in load_characters_from_packs()}

    def start(self, key, scenario):
        p, q = Player(1, "P"), Player(2, "Q")
        game = Game([p, q], rng=random.Random(19))
        game.first_player = p
        game.deploy_rosters([[self.pool[key], actor("ally")], [actor("enemy")]])
        owner, ally = p.characters
        opponent = q.characters[0]
        hand = p.cardspace.hand
        regular = [card for card in owner.skills if not card.out_of_combat]
        for i, card in enumerate(regular):
            card.home_deck.move_card_to(card, hand if i < 5 else p.cardspace.out_of_combat)
        first = regular[0]
        ctx = game.context

        def transfer(card, to):
            with ctx.binding(source=card.character, side=card.player.side):
                ctx.stack.extend((card.player, card, to))
                self.assertIs(ctx.execute_op(OpCode.TRANSFER_HAND_CARD), card)

        if scenario in ("lost", "stolen", "returned", "replacement", "reserve"):
            transfer(first, opponent)
            with self.assertRaises(ContractError):
                View(p).read(first, "OutOfCombat")
            if scenario == "returned":
                transfer(first, owner)
            if scenario == "stolen":
                extra = Card(q, first.printed_data, opponent)
                q.cardspace.hand.add_card(extra)
                transfer(extra, owner)
            if scenario == "replacement":
                # Matching both the controller and the printed ID is insufficient.
                hand.add_card(Card(p, first.printed_data, owner))
            if scenario == "reserve":
                other = next(card for card in owner.skills if card.out_of_combat)
                p.cardspace.out_of_combat.move_card_to(other, hand)
        elif scenario == "ally":
            transfer(first, ally)
            self.assertIs(first.character, ally)
        elif scenario == "copy":
            hand.move_card_to(first, p.cardspace.out_of_combat)
            copy = SkillCopy(owner, first.printed_data).instantiate()
            hand.add_card(copy)
            self.assertTrue(copy.destroyed)
            self.assertNotIn(copy, hand.content)
        elif scenario == "destroyed":
            ctx.push(first)
            ctx.execute_op(OpCode.DESTROY)
            self.assertTrue(first.destroyed)
            self.assertIn(first, hand.content)

        for _ in range(16):
            if game.next_step() == "on_turn_start":
                break
        else:
            self.fail("回合开始管线没有完成")
        self.assertEqual(ctx.stack, [])
        return (owner.turn_duel_bonus, p.turn_cost_adjustment, len(hand.content),
                View(p).read(owner, "HandCount"), len(q.cardspace.hand.content))

    def test_registered_cards_and_whole_hand_have_different_owners(self):
        for key in ("plan_b_heck", "plan_b_heris", "plan_b_li_ling", "plan_b_annolin", "plan_b_sa"):
            scenarios = ["full", "lost", "stolen", "returned", "ally", "replacement", "copy", "destroyed"]
            if key == "plan_b_heck":
                scenarios.append("reserve")
            for scenario in scenarios:
                with self.subTest(actor=key, scenario=scenario):
                    base = self.start(key, scenario)
                    self.assertEqual(base, self.start(key + "_plscript", scenario))
                    passed = (scenario in ("full", "returned", "ally", "destroyed")
                              or key == "plan_b_sa" and scenario in ("stolen", "replacement"))
                    self.assertEqual(base[:2], (int(passed), int(passed) + (2 if key == "plan_b_sa" else 0)))
