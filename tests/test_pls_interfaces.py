"""Native queries and PLS are tested in the same engine as handwritten Entries."""

import json
import random
import unittest
from pathlib import Path
from unittest.mock import patch

from entry.pls.native import Native
from game import Game
from loader import load_characters_from_packs
from models.actions import actions
from models.card import Card
from models.observations import (
    ContractError,
    Event,
    View,
    fact,
    members,
    observable,
    value_type,
)
from models.opcode import OpCode
from player.player import Player

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "pls"


def actor(name):
    return {"id": name, "name": name, "rank": "NORMAL", "max_hp": 24, "skills": []}


def pls(line, trigger="on_turn_start"):
    return {"trigger": trigger, "operation": {"plscript": line}}


def game():
    return Game([Player(1, "A"), Player(2, "B")], random.Random(17))


class Interfaces(unittest.TestCase):
    def setUp(self):
        self.g = game()
        self.p, self.q = self.g.players
        self.g.first_player = self.p
        self.g.turn_number = 1
        self.g.deploy_rosters([[actor("A"), actor("C")], [actor("B")]])
        self.a, self.c = self.p.characters
        self.b = self.q.characters[0]
        self.v = View(self.p)
        self.ctx = self.g.context

    def add(self, owner, pile="hand"):
        card = Card(
            owner.player,
            {"id": "test", "name": "Test", "cost": 1, "dice": [{"type": "slash", "level": 2}]},
            owner,
        )
        owner.player.cardspace.zone(pile).content.append(card)
        return card

    def run_line(self, line, **fields):
        self.ctx.register_entries(self.a, [pls(line)])
        self.ctx.stack[:] = [7, 13]
        self.ctx.dispatch_pipeline("on_turn_start", source=self.a, target=self.b, side=1, **fields)
        self.assertEqual(self.ctx.stack, [7, 13])

    def test_hand_scope_and_live_control(self):
        cards = [self.add(self.a) for _ in range(3)] + [self.add(self.c) for _ in range(4)]
        snapshot = self.v.read(self.a, "Hand")
        cards[0].character = self.c
        self.assertIsInstance(snapshot, tuple)
        self.assertEqual(len(snapshot), 3)
        self.assertEqual([self.v.read(x, "HandCount") for x in (self.a, self.c, self.p)], [2, 5, 7])
        self.run_line(
            "Get @S Status.HandCount -> Val1 | Get @S-P Status.HandCount | "
            "Apply Effect.Energy +1 -> @S If Val1 == 2 && Val == 7"
        )
        self.assertEqual(self.a.statuses["Energy"], 1)

    def test_read_path_dispatches_no_opcodes(self):
        self.add(self.a)
        for op in ("SIZE", "ZONE_CARDS", "ADD"):
            self.ctx.register_entries(self.a, [pls("Apply Effect.Burn +1 -> @S", "AFTER " + op)])
        with patch.object(self.ctx, "execute_op", wraps=self.ctx.execute_op) as execute:
            self.run_line(
                "Get @S [Status.HandCount + Status.HP] | Get @S Status.Hand | "
                "Get @S Effect.Burn | Get @G Status.TurnNumber"
            )
        self.assertEqual(execute.call_count, 0)
        self.assertNotIn("Burn", self.a.statuses)

    def test_facts_are_discovered_on_the_owner(self):
        @observable
        class NewDomainObject:
            sample_count: int

            @property
            def dangerous(self):
                raise AssertionError("unmarked property evaluated")

            @fact
            def above(self, threshold: int) -> bool:
                return self.sample_count > threshold

        o = NewDomainObject()
        o.sample_count = 5
        self.assertEqual(self.v.read(o, "SampleCount"), 5)
        self.assertTrue(self.v.read(o, "Above", 4))
        self.assertFalse(self.v.read(o, "Above", 5))
        with self.assertRaises(ContractError):
            self.v.read(o, "Above", True)
        with self.assertRaises(ContractError):
            self.v.read(o, "Dangerous")
        scope = Native(self.g).scope
        self.assertEqual(scope.bind("Status.HandCount", model="Player").result, "int")
        self.assertEqual(set(scope.complete("Get @S Status.")), {"Status." + k for k in members("Character")})
        self.assertIn("Status.Cost", scope.complete("Get @O Status.", owner="Card"))
        self.assertNotIn("Status.Cost", scope.complete("Get @O Status.", owner="Character"))

    def test_reject_before_deployment(self):
        for text in (
            "Get @S Status.IsAlive -> Val1",
            "Get @S Status.Hand -> Inst1",
            "Get @G Status.HP",
            "Get @O Status.Cost",
            "Get @S Stat.HP",
            "Get @S HandCount",
            "Get @S Status.hp",
            "Get @S Status.Game.Context",
            "Get @S Status.Player -> Val",
            "Set Status.HP = 1 -> @S",
            "Set Status.Bool-Ready = 1 -> @S",
            "Get @S Status.SkillUseCount @S",
            "Get @S Status.HP 2",
            "Check False | True: | Get @D Status.Nonsense | Check-End",
            "Apply Effect.Energy +1 -> @G",
            "Operate Draw 1 -> @S",
            "Get @S Status.Hand | Loop [List] -> Inst1 | Get Inst1 Status.HP | Loop-End",
            "Get @S Status.IsAlive | Apply Effect.Energy + Bool -> @S",
        ):
            g = game()
            with self.subTest(text=text), self.assertRaises(ContractError):
                g.deploy_rosters([[actor("A")], [dict(actor("B"), passive_skills=[pls(text)])]])
            self.assertEqual(g.players[0].characters, [])

    def test_hidden_piles_are_not_disclosed_by_traversal(self):
        self.add(self.b)
        self.assertEqual(self.v.read(self.b, "HandCount"), 1)
        self.assertEqual(self.v.read(self.q, "HandCount"), 1)
        with self.assertRaises(ContractError):
            self.run_line("Get @S-P Status.Opponent | Get Inst Status.Hand")
        self.assertEqual(self.ctx.stack, [7, 13])
        self.assertEqual(len(View(self.q).read(self.b, "Hand")), 1)

    def test_planned_dice_are_pure_even_with_pending_repeat(self):
        card = self.add(self.a)
        card.dice[0]["entries"] = [pls("Apply Effect.Burn +1 -> @T", "on_dice_hit")]
        n = len(self.ctx.entries)
        rng = self.g.rng.getstate()
        for _ in range(2):
            self.assertEqual(self.v.read(card, "PlannedFacesCount"), 1)
        self.assertIsNone(card.instantiated_dice)
        die = card.get_current_die(self.g, register=False)
        die.repeat_requested = True
        for _ in range(2):
            faces = self.v.read(card, "PlannedFaces")
            self.assertEqual([face.is_repeat for face in faces], [False, True])
        self.assertEqual(card.current_dice_index, 0)
        self.assertEqual(card.instantiated_dice, [die])
        self.assertFalse(die.repeat_materialized)
        self.assertEqual(len(self.ctx.entries), n)
        self.assertEqual(rng, self.g.rng.getstate())
        self.assertEqual(len(list(card.planned_dice(self.g))), 2)

    def test_hidden_object_and_live_completion_have_the_same_boundary(self):
        hidden = self.add(self.b)
        scope = Native(self.g).scope
        self.assertNotIn(
            "Status.Hand", scope.complete("Get @T Status.", view=self.v, instances={"@T": self.b})
        )
        self.assertIn(
            "Status.HandCount", scope.complete("Get @T Status.", view=self.v, instances={"@T": self.b})
        )
        self.assertEqual(scope.complete("Get Inst Status.", view=self.v, instances={"Inst": hidden}), [])
        with self.assertRaises(ContractError):
            self.v.read(hidden, "ID")
        self.assertEqual(View(self.q).read(hidden, "ID"), "test")
        self.assertIn("Draw", scope.complete("Operate D"))
        event = Event.snapshot({"previous_count": 2, "hand_count": 3, "stack": self.ctx})
        self.assertEqual(
            scope.complete("Get Inst Status.", view=self.v, instances={"Inst": event}),
            ["Status.HandCount", "Status.PreviousCount"],
        )

    def test_fallback_and_live_effect_input(self):
        self.g.status_rules["Limited"] = {"cap": 5}
        self.run_line(
            "Get @S Status.Val-Saved ?? 2 -> Val1 | Get @S Status.StatusCap Effect.Limited | "
            "Val - Val1 | Apply Effect.Energy + Val -> @S"
        )
        self.assertEqual(self.a.statuses["Energy"], 3)
        self.assertIsNone(self.v.read(self.a, "Val-Saved"))

    def test_dynamic_mismatch_prevents_the_action(self):
        with self.assertRaises(ContractError):
            self.run_line(
                "Get @G Status.Event | Get Inst Status.Test -> Val1 | Apply Effect.Energy + Val1 -> @S",
                test=True,
            )
        self.assertNotIn("Energy", self.a.statuses)
        self.assertEqual(self.ctx.stack, [7, 13])

    def test_group_deduplicates_shared_pools(self):
        self.g.status_rules["Shared"] = {"pool": "team"}
        self.p.team_statuses["Shared"] = 4
        self.run_line(
            "Get @S-A Effect.Shared -> Val1 | Get @S-A Status.HP | "
            "Apply Effect.Energy + Val1 -> @S If Val == 48"
        )
        self.assertEqual(self.a.statuses["Energy"], 4)

    def test_typed_loop_and_numeric_pipe(self):
        self.add(self.a)
        self.add(self.c)
        self.run_line(
            "Get @S-P Status.Hand | Set Val1 = 0 | Loop [List] -> Inst-Card | "
            "Get Inst-Card Status.Cost | Val1 + Val -> Val1 | Loop-End | "
            "Val1 / 3 | Round-Up | Apply Effect.Energy + Val -> @S"
        )
        self.assertEqual(self.a.statuses["Energy"], 1)

    def test_trigger_event_vs_live_value(self):
        self.add(self.a)
        self.add(self.a, "draw")
        self.run_line(
            "Operate Draw 1 | Log -> Val-Drawn | Get @G Status.Event -> Inst-E | "
            "Get Inst-E Status.HandCount -> Val-Old | Get @S Status.HandCount | "
            "Apply Effect.Energy + Val-Drawn -> @S If Val-Old == 1 && Val == 2",
            hand_count=1,
        )
        self.assertEqual(self.a.statuses["Energy"], 1)
        with self.assertRaises(ContractError):
            self.v.read(Event.snapshot({}), "HandCount")

    def test_real_hand_event(self):
        self.ctx.register_entries(
            self.a,
            [
                pls(
                    "Get @G Status.Event | Get Inst Status.PreviousCount -> Val1 | "
                    "Get Inst Status.HandCount -> Val2 | Apply Effect.Energy +1 -> @S If Val2 > Val1",
                    "on_hand_changed",
                )
            ],
        )
        self.add(self.a, "draw")
        self.p.cardspace.draw.move_card_to(0, self.p.cardspace.hand)
        self.p.cardspace.hand.move_card_to(0, self.p.cardspace.draw)
        self.assertEqual(self.a.statuses["Energy"], 1)

    def test_memory_and_turn_lifetime(self):
        self.run_line(
            "Get @S Status.TurnState -> Inst-Turn | Set Status.Bool-Ready = True -> Inst-Turn | "
            "Get Inst-Turn Status.Bool-Ready | Set Status.Val-Total = 2 -> @S If Bool"
        )
        self.assertTrue(self.v.read(self.v.read(self.a, "TurnState"), "Bool-Ready"))
        self.assertIsNone(View(self.p, pack="unrelated").read(self.a, "Val-Total"))
        self.g.turn_count = 1
        self.g.open_turn()
        self.assertIsNone(self.v.read(self.v.read(self.a, "TurnState"), "Bool-Ready"))
        self.assertEqual(self.v.read(self.a, "Val-Total"), 2)

    def test_args_and_history(self):
        card = self.add(self.a)
        self.g.turn_history.record_skill(self.a, card.id)
        self.g.turn_history.record_clash(self.g.duel_position(), self.a, "win")
        self.run_line(
            "Get @S Status.SkillUseCount @C -> Val1 | Get @G Status.DuelOffset 0 -> List1 | "
            'Get @G Status.TurnHistory | Get Inst Status.ClashesAt @S, "win", List1 | '
            "Apply Effect.Energy + Val1 -> @S If Val == 1",
            card=card,
        )
        self.assertEqual(self.a.statuses["Energy"], 1)

    def test_failed_payment_is_distinct_from_zero(self):
        self.run_line(
            "Spend:Full @S Effect.Burn 2 | Log -> Val1 | "
            "Get @S Effect.Burn | Apply Effect.Energy +1 -> @S If Val1 == None && Val == 0"
        )
        self.assertEqual(self.a.statuses["Energy"], 1)

    def test_mixed_wire_and_receipt(self):
        self.g.status_rules["Limited"] = {"cap": 3}
        native = Native(self.g)
        self.assertEqual(actions()["Draw"].opcode, OpCode.DRAW)
        raw = pls("Apply Effect.Limited +9 -> @T | Log Val1 | Apply Effect.Energy + Val1 -> @S")
        wire = json.loads(json.dumps(native.entry(raw)))
        self.ctx.register_entries(
            self.a,
            [
                wire,
                {
                    "trigger": "on_turn_start",
                    "operation": {"op": "program", "code": ["$self", "Energy", 1, "STATUS"]},
                },
            ],
        )
        self.ctx.dispatch_pipeline("on_turn_start", source=self.a, target=self.b, side=1)
        self.assertEqual(self.b.statuses["Limited"], 3)
        self.assertEqual(self.a.statuses["Energy"], 4)


class PlainPack(unittest.TestCase):
    def test_passive_card_and_die_in_real_turn(self):
        g = game()
        p, q = g.players
        data = load_characters_from_packs(EXAMPLE)
        original = json.dumps(data[0]["skills"])
        g.deploy_rosters([data, data])
        self.assertEqual(original, json.dumps(data[0]["skills"]))
        a, b = p.characters[0], q.characters[0]
        for _ in range(10):
            if g.next_step() == "logic_start_placement":
                break
        self.assertEqual(a.statuses["Energy"], 1)
        self.assertEqual((g.turn_count, g.turn_number), (0, 1))
        card = next(c for c in p.cardspace.hand.content if c.id == "Spark")
        if g.placing is q:
            g.submit_placement(q, None, after="end")
        g.submit_placement(p, card, after="end")
        if g.placing is q:
            g.submit_placement(q, None, after="end")
        view = View(p)
        for _ in range(100):
            step = g.next_step()
            node = step[0] if isinstance(step, tuple) else step
            for obj in (
                g,
                g.gamerule,
                g.pipeline,
                p,
                a,
                card,
                g.duelspace,
                g.pre_reveal,
                g.special,
                *g.pipeline.lanes(),
                *g.board_slots(),
                *card.materialized_dice(),
            ):
                for key, member in members(value_type(obj)).items():
                    if not member.args:
                        view.read(obj, key)
            if node == "on_skill_use":
                self.assertIs(view.read(card, "Bool-Charged"), True)
            if node == "on_dice_hit":
                break
        self.assertEqual(node, "on_dice_hit")
        self.assertEqual(b.statuses["Burn"], 2)
        self.assertEqual(b.hp, 24 - card.instantiated_dice[0].value)
        self.assertLess(b.hp, 24)
        self.assertEqual(g.context.stack, [])
