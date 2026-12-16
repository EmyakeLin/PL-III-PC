"""Regression checks across parsing, native dispatch, choice delivery and event isolation."""
import json
import unittest

from entry.entry import Entry
from entry.pls.native import Native
from models.observations import ContractError
from models.opcode import OpCode
from models.special_actions import SpecialAction
from tests.test_pls_operations import battle


class Restored(unittest.TestCase):
    def setUp(self):
        self.g, self.a, self.b, self.c, self.d, self.e, self.od, self.duel = battle()
        self.ctx = self.g.context
        self.ctx.stack[:] = [17, 13]

    def emit(self, line, *, pack=None, trigger="on_skill_use", fields=None, **defs):
        raw = dict(trigger=trigger, operation=dict(plscript=line, **defs))
        wire = json.loads(json.dumps(Native(self.g, pack=pack).entry(raw, owner="Character")))
        before = self.ctx.stack.copy()
        args = dict(source=self.a, side=1, target=self.b, card=self.c, die=self.d)
        with self.ctx.binding(**{**args, **(fields or {})}):
            self.ctx._invoke(Entry.from_spec(self.a, wire))
        self.assertEqual(before, self.ctx.stack)

    def test_qualified_segment_and_decision_in_loop(self):
        choices = {"Gift": dict(title="Gift", optional=True, options=[
            dict(id="yes", label="OK", then=dict(plscript="Run Pack.Cool"))])}
        self.emit("Set Val1 = 2 | Loop [Val1] -> Val2 | Choose Gift | Loop-End | Apply Effect.Burn +3 -> @T",
                  runs={"Pack.Cool": "Apply Effect.Burn +Val2 -> @T"}, choices=choices)
        for n in (0, 1):
            self.assertEqual(self.b.statuses.get("Burn", 0), n)
            self.assertTrue(self.g.special.apply(self.a.player, SpecialAction("choose_option", option_id="yes")))
        self.assertEqual(self.b.statuses["Burn"], 6)
        self.assertIsNone(self.g.special.option_decision)
        self.emit("Choose Gift | Apply Effect.Burn +3 -> @T", runs={"Pack.Cool": "Cancel"}, choices=choices)
        self.assertTrue(self.g.special.apply(self.a.player, SpecialAction("decline_option")))
        self.assertEqual(self.b.statuses["Burn"], 6)

    def test_event_is_one_shot_and_pack_local(self):
        self.emit("Set Val-X = 3 | On Pulse: | Apply Effect.Burn +Val-X -> @T", pack="A")
        self.emit("Publish Pulse", pack="B")
        self.assertFalse(self.b.statuses.get("Burn"))
        self.emit('Operate Publish "Pulse" | Publish Pulse', pack="A")
        self.assertEqual(self.b.statuses["Burn"], 3)

    def test_wait_uses_matching_die_and_new_target(self):
        self.emit("Set Val1 = 2 | On Dice.Hit: | Apply Effect.Burn +Val1 -> @T")
        for d in (self.od, self.d, self.d):
            self.ctx.dispatch_pipeline("on_dice_hit", source=self.a, target=self.a, die=d, card=d.card, side=1)
        self.assertFalse(self.b.statuses.get("Burn"))
        self.assertEqual(self.a.statuses["Burn"], 2)

    def test_lists_and_handles(self):
        self.emit("Get @T-A Char.List:ID -> List-Enemies | Set List-Matches | Loop [List-Enemies] -> Val1 | "
                  "Get-Instance:ID Val1 -> Inst1 | Add-Item Inst1 -> List-Matches | Loop-End | "
                  "Find @T in List-Matches -> Inst2 | Remove-Item Inst2 -> List-Matches | "
                  "Add-Item:0 Inst2 -> List-Matches | Apply Effect.Burn +2 -> List-Matches.extract If Inst2 === @T")
        self.emit("Set List-Empty | Apply Effect.Burn +5 -> List-Empty.extract")
        self.emit("Get @T-A Char.List | Loop [List] -> Inst1 | Find Effect.Burn in Inst1 | "
                  "Apply Effect.Burn +1 -> Inst1 If Val in [2, 3] | Loop-End")
        self.assertEqual(self.b.statuses["Burn"], 3)

    def test_continue_break_and_cancel(self):
        self.emit("Set Val1 = 5 | Loop [Val1] -> Val2 | Continue If Val2 == 1 | Break If Val2 == 4 | "
                  "Loop [2] | Apply Effect.Burn +1 -> @T | Break | Loop-End | Loop-End | "
                  "Cancel If Val2 == 4 | Apply Effect.Burn +9 -> @T")
        self.assertEqual(self.b.statuses["Burn"], 2)

    def test_credit_and_percent(self):
        self.emit("Operate Damage 12.5%MaxHP, pierce -> @T Credit @D")
        self.assertTrue(self.d.did_deal_damage)
        self.assertEqual(self.b.hp, 21)
        with self.assertRaises(ContractError):
            self.emit("Operate Damage 3 -> @T Credit @D", fields=dict(die=self.od))
        self.assertEqual(self.b.hp, 21)

    def test_deadline_and_capture(self):
        self.emit("Set Val1 = 2 | Operate Damage Val1, pierce -> @T After Duel+1 | Set Val1 = 9",
                  fields=dict(duel=self.duel))
        self.ctx.dispatch_pipeline("on_duel_start", duel=self.duel, side=1)
        self.assertEqual(self.b.hp, 24)
        self.ctx.dispatch_pipeline("on_duel_start", duel=object(), side=1)
        self.assertEqual(self.b.hp, 22)

    def test_target_selection(self):
        self.emit("Get @C Target:Select | Apply Effect.Burn +1 -> Inst")
        self.assertIsNone(self.g.special.character_decision)
        self.emit("Get @C Target:Select -> Inst1 | Apply Effect.Burn +2 -> @T If Inst1 === @T", fields={"target": None})
        self.assertTrue(self.g.special.apply(self.a.player, SpecialAction("choose_character", character=self.b)))
        self.assertEqual(self.b.statuses["Burn"], 3)

    def test_adjust_and_cancel_only_stop_script(self):
        self.ctx.register_entries(self.a, [dict(trigger="BEFORE STATUS", subject="target",
            operation=dict(plscript="Adjust Amount +1 | Cancel | Adjust Amount 0"))])
        self.emit("Apply Effect.Burn +2 -> @S")
        self.assertEqual(self.a.statuses["Burn"], 3)
        with self.assertRaises(ContractError):
            self.emit("Adjust Amount 0")

    def test_immediate_numeric_input_and_multistage_hit(self):
        self.emit("Get @G Status.Event | Get Inst Status.Amount | Min 3 | Apply Effect.Burn +Val -> @T",
                  fields=dict(amount=4))
        self.assertEqual(self.b.statuses["Burn"], 3)
        with self.assertRaises(ContractError):
            self.emit("Set Val = 6 | Get @G Status.Event | Get Inst Status.Target | Min 3")
        self.emit("Before Dice.Hit: | Adjust HitDamage +2 | On Dice.Hit: | Apply Effect.Burn +1 -> @T")
        mods = self.ctx.hit_modifiers[self.d] = []
        for event in ("before_dice_hit", "on_dice_hit"):
            self.ctx.dispatch_pipeline(event, source=self.a, side=1, target=self.b, die=self.d,
                                       card=self.c, hit_modifiers=mods)
        self.assertEqual(mods, [("damage_add", 2, "normal")])
        self.assertEqual(self.b.statuses["Burn"], 4)

    def test_invalid_programs_never_start(self):
        for line in ("Break", "Continue", "Loop [3] If True | Loop-End", "Choose Unknown",
                     "Run X", "Get @S Status.HP | Set Val1 = 1 | Min 3", "Get @S Stat.HP",
                     "Apply Effect.Burn +1 -> @T -> Val", "Check False | True: | Get @T Effect.Unknown | Check-End"):
            with self.subTest(line=line), self.assertRaises(ContractError):
                self.emit(line, runs={"X": "Run X"})
