"""Check author-visible contracts by compiling and executing real Entry programs."""

import unittest
from unittest.mock import patch

from entry.pls.flow import event_name
from entry.pls.native import Native
from models.actions import actions
from models.observations import ContractError, Event, View, describe
from models.opcode import OpCode
from models.special_actions import SpecialAction
from pipeline.pipeline_base import PipelineTriggerNode
from pipeline.pipeline_steps import step_list
from pipeline.timings import community_entry_triggers, entry_triggers, wait_headers
from tests.test_pls_interfaces import pls
from tests.test_pls_operations import battle, run


class Contracts(unittest.TestCase):
    def setUp(self):
        self.g, self.a, self.b, self.card, self.die, _, _, self.duel = battle()
        self.vm = Native(self.g)
        self.ctx = self.g.context

    def bind(self, line, **extra):
        return self.vm.entry(dict(trigger="on_turn_start", operation=dict(plscript=line, **extra)))

    def test_skipped_definitions_are_rejected_at_bind_time(self):
        for line in (
            "Check False | True: | Set Val2 = 1 | Check-End | Val2 + 1",
            "Set Val1 = 1 If False | Apply Effect.Burn +Val1 -> @T",
            "Loop [0] -> Val1 | Set Val2 = 1 | Loop-End | Apply Effect.Burn +Val2 -> @T",
            "Loop [0] -> Val1 | Loop-End | Val1 + 1",
            "Loop [[]] -> Inst1 | Loop-End | Get Inst1 Status.HP",
            "Get @S Status.HP | Loop [Val] | Set Bool1 = True | Loop-End | Cancel If Bool1",
            "Get @S Status.IsAlive | Check Bool | True: | Set Val2 = 3 | False: | Val2 + 1 | Check-End",
            "Get @S Status.IsAlive | Check Bool | False: | Set Val2 = 3 | Check-End | Val2 + 1",
            "Loop [2] | Continue If @S === @T | Set Val2 = 1 | Loop-End | Val2 + 1",
            "Loop [2] | Break If @S === @T | Set Val2 = 1 | Loop-End | Val2 + 1",
            "Run Pack.Gift If False | Val2 + 1",
            "Get @C Target:Select -> Inst1 If False | Get Inst1 Status.HP",
            "Get @S Status.HP If False | Val + 1",
        ):
            with self.subTest(line=line), self.assertRaisesRegex(ContractError, "未定义变量"):
                self.bind(line, runs={"Pack.Gift": "Set Val2 = 1"})
        self.assertEqual(self.ctx.scheduled_effects, [])

    def test_definite_assignments_flow_through_executed_paths(self):
        for prefix, result in (
            ("Check @T === @S | True: | Set Val1 = 1 | False: | Set Val1 = 2 | Check-End", 2),
            ("Check @T === @S | True: | Cancel | False: | Set Val1 = 4 | Check-End", 4),
            ("Set Val1 = 1 | Set Val1 = 4 If False", 1),
            ("Set Val1 = 3 If True", 3),
            ("Check True | True: | Set Val1 = 3 | Check-End", 3),
            ("Set Val1 = 2 | Loop [0] -> Val1 | Set Val1 = 4 | Loop-End", 2),
            ("Set Val2 = 3 | Loop [Val2] -> Val1 | Loop-End", 3),
            ("Loop [2] | Set Val1 = 4 | Break | Loop-End", 4),
            ("Loop [[2, 3]] -> Val1 | Loop-End", 3),
        ):
            with self.subTest(prefix=prefix):
                _, target, *_ = run(prefix + " | Apply Effect.Burn +Val1 -> @T")
                self.assertEqual(target.statuses["Burn"], result)

    def test_menu_arms_do_not_borrow_locals(self):
        def choose(left, right):
            options = [dict(id=str(i), then=dict(plscript=line)) for i, line in enumerate((left, right))]
            return self.bind("Choose Gift | Apply Effect.Burn +Val2 -> @T", choices={"Gift": {"options": options}})

        for right in ("Set Val1 = 2", "Val2 + 1"):
            with self.assertRaisesRegex(ContractError, "未定义变量"):
                choose("Set Val2 = 1", right)
        wire = choose("Set Val2 = 1", "Set Val2 = 2")
        self.ctx.register_entries(self.a, [wire])
        self.ctx.dispatch_pipeline("on_turn_start", source=self.a, target=self.b, side=1)
        self.assertTrue(self.g.special.apply(self.a.player, SpecialAction("choose_option", option_id="1")))
        self.assertEqual(self.b.statuses["Burn"], 2)

    def test_dynamic_event_does_not_invent_a_numeric_result(self):
        with self.assertRaisesRegex(ContractError, "Val"):
            run("Get @G Status.Event | Get Inst Status.Target | Apply Effect.Burn +Val -> @T")

    def test_wait_headers_follow_the_live_packet_declarations(self):
        for line in ("Before Dice.NoSuchStage:", "After Dice.NoSuchStage:", "On Dice.NoSuchStage:",
                     "On Dice.hit:", "Before NoSuchStage:", "Before dice.Hit:", "On Dice.Hit.X:"):
            with self.subTest(line=line), self.assertRaises(ContractError):
                self.bind(line + " | Operate Draw 1")
        with self.assertRaises(ContractError):
            self.vm.entry(pls("Operate Draw 1", "before_dice_no_such_stage"))
        with patch("pipeline.pipeline_steps.step_list", [*step_list, PipelineTriggerNode("before_demo_stage")]):
            self.assertIn("before_demo_stage", entry_triggers())
            self.bind("Before Demo.Stage: | Operate Draw 1")
            self.assertNotIn("before_demo_stage", community_entry_triggers())
            self.assertEqual(self.vm.scope.complete("Before Demo."), ["Before Demo.Stage:"])
            self.assertEqual(Native(self.g, community=True).scope.complete("Before Demo."), [])
        self.assertNotIn("Before Demo.Stage", wait_headers())
        self.assertEqual(self.ctx.scheduled_effects, [])
        for head, event in wait_headers().items():
            self.assertEqual(event_name(*head.split(), None), ["pipeline", event])
            self.assertIn(event, entry_triggers())

    def test_community_observation_is_separate_from_operation_permissions(self):
        compiler = Native(self.g, community=True, pack="Pack")
        for trigger in ("BEFORE DAMAGE", "AFTER SPEND_STATUS", "AFTER PAY_COST", "AFTER APPLY_DAMAGE",
                        "before_speed_roll", "on_hand_changed", "on_skill_replaced", "on_pre_reveal_play",
                        "on_turn_end", "before_turn_end", "on_clash_draw", "before_dice_pair"):
            compiler.entry(pls("Get @S Status.HP", trigger))
        for trigger in ("BEFORE APPLY_DAMAGE", "AFTER ENTRY", "BEFORE DUP", "BEFORE PROTECT_DAMAGE_AMOUNT",
                        "BEFORE SCHEDULE_EFFECT", "before_place", "on_turn_limits_reset"):
            self.assertIn(trigger, entry_triggers())
            with self.subTest(trigger=trigger), self.assertRaises(ContractError):
                compiler.entry(pls("Get @S Status.HP", trigger))
        for line in ("On Turn.LimitsReset: | Operate Draw 1", "Before Place: | Operate Draw 1",
                     "Operate ApplyDamage 2 -> @T", "Operate CancelOp", "Operate ForEachTarget List, \"Hit\""):
            with self.subTest(line=line), self.assertRaises(ContractError):
                compiler.entry(pls(line))
        self.assertEqual(event_name("On", "Pulse", "Pack"), ["event", "Pack.Pulse"])
        for head in ("On", "Before", "After"):
            for name, full in (("Hit", "Dice.Hit"), ("Turn", "Turn.End" if head == "After" else "Turn.Start"),
                               ("Duel", "Duel.End" if head == "After" else "Duel.Start")):
                self.assertEqual(event_name(head, name, "Pack", community=True), event_name(head, full, "Pack"))

    def test_community_named_listener_is_pack_local(self):
        vm = Native(self.g, pack="Pack", community=True)
        spec = dict(pls("Apply Effect.Energy +1 -> @S", "Pulse"), trigger_type="event", subject="any")
        self.ctx.register_entries(self.a, [vm.entry(spec)])
        self.ctx.publish("Other.Pulse", {})
        self.assertFalse(self.a.statuses.get("Energy"))
        self.ctx.publish("Pack.Pulse", {})
        self.assertEqual(self.a.statuses["Energy"], 1)
        with self.assertRaises(ContractError):
            vm.entry(dict(spec, trigger="Other.Pulse"))

    def test_waiting_alone_enables_lazy_broadcasts(self):
        self.ctx.register_entries(self.a, [pls("Before Skill.Start: | Apply Effect.Energy +1 -> @S")])
        self.ctx.dispatch_pipeline("on_turn_start", source=self.a, card=self.card, side=1)
        self.assertTrue(self.ctx.listens_to_pipeline("before_skill_start"))
        self.ctx.dispatch_pipeline("before_skill_start", source=self.a, card=self.card, side=1)
        self.assertFalse(self.ctx.listens_to_pipeline("before_skill_start"))
        self.assertEqual(self.a.statuses["Energy"], 1)

    def test_waiting_adjustment_uses_actual_hit_window(self):
        self.die._entries = ["3"]
        self.duel.add_content(1, self.card)
        pipe = self.g.pipeline
        pipe.start_duel_combat()
        side = pipe.side_pipelines[1]
        side.card, side.die, side.target = self.card, self.die, self.b
        self.die.attack_redirected, self.die.attack_target = True, self.b
        self.ctx.register_entries(self.a, [pls("Before Dice.Hit: | Adjust HitDamage +2")])
        self.ctx.dispatch_pipeline("on_turn_start", source=self.a, card=self.card, die=self.die, side=1)
        list(pipe._hit(side))
        self.assertEqual((self.die.landed_hits, self.b.hp), (1, 19))
        self.assertEqual(self.ctx.scheduled_effects, [])
        self.assertNotIn(self.die, self.ctx.hit_modifiers)

    def test_read_write_and_discovery_use_the_same_scoped_native_record(self):
        view = View(self.a.player, pack="X")
        for entity, model in ((self.a, "Character"), (self.card, "Card"), (self.die, "Dice"),
                              (view.read(self.a, "TurnState"), "TurnMemory")):
            with self.subTest(model=model):
                spec = describe(model, "Val-Count")
                with patch.object(self.ctx, "execute_op", wraps=self.ctx.execute_op) as execute:
                    view.write(self.ctx, entity, "Val-Count", 3)
                self.assertEqual(execute.call_args.args[0], spec.writer.opcode)
                self.assertEqual(view.read(entity, "Val-Count"), 3)
                self.assertEqual(view.discover(entity)["Val-Count"], spec)
                other = View(self.a.player, pack="Y")
                self.assertNotIn("Val-Count", other.discover(entity))
                self.assertIsNone(other.read(entity, "Val-Count"))
        for entity, field, value in ((self.a, "HP", 1), (self.card, "blank_skill", True),
                                    (self.die, "Val-Count", True), (self.a.player, "Val-Count", 3),
                                    (self.a, "Inst-Private", Event.snapshot({})),
                                    (self.b.player.cardspace.hand.content[0], "Val-Count", 1)):
            with self.subTest(field=field), self.assertRaises(ContractError):
                view.write(self.ctx, entity, field, value)
        self.assertEqual(self.a.hp, 24)
        self.assertEqual(view.read(self.die, "Val-Count"), 3)

    def test_operation_modifiers_are_checked_by_native_signatures(self):
        for line in ("Operate Draw 1%MaxHP", "Operate Damage 2, 3%MaxHP -> @T",
                     "Operate Heal 3 -> @S Credit @D", "Operate Ignite -> @T Credit Extra"):
            with self.subTest(line=line), self.assertRaises(ContractError):
                self.bind(line)
        with self.assertRaises(ContractError):
            actions()["Draw"].execute(self.ctx, View(self.a.player), self.a.player, (1,), credit="Other")
        with patch.object(actions()["Damage"].signature, "percentage", None):
            with self.assertRaises(ContractError):
                self.bind("Operate Damage 25%MaxHP -> @T")
        self.assertEqual(actions()["Damage"].opcode, OpCode.DAMAGE)
        self.bind("Operate Damage 25%MaxHP -> @T Credit @D")
