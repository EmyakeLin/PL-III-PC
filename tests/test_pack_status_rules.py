import io
import unittest
from contextlib import redirect_stdout

from displayer import Displayer
from game import Game
from loader import load_characters_from_packs
from models.character import Character
from models.opcode import OpCode
from player.player import Player


class PackStatusRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        carrier = next(c for c in load_characters_from_packs() if c["id"] == "nova_lin_qiu")
        cls.star_knot = carrier["status_rules"]["StarKnot"]

    def setUp(self):
        self.enterContext(redirect_stdout(io.StringIO()))
        left, right = Player(1, "甲方"), Player(2, "乙方")
        self.game = Game([left, right])
        self.rules = {
            "Resource": {},
            "StarKnot": self.star_knot,
            "BonusSource": {"requires_status": "Resource", "sustain": {"Strength": 2}},
        }
        skills = [dict(id=name, name=name, cost=price, dice=[])
                  for name, price in (("甲", 4), ("乙", 4), ("丙", 3))]
        self.owner = Character(dict(id="a", name="甲", rank="NORMAL", max_hp=6, skills=skills,
                                    status_rules=self.rules), left)
        self.other = Character(dict(id="b", name="乙", rank="NORMAL", max_hp=6, skills=skills), right)
        left.characters.append(self.owner)
        right.characters.append(self.other)
        self.game.first_player = left
        self.owner.init_cards()
        self.other.init_cards()

    def test_batch_freezes_targets_before_dispatch_and_reduces_after_all_passives(self):
        observed = []
        def listen(ctx):
            observed.append(tuple((c, c.statuses["StarKnot"]) for c in ctx.event["targets"]))
            for c in ctx.event["targets"]:
                c.add_status("StarKnot", 2)
        for actor in (self.owner, self.other):
            self.game.context.register_entries(actor, [{"trigger_type": "event", "trigger": "on_star_lock",
                                                      "subject": "any", "operation": listen}])
        self.game.start_turn()
        self.other.add_status("StarKnot", 11)
        self.other.add_status("StarKnot", 4)
        self.assertEqual(self.other.status_overflow, {"StarKnot": 3})
        self.game.finish_turn()
        self.assertEqual(observed, [])
        self.game.start_turn()  # The global entry may publish only once in a turn.
        self.other.add_status("StarKnot", 3)
        self.owner.add_status("StarKnot", 30)
        self.game.context.dispatch_pipeline("before_turn_end")
        self.game.finish_turn()
        self.assertEqual(observed, [((self.owner, 12), (self.other, 12))] * 2)
        for actor in (self.owner, self.other):
            self.assertEqual((actor.statuses["StarKnot"], actor.status_overflow), (6, {}))

    def test_no_overflow_until_effective_delta_passes_cap(self):
        receipts = []
        ctx = self.game.context
        mark = {"left": "$event.status", "op": "eq", "right": "StarKnot"}
        ctx.register_entries(self.other, [
            {"trigger": "BEFORE STATUS", "when": [mark, {"left": "$event.amount", "op": "ge", "right": 1}],
             "operation": {"op": "program", "code": [1, "SUB"]}},
            {"trigger": "AFTER STATUS", "when": [mark],
             "operation": lambda vm: receipts.append((vm.event["previous_stacks"], vm.event["actual_delta"],
                                                      vm.event["status_overflow"]))},
        ])
        self.other.add_status("StarKnot", 12)
        self.other.add_status("StarKnot", 4)
        self.assertEqual(receipts, [(0, 11, 0), (11, 1, 2)])
        self.assertEqual(self.other.status_overflow, {"StarKnot": 2})

    def test_sustained_and_ordinary_stacks_have_independent_lifetimes(self):
        self.owner.add_status("BonusSource", 1)
        self.assertNotIn("Strength", self.owner.statuses)
        self.owner.add_status("Resource", 3)
        self.owner.add_status("Strength", 1)
        self.owner.add_status("BonusSource", 1)
        self.assertEqual(self.owner.statuses["Strength"], 3)
        self.game.finish_turn()
        self.assertEqual(self.owner.statuses["Strength"], 2)
        self.owner.add_status("Strength", 3)
        self.game.context.eval_block([self.owner, "Resource", 2, OpCode.SPEND_STATUS])
        self.assertEqual(self.owner.statuses["Strength"], 5)
        self.game.context.eval_block([self.owner, "Resource", 3, OpCode.SPEND_STATUS])
        self.assertEqual(self.owner.statuses, {"Strength": 3})
        self.owner.add_status("Resource", 1)
        self.assertNotIn("BonusSource", self.owner.statuses)

    def test_restriction_keeps_hand_tie_order_and_protects_all_payment_modes(self):
        hand = self.owner.player.cardspace.hand
        first, second, cheap = self.owner.skills
        for card in (second, first, cheap):
            hand.add_card(card)
        self.game.start_turn()
        self.owner.add_status("Restriction", 1)
        self.assertTrue(self.owner.skill_restricted(second))
        self.assertFalse(self.owner.skill_restricted(first))
        self.assertTrue(self.game.place_in_duel(self.owner.player.side, second, 0))
        second.use_state["cost_prepaid"] = True
        self.assertFalse(self.owner.player.pay_skill_cost(second))
        self.assertEqual((self.owner.used_independent_cost, self.owner.player.used_cost), (0, 0))
        self.assertTrue(self.owner.skill_restricted(first))
        self.owner.clear_status("Restriction")
        self.assertTrue(self.owner.player.pay_skill_cost(second))

    def test_next_turn_cost_reductions_floor_replenishment_at_zero(self):
        self.game.context.eval_block([self.owner.player, -8, OpCode.NEXT_TURN_COST])
        self.game.start_turn()
        self.assertEqual(self.owner.player.available_cost, 0)
        self.assertEqual(self.owner.available_cost, 1)

    def test_public_overflow_and_private_hand_restrictions(self):
        for card in self.owner.skills:
            self.owner.player.cardspace.hand.add_card(card)
        self.owner.add_status("Restriction", 1)
        self.owner.add_status("StarKnot", 17)
        self.assertIn("星结溢出 5/6", self.owner.combat_summary())
        for viewer in (None, 1, 2):
            frame = Displayer(self.game, viewer_side=viewer).snapshot()["players"][0]
            self.assertEqual(frame["characters"][0]["status_overflow"], {"StarKnot": {"amount": 5, "threshold": 6}})
            if viewer == 1:
                self.assertEqual([card["use_restricted"] for card in frame["hand"]], [True, False, False])
            else:
                self.assertIsNone(frame["hand"])
