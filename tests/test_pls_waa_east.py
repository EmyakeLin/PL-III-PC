"""Compare WAA printings through roster deployment, combat and the following turn."""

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
from models.observations import memory_key
from player.player import Player


class WaaEastPlscriptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.roster = {s["id"]: s for s in load_with_printings()}

    def setUp(self):
        quiet = redirect_stdout(io.StringIO())
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)

    def team(self, *ids):
        left, right = Player(1, "WAA"), Player(2, "陪练方")
        game = Game([left, right], rng=random.Random(17))
        game.first_player = left
        game.deploy_rosters([[self.roster["waa_" + key] for key in ids],
                             [dict(id="dummy", name="陪练", rank="NORMAL", max_hp=60, skills=[])]])
        game.start_turn()
        return game, left, right.characters[0]

    def test_printed_entries(self):
        folder = Path(__file__).resolve().parents[1] / "_packs"
        original, translated = [json.loads(((folder.with_name("_packs_legacy") if suffix else folder) / f"waa_east_four{suffix}.json").read_text("utf-8"))
                                for suffix in ("", "_plscript")]
        self.assertEqual(set(translated), {"faction", "faction_passives", "characters"})
        self.assertEqual(original["faction"], translated["faction"])
        self.assertEqual(len(translated["characters"]), 3)

        def groups(actor):
            yield from actor["passive_skills"]
            for skill in actor["skills"]:
                yield skill
                yield from skill["dice"]

        for old, new, expected in zip(original["characters"], translated["characters"],
                                      [(9, 2, 5), (15, 0, 3), (16, 3, 4)], strict=True):
            old["rules_id"] = old["id"]
            old["id"] += "_plscript"
            old["name"] += " plscript"
            scripts = native = printed = 0
            for before, after in zip(groups(old), groups(new), strict=True):
                for a, b in zip(before["entries"], after["entries"], strict=True):
                    if isinstance(a, str):
                        printed += 1
                    elif "plscript" in b["operation"]:
                        scripts += 1
                        line = b["operation"]["plscript"]
                        self.assertTrue(line.isascii() and len(line.splitlines()) == 1)
                        a["operation"] = b["operation"]
                    else:
                        native += 1
            self.assertEqual((scripts, native, printed), expected)
            self.assertEqual(old, new)

    def test_mixed_faction_representative(self):
        for roster in (("lake_plscript", "grolina_plscript", "erkes_plscript"),
                       ("lake_plscript", "grolina"), ("grolina", "lake_plscript")):
            with self.subTest(roster=roster):
                _, team, enemy = self.team(*roster)
                for draw, expected in ((2, 0), (1, 1), (1, 1)):
                    team.draw_card(draw)
                    self.assertEqual([c.statuses.get("Charge", 0) for c in team.characters],
                                     [expected] * len(roster))
                self.assertNotIn("Charge", enemy.statuses)

    def play(self, suffix, who, skill, *, charge=0, pure=0, sealed=False, slot=0,
             speed=3, opposing=0, injured=False, loss=False):
        companion = "grolina" if who == "lake" else "lake"
        game, team, enemy = self.team(who + suffix, companion + suffix)
        actor, ally = team.characters
        team.speed, enemy.player.speed = speed, 3
        if injured:
            actor.hp -= 2
        if loss:
            game.record_clash_result(actor, "lose")
        for name, amount in (("Charge", charge), ("PureEnergy", pure), ("EnergySeal", int(sealed))):
            if amount:
                actor.add_status(name, amount)
        card = actor.skills[skill]
        self.assertTrue(game.place_in_duel(team.side, card, slot))
        if opposing:
            dice = [dict(type="slash", level=1, base_value=-10, entries=[]) for _ in range(opposing)]
            other = Card(enemy.player, dict(id="test", name="对练", cost=0, dice=dice), enemy)
            enemy.skills.append(other)
            self.assertTrue(game.place_in_duel(enemy.player.side, other, slot))
        game.reveal_cards()
        game.pipeline.start_duel_combat()
        with patch.object(game.rng, "randint", return_value=1):
            for _ in range(800):
                if not game.pipeline.in_duel_phase:
                    break
                game.next_step()
        self.assertFalse(game.pipeline.in_duel_phase)
        self.assertIn(card, game.used_cards)

        def snapshot():
            return [(c.hp, dict(c.statuses), c.max_duels) for c in (actor, ally, enemy)]

        state = card.use_state
        outcome = dict(before=snapshot(), final=card.final_bonus, level=card.level_bonus,
                       dice=[(d.position, d.roll_max, d.final_bonus) for d in card.instantiated_dice],
                       hand=len(team.cardspace.hand.content),
                       spent=state.get(memory_key("Val-SpentCharge", None) if suffix else "spent_charge", 0),
                       repeats=state.get(memory_key("Val-BurstRepeats", None) if suffix else "burst_repeats", 0))
        game.finish_turn()
        game.context.dispatch_pipeline("on_turn_end")
        game.start_turn()
        return dict(outcome, after=snapshot(), cost=team.max_cost)

    def compare(self, who, skill, **kw):
        old = self.play("", who, skill, **kw)
        new = self.play("_plscript", who, skill, **kw)
        self.assertEqual(new, old)
        return new

    def test_lake(self):
        for injury in (False, True):
            result = self.compare("lake", 0, opposing=2, injured=injury)
            self.assertEqual((result["hand"], result["before"][0][0]), (0, 5) if injury else (1, 6))
        self.compare("lake", 1, opposing=1)
        for charge in (0, 1, 4, 5, 9, 10, 16):
            with self.subTest(charge=charge):
                result = self.compare("lake", 2, slot=1, charge=charge)
                self.assertEqual((result["final"], result["level"]), (min(charge // 2, 5), min(charge // 5, 2)))
                self.assertEqual(result["after"][1][1]["Charge"], 2)
                self.assertEqual(result["after"][2][1]["Weakness"], 1)

    def test_lake_deferred_effects_survive_source_and_recheck_allies(self):
        for suffix in ("", "_plscript"):
            game, team, enemy = self.team("lake" + suffix, "grolina" + suffix, "erkes" + suffix)
            lake, ally, retired = team.characters
            card = lake.skills[2]
            for _ in range(2):
                die = card.get_current_die(game)
                game.context.dispatch_pipeline("on_dice_hit", source=lake, target=enemy,
                                               card=card, die=die, side=team.side)
                card.advance_die()
            lake.is_alive = retired.is_alive = False
            game.context.dispatch_pipeline("on_turn_prepared")
            self.assertNotIn("Weakness", enemy.statuses)
            self.assertNotIn("Charge", ally.statuses)
            game.turn_number += 1
            for _ in range(2):
                game.context.dispatch_pipeline("on_turn_prepared")
            self.assertEqual(enemy.statuses.get("Weakness"), 1)
            self.assertEqual(ally.statuses.get("Charge"), 2)
            self.assertNotIn("Charge", retired.statuses)
            self.assertNotIn("Charge", lake.statuses)

    def test_grolina(self):
        for loss in (False, True):
            result = self.compare("grolina", 0, slot=1, loss=loss)
            self.assertEqual(result["level"], int(not loss))
        for speed in (3, 3.5):
            result = self.compare("grolina", 1, opposing=1, charge=3, speed=speed)
            self.assertEqual(result["final"], int(speed > 3))
            self.assertEqual(result["after"][2][1], {"Bind": 1, "Weakness": 1})
        for charge in (4, 5, 11, 12, 15, 16):
            result = self.compare("grolina", 2, charge=charge)
            self.assertEqual(result["before"][2][0], 56 if charge >= 16 else 58)
        self.compare("grolina", 2, charge=16, sealed=True)

    def test_erkes_bonus_excludes_self_and_status_damage(self):
        for suffix in ("", "_plscript"):
            game, team, enemy = self.team("erkes" + suffix)
            actor, = team.characters
            actor.add_status("PureEnergy", 3)
            game.context.deal_damage(actor, enemy, 1)
            game.context.deal_damage(actor, actor, 1)
            self.assertEqual((enemy.hp, actor.hp), (58, 8))

            # The same source and target, this time with an entry owned by a status.
            game.status_entries["Charge"] = [dict(trigger="on_spark", operation="引燃")]
            actor.add_status("PureEnergy", -1)
            actor.add_status("Charge", 1)
            actor.add_status("PureEnergy", 1)
            enemy.add_status("Burn", 8)
            game.context.dispatch_pipeline("on_spark", source=actor, target=enemy)
            self.assertEqual(enemy.hp, 56)

    def test_erkes(self):
        self.compare("erkes", 0, charge=8, pure=2, opposing=2)
        for charge in (4, 5):
            result = self.compare("erkes", 1, charge=charge, pure=3, opposing=1)
            self.assertEqual(result["final"], 2 if charge == 5 else 0)
        for charge, pure, repeats in ((7, 2, 0), (8, 5, 3), (9, 3, 1)):
            result = self.compare("erkes", 2, charge=charge, pure=pure)
            self.assertEqual((result["spent"], result["repeats"]), (charge, repeats))
            self.assertEqual(len(result["dice"]), 3 + repeats)
