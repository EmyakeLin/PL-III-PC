"""Event source references in real hit packets, nested operations and broadcasts."""

import unittest

from models.card import Card
from models.duel import DuelSlot
from models.observations import ContractError, View
from models.opcode import OpCode
from tests.test_pls_interfaces import actor, game, pls


class EventCombat(unittest.TestCase):
    def battle(self):
        self.g = game()
        p, q = self.g.players
        self.g.turn_number, self.g.first_player = 1, p
        self.g.deploy_rosters([[actor("C"), actor("A")], [actor("B"), actor("D")]])
        self.c, self.a = p.characters  # The attacker is deliberately second in seat order.
        self.b, self.d = q.characters
        self.ctx = self.g.context
        self.ctx.stack[:] = [41, 42]

    def listen(self, owner, trigger, line, subject="any"):
        self.ctx.register_entries(owner, [dict(pls(line, trigger), subject=subject)])

    def trace(self, trigger, *keys):
        records = []
        self.ctx.register_entries(None, [dict(trigger=trigger, operation=lambda vm:
            records.append(tuple(vm.event.get(key) for key in keys)))])
        return records

    def hit(self, target, *entries):
        card = Card(self.a.player, dict(id="test", name="test", cost=1,
                    dice=[dict(type="slash", level=3, entries=list(entries))]), self.a)
        die = card.get_current_die(self.g)
        duel = DuelSlot(self.g)
        self.g.duelspace.append_new_duel(duel)
        duel.add_content(1, card)
        self.g.pipeline.start_duel_combat()
        pipe = self.g.pipeline.side_pipelines[1]
        pipe.card, pipe.die, pipe.target = card, die, target
        die.attack_redirected, die.attack_target = True, target
        list(self.g.pipeline._hit(pipe))
        self.assertEqual(die.landed_hits, 1)
        self.assertEqual(self.ctx.stack, [41, 42])
        self.assertFalse(self.ctx.event or self.ctx.executions)
        return die

    def test_hit_and_damage_listeners_match_the_explicit_event_read(self):
        long = ("Get @G Status.Event | Get Inst Status.Source -> Inst-Attacker | "
                "Apply Effect.Burn +2 -> Inst-Attacker If Inst-Attacker != None")
        for trigger, count in (("AFTER RESOLVE_HIT", 1), ("AFTER DAMAGE", 2)):
            for line in (long, "Apply Effect.Burn +2 -> @F"):
                with self.subTest(trigger=trigger, line=line):
                    self.battle()
                    self.listen(self.b, trigger, line, "target")
                    before = self.trace("BEFORE STATUS", "source", "target", "status", "amount")
                    changed = self.trace("on_status_changed", "source", "target", "actual_delta")
                    after = self.trace("AFTER STATUS", "source", "target", "actual_delta")
                    self.hit(self.b, "3", "2")
                    self.assertEqual(before, [(self.b, self.a, "Burn", 2)] * count)
                    self.assertEqual(changed, [(self.a, self.a, 2)] * count)
                    self.assertEqual(after, [(self.b, self.a, 2)] * count)
                    self.assertEqual((self.a.statuses["Burn"], self.b.hp), (2 * count, 19))
                    self.assertNotIn("Burn", self.b.statuses)

    def test_subjects_do_not_swap_the_observed_roles(self):
        self.battle()
        for holder, subject in ((self.a, "source"), (self.b, "target"), (self.c, "any")):
            self.listen(holder, "AFTER RESOLVE_HIT",
                        "Set Status.Inst-From = @F -> @S | Set Status.Inst-To = @T -> @S", subject)
        self.hit(self.b, "1")
        for holder in (self.a, self.b, self.c):
            view = View(holder.player)
            self.assertIs(view.read(holder, "Inst-From"), self.a)
            self.assertIs(view.read(holder, "Inst-To"), self.b)

    def test_nested_damage_keeps_issuer_credit_and_outer_observation_separate(self):
        self.battle()
        self.listen(self.b, "AFTER RESOLVE_HIT",
                    "Operate Damage 2 -> @F Credit Retort | Apply Effect.Burn +1 -> @F", "target")
        self.listen(self.c, "on_direct_damage_applied",
                    "Get @G Status.Event | Get Inst Status.DamageSource -> Inst-Credit | "
                    "Set Status.Inst-Credit = Inst-Credit -> @S | Set Status.Inst-From = @F -> @S")
        damage = self.trace("AFTER DAMAGE", "source", "target", "damage_source", "damage_die", "damage_cause")
        settled = self.trace("on_direct_damage_applied", "source", "target", "damage_source")
        die = self.hit(self.b, "3")
        self.assertEqual(damage, [(self.a, self.b, self.a, die, None),
                                  (self.b, self.a, self.b, None, "Retort")])
        self.assertEqual(settled, [(self.b, self.b, self.a), (self.a, self.a, self.b)])
        view = View(self.c.player)
        self.assertIs(view.read(self.c, "Inst-Credit"), self.b)
        self.assertIs(view.read(self.c, "Inst-From"), self.a)
        self.assertEqual((self.a.hp, self.b.hp, self.a.statuses["Burn"]), (22, 21, 1))

    def test_observing_a_die_does_not_grant_credit_for_it(self):
        self.battle()
        self.listen(self.b, "AFTER RESOLVE_HIT", "Operate Damage 2 -> @F Credit @D", "target")
        with self.assertRaisesRegex(ContractError, "来源骰"):
            self.hit(self.b)
        self.assertEqual(self.a.hp, 24)

    def test_source_roster_is_in_seat_order_even_for_friendly_or_self_hits(self):
        for recipient in ("a", "b", "c"):
            with self.subTest(recipient=recipient):
                self.battle()
                target = getattr(self, recipient)
                self.listen(target, "AFTER RESOLVE_HIT",
                            "Set Status.Inst-Player = @F-P -> @S | Apply Effect.Burn +2 -> @F-A", "target")
                events = self.trace("BEFORE STATUS", "source", "target", "primary_target")
                self.hit(target)
                self.assertIs(View(target.player).read(target, "Inst-Player"), self.a.player)
                self.assertEqual(events, [(target, self.c, None), (target, self.a, None)])
                self.assertEqual([x.statuses.get("Burn", 0) for x in (self.a, self.b, self.c)], [2, 0, 2])

    def test_source_and_holder_rosters_handle_departure_during_delivery_identically(self):
        def retire_next(vm):
            if vm.event["target"] is self.c:
                vm.eval_block([self.a, OpCode.INSTANT_DEATH])

        histories = []
        for ref in ("@S-A", "@F-A"):
            self.battle()
            self.listen(self.c, "AFTER RESOLVE_HIT", f"Apply Effect.Burn +1 -> {ref}", "target")
            self.ctx.register_entries(None, [dict(trigger="AFTER STATUS", operation=retire_next)])
            before = self.trace("BEFORE STATUS", "target")
            after = self.trace("AFTER STATUS", "target")
            self.hit(self.c)
            self.assertFalse(self.a.is_alive)
            self.assertEqual(after, [(self.c,)])
            self.assertEqual(self.c.statuses["Burn"], 1)
            self.assertNotIn("Burn", self.a.statuses)
            histories.append([target.id for target, in before])
        self.assertEqual(*histories)

    def test_delayed_hit_retains_departed_source_but_roster_uses_live_members(self):
        self.battle()
        self.listen(self.a, "AFTER RESOLVE_HIT", "Operate Damage 1 -> @T After Turn +1", "source")
        self.listen(self.b, "AFTER DAMAGE",
                    "Set Status.Inst-From = @F -> @S | Apply Effect.Burn +1 -> @F-A", "target")
        self.hit(self.b)
        self.ctx.eval_block([self.a, OpCode.INSTANT_DEATH])
        applied = self.trace("BEFORE STATUS", "source", "target")
        self.g.turn_number += 1
        self.ctx.dispatch_pipeline("on_turn_prepared")
        self.assertIs(View(self.b.player).read(self.b, "Inst-From"), self.a)
        self.assertEqual(applied, [(self.b, self.c)])
        self.assertEqual((self.b.hp, self.c.statuses["Burn"]), (23, 1))
        self.assertFalse(self.ctx.scheduled_effects)

    def test_missing_and_explicitly_empty_sources_have_no_implicit_recipients(self):
        self.battle()
        for trigger in ("on_turn_prepared", "on_hand_changed"):
            self.listen(self.b, trigger,
                        "Apply Effect.Burn +1 -> @F If @F != None | Apply Effect.Burn +1 -> @F-A | "
                        "Apply Effect.Energy +1 -> @S If @F-P == None")
        events = self.trace("BEFORE STATUS", "source", "target", "status")
        self.g.prepare_turn()
        card = Card(self.a.player, dict(id="hand", name="card", cost=1, dice=[]), self.a)
        with self.ctx.binding(source=self.a):
            self.a.player.cardspace.hand.add_card(card)
        self.assertEqual(events, [(self.b, self.b, "Energy")] * 2)
        self.assertEqual(self.b.statuses["Energy"], 2)

    def test_missing_source_keeps_strict_member_and_operation_checks(self):
        for line, message in (("Get @G Status.Event | Get Inst Status.Source -> Inst1", "Status.Source"),
                              ("Apply Effect.Burn +2 -> @F", "Character")):
            with self.subTest(line=line):
                self.battle()
                self.listen(self.b, "on_turn_prepared", line)
                with self.assertRaisesRegex(ContractError, message):
                    self.g.prepare_turn()

    def test_nullable_character_operand_receives_the_actual_empty_source(self):
        self.battle()
        die = self.hit(self.b)
        self.ctx.register_entries(self.a, [dict(pls("Operate RouteDieAttack @F -> @D", "Route"),
                                                subject="any", trigger_type="event")])
        for fields in ({"source": self.c}, {}, {"source": None}):
            die.attack_target = self.b
            self.ctx.publish("Route", dict(fields, die=die))
            self.assertIs(die.attack_target, fields.get("source"))

    def test_source_player_count_is_public_but_hand_is_private(self):
        self.battle()
        self.a.player.cardspace.hand.add_card(Card(self.a.player, dict(id="h", name="h", cost=1, dice=[]), self.a))
        self.listen(self.b, "AFTER RESOLVE_HIT",
                    "Get @F-P Status.HandCount | Set Status.Val-Count = Val -> @S | Get @F-P Status.Hand", "target")
        with self.assertRaisesRegex(ContractError, "所属玩家"):
            self.hit(self.b)
        self.assertEqual(View(self.b.player).read(self.b, "Val-Count"), 1)

    def test_bad_source_is_not_silently_treated_as_an_absent_character(self):
        self.battle()
        other = game()
        other.deploy_rosters([[actor("A")], [actor("B")]])
        self.ctx.register_entries(self.b, [dict(pls("Apply Effect.Burn +1 -> @F-A If @F != None", "Probe"),
                                                subject="any", trigger_type="event")])
        events = self.trace("BEFORE STATUS", "target")
        for fields in (dict(source=self.a.player), dict(source=object()), dict(source=other.players[0].characters[0]),
                       dict(source=object(), Source=self.a), dict(source=self.a, Source=self.c)):
            with self.subTest(fields=fields), self.assertRaises(ContractError):
                self.ctx.publish("Probe", fields)
        self.ctx.publish("Probe", {"Source": self.a})
        self.assertFalse(events)
        self.assertEqual(self.ctx.stack, [41, 42])
        self.assertFalse(self.ctx.event or self.ctx.executions)
