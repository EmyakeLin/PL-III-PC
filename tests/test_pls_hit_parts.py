"""Observe native hit and target events for printed, stack and script entries."""
import io
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace

from displayer import _split_die_entries, format_damage_part
from entry.effects import printed_damage
from loader import load_characters_from_packs
from models.card import Card, CardState, describe_entry
from models.duel import DuelSlot
from models.observations import ContractError
from models.opcode import OpCode
from tests.test_pls_interfaces import actor, game, pls


MODES = ("full", "effects_only", "damage_only")


def on_hit(line, **fields):
    return {**pls(line, "on_dice_hit"), **fields}


class HitParts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pool = {spec["id"]: spec for spec in load_characters_from_packs()}

    def setUp(self):
        self.enterContext(redirect_stdout(io.StringIO()))

    def die_entries(self, character, skill, position):
        return self.pool[character]["skills"][skill - 1]["dice"][position - 1]["entries"]

    def fixture(self, entries, *, kind="blunt"):
        g = game()
        p, q = g.players
        g.turn_number, g.first_player = 1, p
        rules = self.pool["plan_b_sa"]["status_rules"]

        def spec(key):
            return dict(actor(key), max_hp=100, status_rules=rules)

        g.deploy_rosters([[spec("A"), spec("C")], [spec("B"), spec("D")]])
        a, c = p.characters
        b, d = q.characters  # The main target is deliberately second in seat order.
        card = Card(p, dict(id="x", name="x", cost=1,
                            dice=[dict(type=kind, level=3, entries=entries)]), a)
        die = card.get_current_die(g)
        duel = DuelSlot(g)
        g.duelspace.append_new_duel(duel)
        duel.add_content(1, card)
        g.pipeline.start_duel_combat()
        pipe = g.pipeline.side_pipelines[1]
        pipe.card, pipe.die, pipe.target = card, die, d
        die.attack_redirected, die.attack_target = True, d
        events = []

        def observe(ctx):
            e = ctx.event
            events.append((e["opcode"], getattr(e.get("target"), "id", None),
                           getattr(e.get("primary_target"), "id", None), bool(e.get("damage_part"))))

        ctx = g.context
        ctx.register_entries(None, [dict(trigger="BEFORE " + op, operation=observe)
                                    for op in ("RESOLVE_HIT", "DAMAGE", "STATUS", "DESTROY", "SCHEDULE_EFFECT")])
        return SimpleNamespace(g=g, ctx=ctx, a=a, b=b, c=c, d=d, card=card, die=die, pipe=pipe, events=events)

    def hit(self, f, mode="full"):
        f.die.queued_hits.append((mode, None))
        list(f.g.pipeline._hit(f.pipe, automatic=False))
        self.assertEqual(f.die.landed_hits, 1)
        self.assertEqual([e for e in f.events if e[0] == "RESOLVE_HIT"], [("RESOLVE_HIT", "D", None, False)])
        self.assertFalse(f.ctx.stack)
        self.assertFalse(f.ctx.executions)
        self.assertFalse(f.ctx.event)
        return 100 - f.d.hp, 100 - f.b.hp

    def test_printing_and_ordinary_damage_are_independently_filtered(self):
        rule = on_hit("Operate Damage 2 -> @T | Apply Effect.Burn +1 -> @T", description="追加伤害与烧伤")
        for mode, total, flags in zip(MODES, (5, 2, 3), ([True, False], [False], [True])):
            with self.subTest(mode=mode):
                f = self.fixture(["3", rule])
                self.assertEqual(self.hit(f, mode), (total, 0))
                self.assertEqual([e[-1] for e in f.events if e[0] == "DAMAGE"], flags)
                self.assertEqual(f.d.statuses.get("Burn", 0), int(mode != "damage_only"))
                parts, lines = _split_die_entries(f.die.entries)
                self.assertEqual([part["text"] for part in parts], ["3"])
                self.assertEqual(lines, ["追加伤害与烧伤"])
        self.assertFalse(self.fixture([rule]).die.has_damage_part)

    def test_native_area_printing_and_group_action_have_distinct_order_and_classification(self):
        ordinary = on_hit("Operate Damage 2 -> @T-A")
        for grade in ("normal", "pierce", "concept"):
            text = format_damage_part(3, grade, aoe=True)
            self.assertEqual(printed_damage(text), (3, grade, True))
            self.assertTrue(describe_entry(text).startswith("群体 "))
            for mode, total in zip(MODES, (5, 2, 3)):
                with self.subTest(grade=grade, mode=mode):
                    f = self.fixture([text, ordinary])
                    self.assertTrue(f.die.has_damage_part)
                    self.assertEqual(_split_die_entries(f.die.entries)[0],
                                     [dict(amount=3, grade=grade, aoe=True, text=text)])
                    self.assertEqual(self.hit(f, mode), (total, total))
                    expected = []
                    if mode != "effects_only":
                        expected.extend([("D", "D", True), ("B", "D", True)])
                    if mode != "damage_only":
                        expected.extend([("B", "D", False), ("D", "D", False)])
                    self.assertEqual([e[1:] for e in f.events if e[0] == "DAMAGE"], expected)

    def test_listener_reads_the_observed_mark_but_starts_its_own_damage(self):
        modifier = pls("Operate AddDamageModifier hit_modifiers, damage_add, 1, normal -> @T", "before_dice_hit")
        for first in ("3", "群体 3"):
            for mark in (None, False, True):
                with self.subTest(first=first, mark=mark):
                    listener = pls("Get @G Status.Event | Get Inst Status.DamagePart -> Bool-Seen | "
                                   "Operate Damage 2 -> @T If Bool-Seen", "AFTER DAMAGE")
                    listener["subject"] = "source"
                    if mark is not None:
                        listener["operation"]["damage_part"] = mark
                    f = self.fixture([first, modifier, listener])
                    stages = []
                    f.ctx.register_entries(None, [dict(trigger="BEFORE APPLY_DAMAGE",
                        operation=lambda ctx: stages.append(ctx.event["damage_part"]))])
                    total = 6 + int(bool(mark))
                    area = first != "3"
                    self.assertEqual(self.hit(f), (total, total if area else 0))
                    flags = [True, bool(mark)] * (2 if area else 1)
                    self.assertEqual([e[-1] for e in f.events if e[0] == "DAMAGE"], flags)
                    self.assertEqual(stages, flags)

    def test_display_shape_is_not_a_settlement_marker(self):
        for bad in ("false", 1, {"amount": 2}):
            for operation in ({"plscript": "Operate Damage 2 -> @T"}, {"op": "damage", "amount": 2}):
                with self.assertRaisesRegex(ValueError, "damage_part"):
                    self.fixture([dict(trigger="on_dice_hit", operation=dict(operation, damage_part=bad))])
        raw = on_hit("Operate Damage 2 -> @T", damage_part={"amount": 2})
        self.assertEqual(self.hit(self.fixture([raw]), "effects_only"), (2, 0))

    def test_area_damage_and_breakdown_at_the_actual_hit_windows(self):
        for mode, hp, stacks in zip(MODES, (3, 0, 2), (2, 2, 0)):
            for suffix in ("", "_plscript"):
                with self.subTest(mode=mode, suffix=suffix):
                    f = self.fixture(self.die_entries("plan_b_sa" + suffix, 7, 1))
                    f.die.clash_result = "win"
                    self.assertEqual(self.hit(f, mode), (hp, hp))
                    self.assertEqual([x.statuses.get("Breakdown", 0) for x in (f.d, f.b)], [stacks, stacks])
                    operations = (["DAMAGE"] if hp else []) + (["STATUS"] if stacks else [])
                    self.assertEqual(f.events[1:], [(op, target, "D", op == "DAMAGE")
                                                     for op in operations for target in ("D", "B")])

    def test_stop_on_source_departure_die_or_card_loss_and_skip_retired_target(self):
        for part, hook, mode in ((2, "DAMAGE", "damage_only"), (3, "STATUS", "effects_only")):
            candidates = [self.die_entries("plan_b_sa" + s, 7, 1)[part - 1] for s in ("", "_plscript")]
            if hook == "DAMAGE":
                candidates.append("群体 2")
            for index, entry in enumerate(candidates):
                for change in ("source", "die", "card", "target"):
                    with self.subTest(operation=hook, form=index, change=change):
                        f = self.fixture([entry])

                        def interrupt(ctx):
                            if ctx.event.get("target") is not f.d:
                                return
                            if change in ("source", "target"):
                                ctx.eval_block([f.a if change == "source" else f.b, OpCode.INSTANT_DEATH])
                            else:
                                ctx.eval_block([getattr(f, change), OpCode.DESTROY])

                        f.ctx.register_entries(None, [dict(trigger="AFTER " + hook, operation=interrupt)])
                        self.hit(f, mode)
                        self.assertEqual([e for e in f.events if e[0] == hook],
                                         [(hook, "D", "D", hook == "DAMAGE")])

    def test_annolin_primary_bonus_and_per_target_reservation(self):
        for suffix in ("", "_plscript"):
            for mode in MODES:
                for skill, position in ((4, 2), (5, 4)):
                    with self.subTest(skill=skill, mode=mode, suffix=suffix):
                        f = self.fixture(self.die_entries("plan_b_annolin" + suffix, skill, position), kind="slash")
                        f.a.statuses["Vortex"] = 6
                        live = mode != "effects_only"
                        damage = (6, 4) if skill == 4 else (2, 2)
                        self.assertEqual(self.hit(f, mode), damage if live else (0, 0))
                        self.assertEqual([x.target for x in f.ctx.scheduled_effects],
                                         [f.d, f.b] if live and skill == 5 else [])

    def test_nested_damage_does_not_mark_the_payment_and_other_effects(self):
        for who, die, effect, index in (("waa_lake", 4, "Charge", 0), ("waa_erkes", 2, "PureEnergy", 1)):
            for suffix in ("", "_plscript"):
                for mode in MODES:
                    with self.subTest(who=who, mode=mode, suffix=suffix):
                        raw = self.die_entries(who + suffix, 2, die)[index]
                        f = self.fixture([raw])
                        f.a.statuses[effect] = 1
                        active = int(mode != "damage_only")
                        self.assertEqual(self.hit(f, mode), (active, 0))
                        self.assertEqual(f.a.statuses.get(effect, 0), 1 - active)
                        self.assertEqual([e[-1] for e in f.events if e[0] == "DAMAGE"], [True] * active)
                        if who == "waa_erkes":
                            self.assertEqual(f.d.statuses.get("Weakness", 0), 2 * active)

    def test_next_duel_destroy_keeps_the_primary_and_rechecks_card_state(self):
        for suffix in ("", "_plscript"):
            for change in ("none", "die", "negate"):
                with self.subTest(suffix=suffix, change=change):
                    f = self.fixture(self.die_entries("plan_b_sa" + suffix, 7, 2), kind="evade")
                    slot = DuelSlot(f.g)
                    f.g.duelspace.append_new_duel(slot)
                    x, y, z = (Card(f.b.player, dict(id=k, name=k, cost=1, dice=[]), f.b) for k in "xyz")
                    for card in (x, y, z):
                        slot.add_content(2, card)
                    x.state = CardState.NEGATED

                    def interrupt(ctx):
                        if ctx.event["target"] is y:
                            if change == "die":
                                ctx.eval_block([f.die, OpCode.DESTROY])
                            if change == "negate":
                                z.state = CardState.NEGATED

                    f.ctx.register_entries(None, [dict(trigger="AFTER DESTROY", operation=interrupt)])
                    f.ctx.dispatch_pipeline("on_clash_win", source=f.a, card=f.card, die=f.die, side=1, target=f.d)
                    self.assertEqual(f.d.statuses["Breakdown"], 1)
                    self.assertEqual([x.destroyed, y.destroyed, z.destroyed], [False, True, change == "none"])
                    self.assertEqual([e[1:3] for e in f.events if e[0] == "DESTROY" and e[1] in ("x", "y", "z")],
                                     [("y", "D")] + ([("z", "D")] if change == "none" else []))

    def test_hidden_card_in_a_group_stops_before_any_destroy(self):
        f = self.fixture([])
        slot = DuelSlot(f.g)
        f.g.duelspace.append_new_duel(slot)
        cards = [Card(f.b.player, dict(id=k, name=k, cost=1, dice=[]), f.b) for k in "xy"]
        for card in cards:
            slot.add_content(2, card)
        cards[-1].state = CardState.PLACED_FACE_DOWN
        f.ctx.register_entries(f.a, [pls("Get @G Status.Event | Get Inst Status.Objects -> List-Cards | "
                                        "Operate Destroy -> List-Cards.extract")])
        with self.assertRaises(ContractError):
            f.ctx.dispatch_pipeline("on_turn_start", source=f.a, objects=cards)
        self.assertFalse(any(card.destroyed for card in cards))

    def test_roster_recipients_do_not_invent_an_attack_primary(self):
        for group, ids in (("@S-A", "AC"), ("@G-A", "ACBD"), ("@T-A", "BD")):
            with self.subTest(group=group):
                f = self.fixture([on_hit(f"Apply Effect.Burn +1 -> {group}")])
                self.hit(f)
                recipients = [e[1:3] for e in f.events if e[0] == "STATUS"]
                self.assertEqual(recipients, [(i, "D" if group == "@T-A" else None) for i in ids])

    def test_ignite_energy_checks_each_ally_at_delivery_before_emitting_status(self):
        for suffix in ("", "_plscript"):
            for retire in (False, True):
                with self.subTest(suffix=suffix, retire=retire):
                    f = self.fixture(self.die_entries("plan_b_heris"+suffix, 3, 2))
                    f.d.add_status("Burn", 8)
                    def react(ctx):
                        if retire and ctx.event["target"] is f.a and ctx.event["status"] == "Energy":
                            ctx.eval_block([f.c, OpCode.INSTANT_DEATH])
                    f.ctx.register_entries(None, [dict(trigger="AFTER STATUS", operation=react)])
                    self.hit(f)
                    deliveries = [e[1] for e in f.events if e[0] == "STATUS" and e[1] in ("A", "C")]
                    self.assertEqual(deliveries, ["A"] if retire else ["A", "C"])
                    self.assertEqual(f.a.statuses["Energy"], 2)

    def test_absent_opponent_card_preserves_the_failed_native_destroy_attempt(self):
        for suffix in ("", "_plscript"):
            with self.subTest(suffix=suffix):
                f = self.fixture(self.die_entries("plan_b_heck"+suffix, 5, 3))
                seen = []
                def observe(ctx):
                    seen.append((ctx.event["target"], ctx.event["result"]))
                f.ctx.register_entries(None,[dict(trigger="AFTER DESTROY", operation=observe)])
                self.hit(f)
                self.assertEqual(seen, [(None, False)])
                self.assertFalse(f.card.destroyed)

    def test_ally_group_no_primary_and_independent_deferred_targets(self):
        f = self.fixture([])
        f.ctx.register_entries(f.a, [pls("Operate Shield reinforced, 2 -> @S-A | "
                                        "Apply Effect.Burn +1 -> @S-A After Turn +1")])
        f.ctx.dispatch_pipeline("on_turn_start", source=f.a)
        self.assertEqual([x.reinforced_shield for x in (f.a, f.c, f.b)], [2, 2, 0])
        self.assertEqual([s.target for s in f.ctx.scheduled_effects], [f.a, f.c])
        f.ctx.eval_block([f.a, OpCode.INSTANT_DEATH])
        f.g.turn_number += 1
        f.ctx.dispatch_pipeline("on_turn_prepared")
        self.assertEqual(f.c.statuses["Burn"], 1)
        self.assertNotIn("Burn", f.a.statuses)

    def test_independent_reservation_does_not_reopen_old_die_or_issue_a_new_entry(self):
        for suffix in ("", "_plscript"):
            for stale_range in (False, True):
                with self.subTest(suffix=suffix, stale_range=stale_range):
                    f = self.fixture(self.die_entries("waa_grolina"+suffix, 2, 2), kind="pierce")
                    self.hit(f)
                    if stale_range:
                        f.card.range_opponent = Card(f.d.player, dict(id="r", name="r", cost=1, dice=[]), f.d)
                        f.card.range_deficit = f.die.paired_range_deficit = 2
                    else:
                        f.ctx.register_entries(None, [dict(trigger="BEFORE STATUS", subject="any",
                            when=[dict(left="$event.issuer", op="ne", right=None)], operation=dict(op="cancel"))])
                    f.g.turn_number += 1
                    f.ctx.dispatch_pipeline("on_turn_prepared")
                    self.assertEqual(dict(f.d.statuses), {"Bind": 1, "Weakness": 1})
                    self.assertFalse(f.ctx.executions)

    def test_delayed_builtin_and_damage_use_the_captured_source_after_departure(self):
        f = self.fixture([on_hit("Operate CapStatus Effect.Burn, 1 -> @T After Turn +1 | "
                                 "Operate Damage 2 -> @T After Turn +1")])
        f.d.add_status("Burn", 3)
        self.hit(f)
        f.ctx.eval_block([f.a, OpCode.INSTANT_DEATH])
        seen = []
        def observe(ctx):
            e = ctx.event
            seen.append((e["source"], e["target"], e["issuer"], e["damage_die"]))
        f.ctx.register_entries(None, [dict(trigger="BEFORE DAMAGE", operation=observe)])
        f.g.turn_number += 1
        f.ctx.dispatch_pipeline("on_turn_prepared")
        self.assertEqual((f.d.statuses.get("Burn"), f.d.hp), (1, 98))
        self.assertEqual(seen, [(f.a, f.d, None, None)])
        self.assertFalse(f.ctx.stack or f.ctx.executions or f.ctx.scheduled_effects)

    def test_one_apply_one_reservation_two_pipes_two_reservations(self):
        split = on_hit("Apply Effect.Bind +1 -> @T After Turn +1 | Apply Effect.Weakness +1 -> @T After Turn +1")
        for character in ("waa_grolina", "waa_grolina_plscript", None):
            for retire in ("source", "target", "between"):
                with self.subTest(character=character, retire=retire):
                    entries = self.die_entries(character, 2, 2) if character else [split]
                    f = self.fixture(entries, kind="pierce")
                    self.hit(f)
                    expected = 1 if character else 2
                    self.assertEqual(len(f.ctx.scheduled_effects), expected)
                    self.assertEqual(sum(e[0] == "SCHEDULE_EFFECT" for e in f.events), expected)
                    calls = []

                    def record(ctx):
                        calls.append(ctx.event["status"])

                    def interrupt(ctx):
                        if retire == "between" and ctx.event["status"] == "Bind":
                            ctx.eval_block([f.d, OpCode.INSTANT_DEATH])

                    f.ctx.register_entries(None, [dict(trigger="BEFORE STATUS", operation=record),
                                                  dict(trigger="AFTER STATUS", operation=interrupt)])
                    if retire != "between":
                        f.ctx.eval_block([f.d if retire == "target" else f.a, OpCode.INSTANT_DEATH])
                    f.g.turn_number += 1
                    for _ in range(2):
                        f.ctx.dispatch_pipeline("on_turn_prepared")
                    self.assertFalse(f.ctx.scheduled_effects)
                    expected_calls = [] if retire == "target" else ["Bind", "Weakness"]
                    if retire == "between" and not character:
                        expected_calls = ["Bind"]
                    self.assertEqual(calls, expected_calls)
