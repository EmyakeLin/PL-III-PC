"""PlanB originals and PLScript variants use the same seeded combat pipeline."""

import io
import json
import random
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from game import Game
from tests.pls_archive import load_with_printings
from models.card import Card
from models.opcode import OpCode
from player.player import Player


PACKS = Path(__file__).resolve().parents[1] / "_packs"


def compare_entries(test, original, variant):
    """Include alternate forms and keyword strings, comparing every non-operation field."""
    if isinstance(original, list):
        test.assertEqual(len(original), len(variant))
        return sum(compare_entries(test, a, b) for a, b in zip(original, variant))
    if isinstance(original, dict):
        test.assertEqual(original.keys(), variant.keys())
        if "operation" in original:
            test.assertEqual({k: v for k, v in original.items() if k != "operation"},
                             {k: v for k, v in variant.items() if k != "operation"})
            if original["operation"] == variant["operation"]:
                return 0
            line = variant["operation"]["plscript"]
            test.assertTrue(line and line.isascii() and len(line.splitlines()) == 1)
            return 1
        return sum(compare_entries(test, v, variant[k]) for k, v in original.items())
    test.assertEqual(original, variant)
    return 0


class PlanBTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pool = {row["id"]: row for row in load_with_printings()}

    def test_printing(self):
        rewritten = json.loads((PACKS.with_name("_packs_legacy") / "plan_b_plscript.json").read_text(encoding="utf8"))
        self.assertEqual(set(rewritten), {"faction", "characters"})
        self.assertEqual(rewritten["faction"], "PlanB")
        self.assertEqual(len(rewritten['characters']), 4)
        counts = {}
        for name in ("plan_b_heck", "plan_b_heris", "plan_b_li_ling", "wind_plan_b"):
            original, = json.loads((PACKS / (name + ".json")).read_text(encoding="utf8"))["characters"]
            key = original["id"] + "_plscript"
            variant = next(c for c in rewritten["characters"] if c["id"] == key)
            counts[name] = compare_entries(self, dict(original, id=key, rules_id=original["id"],
                                                           name=original["name"] + " plscript"), variant)
        self.assertEqual(counts, {"plan_b_heck": 34, "plan_b_heris": 13, "plan_b_li_ling": 17, "wind_plan_b": 33})

    def battle(self, key, skill, *, energy=0, charge=0, burn=0, vortex=0,
               ammo=0, oppose=False, full=False, next_slot=False):
        p, q = Player(1, "A"), Player(2, "B")
        game = Game([p, q], rng=random.Random(31))
        game.first_player = p
        dummy = dict(id="dummy", name="dummy", max_hp=100, rank="NORMAL", skills=[])
        opponents = [dummy, dict(dummy, id="second", name="second")] if next_slot else [dummy]
        game.deploy_rosters([[self.pool[key]], opponents])
        a, b = p.characters[0], q.characters[0]
        game.start_turn()
        p.max_cost = 10
        for actor, status, count in ((a, "Energy", energy), (a, "Concentration", charge),
                                     (a, "Ammo", ammo), (b, "Burn", burn), (b, "Vortex", vortex)):
            if count:
                actor.add_status(status, count)
        if full:
            game.context.dispatch_pipeline("on_turn_start")
        card = next(s for s in a.skills if s.id == skill)
        self.assertTrue(game.place_in_duel(1, card, 0))
        if oppose:
            opposing = Card(q, dict(id="spar", name="spar", cost=0, dice=[
                dict(type="pierce", level=1, base_value=-50) for _ in range(3)
            ]), b)
            self.assertTrue(game.place_in_duel(2, opposing, 0))
        if next_slot:
            guard = Card(q, dict(id="guard", name="guard", cost=0, dice=[dict(type="block", level=1)]),
                         q.characters[1])
            self.assertTrue(game.place_in_duel(2, guard, 1))
        game.reveal_cards()
        game.pipeline.start_duel_combat()
        for _ in range(1800):
            game.next_step()
            if game.is_over or not game.pipeline.in_duel_phase:
                break
        else:
            self.fail("Duel did not finish")
        dice = [(d.position, d.base_value, d.final_score, d.clash_result, d.landed_hits)
                for d in (card.instantiated_dice or []) if d is not None]
        result = dict(dice=dice, hp=(a.hp, b.hp), shield=a.shield, own=dict(a.statuses),
                      enemy=dict(b.statuses), hand=[s.id for s in p.cardspace.hand.content])
        if next_slot:
            other = q.characters[1]
            result["second"] = (other.hp, dict(other.statuses))
        game.finish_turn()
        game.start_turn()
        result["next"] = (dict(a.statuses), dict(b.statuses))
        return result

    def compare(self, actor, skill, **scenario):
        with redirect_stdout(io.StringIO()):
            original = self.battle("plan_b_" + actor, skill, **scenario)
            variant = self.battle("plan_b_" + actor + "_plscript", skill, **scenario)
        self.assertEqual(original, variant)
        return variant

    def test_heris_conversion_and_ignition(self):
        for burn in (3, 4, 16, 20):
            with self.subTest(burn=burn):
                self.compare("heris", "heris_flame_conversion", burn=burn, energy=4)
        crush = self.compare("heris", "heris_crush", burn=6, energy=8)
        self.assertEqual(crush["own"]["Concentration"], 1)
        self.assertEqual(crush["next"][1]["Bind"], 1)

    def test_li_ling_full_payment(self):
        for energy, base in ((7, 0), (8, 2)):
            with self.subTest(energy=energy):
                result = self.compare("li_ling", "li_ling_sky", charge=3, energy=energy)
                self.assertEqual([d[1] for d in result["dice"]], [base, base])
        self.compare("li_ling", "li_ling_chain", energy=6, burn=8)

    def test_heck_excess_and_repeat_limit(self):
        for energy in (16, 17, 18, 20):
            with self.subTest(energy=energy):
                red = self.compare("heck", "heck_red_blade", energy=energy, oppose=True)
                self.assertEqual(red["dice"][0][1], (energy - 16) // 2)
        self.compare("heck", "heck_decisive_thrust", energy=12, charge=1, burn=12, full=True)
        self.compare("heck", "heck_energy_analysis", charge=4, energy=12, full=True)

    def test_annolin_vortex_and_return(self):
        for vortex in (0, 1):
            with self.subTest(vortex=vortex):
                result = self.compare("annolin", "annolin_vortex_sword", vortex=vortex)
                self.assertEqual(result["enemy"].get("Vortex", 0), 0)
        self.assertIn("annolin_drifting_sword", self.compare("annolin", "annolin_drifting_sword")["hand"])
        self.compare("annolin", "annolin_breeze", oppose=True)
        self.compare("annolin", "annolin_burst")
        self.compare("annolin", "annolin_drifting_wind")

    def test_heck_regular_and_alternate_faces(self):
        self.compare("heck", "heck_burning_slash", charge=0)
        for skill in ("heck_burning_slash", "heck_flame_lunge", "heck_load"):
            with self.subTest(skill=skill):
                self.compare("heck", skill, energy=6, charge=2, oppose=True)
        self.compare("heck", "heck_load", energy=12, ammo=2, full=True)
        self.compare("heck", "heck_gunblade_salvo", energy=12, charge=3, burn=12, ammo=1, full=True)

    def test_heck_full_power_missing_card_preserves_the_failed_move_receipt(self):
        ids = ["heck_decisive_thrust", "heck_gunblade_salvo"]
        for suffix in ("", "_plscript"):
            for missing in (None, 0, 1):
                with self.subTest(suffix=suffix, missing=missing), redirect_stdout(io.StringIO()):
                    p, q = Player(1, "A"), Player(2, "B")
                    g = Game([p, q], rng=random.Random(31))
                    g.first_player = p
                    g.deploy_rosters([[self.pool["plan_b_heck"+suffix]],
                                      [dict(id="foe", name="foe", rank="NORMAL", max_hp=100, skills=[])]])
                    g.start_turn()
                    ctx, hero = g.context, p.characters[0]
                    if missing == 0:
                        ctx.eval_block([hero.skills[5], "hand", OpCode.MOVE_CARD])
                    if missing == 1:
                        ctx.eval_block([hero.skills[6], OpCode.DESTROY])
                    hero.add_status("Energy", 12)
                    moves = []
                    def record(vm):
                        moves.append((getattr(vm.event["card"], "id", None), vm.event["result"]))
                    ctx.register_entries(None, [dict(trigger="AFTER MOVE_CARD", operation=record)])
                    ctx.dispatch_pipeline("on_turn_start")
                    self.assertEqual(moves, [(None, False) if i == missing else (key, True)
                                             for i, key in enumerate(ids)])

    def test_partial_spend_and_delayed_haste(self):
        hammer = self.compare("heris", "heris_heavy_hammer", energy=1)
        self.assertNotIn("Energy", hammer["own"])
        cycle = self.compare("li_ling", "li_ling_cycle", oppose=True, charge=1)
        self.assertGreater(cycle["next"][0]["Haste"], 0)

    def test_speed_thresholds_and_energy_carry(self):
        for suffix in ("", "_plscript"):
            with self.subTest(suffix=suffix), redirect_stdout(io.StringIO()):
                p, q = Player(1, "A"), Player(2, "B")
                game = Game([p, q], rng=random.Random(17))
                game.first_player = p
                game.deploy_rosters([[self.pool["plan_b_li_ling" + suffix]],
                                     [self.pool["plan_b_heris" + suffix]]])
                game.start_turn()
                a = p.characters[0]
                with patch.object(game.rng, "randint", side_effect=lambda low, high: low) as roll:
                    for extra, high in ((3, 4), (1, 6), (4, 8), (4, 8)):
                        a.add_status("Energy", extra)
                        self.assertEqual(a.roll_speed(), 1)
                        roll.assert_called_with(1, high)
                    game.context.eval_block([a, "Energy", 7, OpCode.SPEND_STATUS])
                    self.assertNotIn("Concentration", a.statuses)
                    game.finish_turn()
                    game.start_turn()
                    game.context.eval_block([a, "Energy", 1, OpCode.SPEND_STATUS])
                    self.assertEqual(a.statuses["Concentration"], 1)
                    self.assertEqual(a.roll_speed(), 2)
                    roll.assert_called_with(2, 6)

    def test_route_to_next_duel_or_skip(self):
        for next_slot in (False, True):
            with self.subTest(next_slot=next_slot):
                result = self.compare("annolin", "annolin_drifting_sword", oppose=True, next_slot=next_slot)
                self.assertNotIn("DieLevelDown", result["enemy"])
                if next_slot:
                    self.assertEqual(result["second"][1]["DieLevelDown"], 1)
                self.assertEqual(result["hp"][1], 99)
