"""PLScript references keep an event's source distinct from the entry's actor."""

import json
import unittest

from entry.pls.binding import default_receiver
from entry.pls.native import Native
from models.card import Card
from models.observations import ContractError, View
from models.special_actions import SpecialAction
from tests.test_pls_interfaces import actor, game, pls


class EventSource(unittest.TestCase):
    def setUp(self):
        self.g = game()
        self.p, self.q = self.g.players
        self.g.first_player = self.p
        self.g.turn_number = 1
        self.g.deploy_rosters([[actor("A"), actor("C")], [actor("B"), actor("D")]])
        self.a, self.c = self.p.characters
        self.b, self.d = self.q.characters
        self.ctx = self.g.context
        self.ctx.stack[:] = [17, 23]
        self.card = self.make_card(self.a)
        self.die = self.card.get_current_die(self.g)
        self.native = Native(self.g)

    def tearDown(self):
        self.assertEqual(self.ctx.stack, [17, 23])
        self.assertFalse(self.ctx.executions)
        self.assertFalse(self.ctx.scheduled_effects)
        self.assertIsNone(self.g.special.option_decision)

    def make_card(self, owner):
        return Card(owner.player, dict(id="test", name="Test", cost=1, dice=[dict(type="slash", level=2)]), owner)

    def listen(self, line, *, trigger="on_dice_hit", subject="target", **defs):
        raw = dict(trigger=trigger, subject=subject, operation=dict(plscript=line, **defs))
        # Round-trip the same native instructions that a pack carries.
        wire = json.loads(json.dumps(self.native.entry(raw, owner="Character")))
        self.ctx.register_entries(self.b, [wire])

    def hit(self, source=None, target=None):
        self.ctx.dispatch_pipeline("on_dice_hit", source=source or self.a, target=target or self.b,
                                   die=self.die, card=self.card, side=1)

    def test_types_defaults_discovery_and_rejected_spellings(self):
        scope = self.native.scope
        self.assertEqual(scope.complete("Get @F"), ["@F", "@F-A", "@F-P"])
        self.assertEqual(scope.complete("Get @F Status."), scope.complete("Get @S Status."))
        self.assertEqual(scope.complete("Get @F-P Status."), scope.complete("Get @S-P Status."))
        self.assertEqual(scope.complete("Get @F-A Char."), ["Char.List", "Char.List:ID"])
        self.assertEqual([default_receiver(k) for k in ("Character", "Player", "Card", "Dice")],
                         ["@S", "@S-P", "@C", "@D"])
        for line in ("Get @F-C Status.Cost", "Get @F-D Status.Value", "Get @From Status.HP",
                     "Get @F -> Inst-Old", "Get @F-P Status.HP", "Get @F Char.List",
                     "Set Val = @F", "Set Inst = @F-A", "Operate Heal 1 -> @F-P",
                     "Operate Draw 1 -> @F", "Apply Effect.Burn +1 -> @F-A | Log"):
            with self.subTest(line=line), self.assertRaises(ContractError):
                self.native.entry(pls(line))

    def test_named_assignment_and_target_references_do_not_replace_any_bare_slot(self):
        self.listen("Set Val = 3 | Set Bool = True | Set Inst = @S | Set List = [@T] | "
                    "Set Inst-Old = @F | Set Inst-Side = @F-P | Set List-Group = @F-A | "
                    "Apply Effect.Burn +1 -> @F | "
                    "Apply Effect.Burn +Val -> @F If Bool && Inst === @S && @T in List && "
                    "Inst-Old === @F && Inst-Side === @F-P && @F in List-Group")
        self.hit()
        self.assertEqual(self.a.statuses["Burn"], 4)
        self.assertNotIn("Burn", self.b.statuses)

    def test_omitted_receivers_still_heal_and_draw_for_the_holder(self):
        self.p.cardspace.draw.content.append(self.make_card(self.a))
        self.q.cardspace.draw.content.append(self.make_card(self.b))
        self.a.hp = self.b.hp = 20
        self.listen("Operate Heal 2 | Operate Draw 1 | Apply Effect.Burn +1 -> @F")
        self.hit()
        self.assertEqual([self.a.hp, self.b.hp], [20, 22])
        self.assertEqual([len(p.cardspace.hand.content) for p in (self.p, self.q)], [0, 1])
        self.assertEqual(self.a.statuses["Burn"], 1)

    def test_observing_the_source_player_does_not_transfer_private_hand_access(self):
        for owner in (self.a, self.c):
            self.p.cardspace.hand.content.append(self.make_card(owner))
        visible = self.native.scope.complete("Get @F-P Status.Hand", view=View(self.q), instances={"@F-P": self.p})
        self.assertEqual(visible, ["Status.HandCount"])
        self.listen("Get @F-P Status.HandCount | Apply Effect.Burn +Val -> @F")
        self.hit()
        self.assertEqual(self.a.statuses["Burn"], 2)
        self.ctx.unregister_entries(self.b)
        self.listen("Get @F-P Status.Hand | Apply Effect.Burn +7 -> @F")
        with self.assertRaisesRegex(ContractError, "所属玩家"):
            self.hit()
        self.assertEqual(self.a.statuses["Burn"], 2)

    def test_live_roster_completion_checks_every_member_under_the_same_observer(self):
        def complete(group):
            return self.native.scope.complete("Get @F-A Status.Hand", view=View(self.q), instances={"@F-A": group})

        self.assertIn("Status.Hand", complete((self.b, self.d)))
        self.assertIn("Status.HandCount", complete((self.a, self.c)))
        self.assertNotIn("Status.Hand", complete((self.a, self.c)))
        self.assertEqual(complete(()), [])
        self.listen("Get @F-A Status.Hand")
        with self.assertRaisesRegex(ContractError, "所属玩家"):
            self.hit()

    def test_missing_and_explicitly_empty_source_do_not_fall_back_to_the_holder(self):
        self.listen("Set Inst-Old = @F | Get @F-A Char.List | "
                    "Apply Effect.Burn +1 -> @F If @F != None | Apply Effect.Burn +2 -> @F-A | "
                    "Loop [List] -> Inst-X | Apply Effect.Burn +3 -> Inst-X | Loop-End | "
                    "Apply Effect.Energy +1 -> @S If Inst-Old == None && @F-P == None",
                    trigger="on_turn_prepared", subject="any")
        self.ctx.dispatch_pipeline("on_turn_prepared")
        self.ctx.dispatch_pipeline("on_turn_prepared", source=None)
        self.assertEqual(self.b.statuses["Energy"], 2)
        for ch in (self.a, self.b, self.c, self.d):
            self.assertNotIn("Burn", ch.statuses)
        self.ctx.unregister_entries(self.b)
        self.listen("Apply Effect.Burn +1 -> @F", trigger="on_turn_prepared", subject="any")
        with self.assertRaisesRegex(ContractError, "Character.*None"):
            self.ctx.dispatch_pipeline("on_turn_prepared")

    def test_check_loop_and_public_segment_observe_the_same_source_after_a_nested_action(self):
        self.ctx.register_entries(self.a, [dict(pls("Set Status.Inst-Inner = @F -> @S", "AFTER STATUS"),
                                                subject="target")])
        self.listen("Get @G Status.Event | Get Inst Status.Source -> Inst-Original | "
                    "Check @F === Inst-Original | True: | Loop [@F-A] -> Inst-Item | Run Demo.Test | "
                    "Loop-End | Check-End | Set Status.Inst-Outer = @F -> @S",
                    runs={"Demo.Test": "Apply Effect.Burn +1 -> @F If Inst-Item in @F-A"})
        self.hit()
        self.assertEqual(self.a.statuses["Burn"], 2)
        self.assertIs(View(self.p).read(self.a, "Inst-Inner"), self.b)
        self.assertIs(View(self.q).read(self.b, "Inst-Outer"), self.a)

    def test_choice_restores_the_observation_and_keeps_the_action_issuer(self):
        issuers = []
        self.ctx.register_entries(self.a, [dict(trigger="BEFORE STATUS", subject="target",
                                               operation=lambda vm: issuers.append(vm.event["source"]))])
        self.listen("Set Inst-Old = @F | Choose Menu | Apply Effect.Burn +2 -> @F If @F === Inst-Old",
                    choices={"Menu": dict(options=[dict(id="take", then=dict(plscript="Run Demo.Take"))])},
                    runs={"Demo.Take": "Get @G Status.Event | Get Inst Status.Source -> Inst-New | "
                                       "Apply Effect.Burn +1 -> @F If @F === Inst-New && @F-P != @S-P"})
        self.hit()
        self.assertFalse(issuers)
        self.ctx.dispatch_pipeline("on_turn_start", source=self.c, target=self.d)
        with self.ctx.binding(source=self.c, target=self.d):
            self.assertTrue(self.g.special.apply(self.q, SpecialAction("choose_option", option_id="take")))
        self.assertEqual(issuers, [self.b, self.b])
        self.assertEqual(self.a.statuses["Burn"], 3)
        self.assertNotIn("Burn", self.c.statuses)

    def test_next_hit_replaces_source_and_keeps_only_explicit_old_reference(self):
        self.listen("Set Inst-Old = @F | On Dice.Hit: | Apply Effect.Burn +1 -> Inst-Old | "
                    "Apply Effect.Burn +2 -> @F If @F != Inst-Old | Apply Effect.Burn +3 -> @T")
        self.hit()
        self.hit(self.c, self.d)
        self.assertEqual([ch.statuses["Burn"] for ch in (self.a, self.c, self.d)], [1, 2, 3])
        self.assertNotIn("Burn", self.b.statuses)

    def test_wait_then_choose_keeps_the_new_publishers_player_and_roster(self):
        self.listen("On Pulse: | Choose Menu | Apply Effect.Burn +2 -> @F-A",
                    choices={"Menu": dict(options=[dict(id="take", then=dict(
                        plscript="Apply Effect.Burn +1 -> @F If @F-P === @S-P"))])})
        self.hit()
        self.ctx.register_entries(self.d, [pls("Publish Pulse")])
        self.ctx.dispatch_pipeline("on_turn_start", source=self.d, target=self.a)
        self.assertTrue(self.g.special.apply(self.q, SpecialAction("choose_option", option_id="take")))
        self.assertEqual([ch.statuses.get("Burn", 0) for ch in (self.a, self.b, self.c, self.d)], [0, 2, 0, 3])

    def test_independent_delay_binds_source_and_recipients_at_registration(self):
        self.listen("Apply Effect.Burn +1 -> @F After Turn +1 | Apply Effect.Burn +2 -> @F-A After Turn +1")
        self.hit()
        self.assertEqual([(e.source, e.target) for e in self.ctx.scheduled_effects],
                         [(self.b, self.a), (self.b, self.a), (self.b, self.c)])
        self.g.turn_number += 1
        self.ctx.dispatch_pipeline("on_turn_prepared", source=self.d, target=self.b)
        self.assertEqual([ch.statuses.get("Burn", 0) for ch in (self.a, self.b, self.c, self.d)], [3, 0, 2, 0])
