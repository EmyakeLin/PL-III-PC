"""核对「林羽 Emyake」确认后的牌面，以及与「林羽」同场时的结算。"""
import unittest
from unittest.mock import patch

from battle_ui.match import BattleMatch
from displayer import Displayer
from loader import PACKS, load_characters_from_packs
from models.character import Character
from models.opcode import OpCode
from tests import test_emyake


WOUND = "裂伤（Emyake）"
RESTRAINT = "裂伤拘束（Emyake）"
ATTACK = "羽流·延攻（Emyake）"
END = "羽流·终（Emyake）"
FOLDED = "折影化铭刻（Emyake）"


class LinYuEmyakeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pool = {s["id"]: s for s in load_characters_from_packs()}

    def battle(self):
        # Reuse the same real duel and choice driver as the other printing.
        b = test_emyake.EmyakeTests()
        b.spec = self.pool["lin_yu_emyake"]
        b.setUp()
        return b

    def test_both_printings_can_deploy_and_have_disjoint_cards(self):
        match = BattleMatch(["emyake_lin_yu", "lin_yu_emyake"], seed=37)
        old, new = (p.characters[0] for p in match.game.players)
        self.assertEqual((old.name, new.name), ("林羽", "林羽 Emyake"))
        self.assertTrue({c.id for c in old.skills}.isdisjoint(c.id for c in new.skills))
        self.assertEqual((new.max_hp, new.rank.name, new.statuses["铭刻"]), (12, "EMPOWERED_BOSS", 3))
        self.assertEqual(len(new.player.cardspace.draw.content) + len(new.player.cardspace.hand.content), 11)
        self.assertEqual([c.name for c in new.player.cardspace.out_of_combat.content], ["闪回识破"])

    def test_printed_passives_statuses_and_skill_faces_follow_the_source(self):
        printed = (PACKS / "printed" / "林羽 Emyake.txt").read_text(encoding="utf-8")
        lines = [s for s in printed.splitlines() if s]
        catalog = Displayer(self.battle().game).catalog()
        hero = catalog["players"][0]["characters"][0]
        passives = []
        for passive in hero["passives"]:
            passives.extend([f"-{passive['name']}-", *passive["display_lines"]])
        self.assertEqual(passives, lines[lines.index("【被动技能】") + 1:lines.index("特殊技能 -闪回识破- 0费")])

        rules = []
        for key in (WOUND, "羽流·势", ATTACK, "羽流·反制", "羽流·制衡", END, "铭刻", FOLDED, "折影"):
            if key.startswith("羽流·"):
                rules.append("-" + key.removesuffix("（Emyake）") + ("-" if key == "羽流·势" else "-X"))
            description, = catalog["statuses"][key]
            rules.extend(description.splitlines())
        self.assertEqual(rules, lines[lines.index("【状态效果声明】") + 1:lines.index("【技能组】")])

        cards = []
        for card in hero["skills"]:
            prefix = "特殊技能 " if card["starts_out_of_combat"] else ""
            cards.append(f"{prefix}-{card['name']}- {card['cost']}费")
            cards.extend(s for s in card["entries"] if not s.startswith("*"))
            cards.extend(d["printed_text"] for d in card["dice"])
            cards.extend(s for s in card["entries"] if s.startswith("*"))
        special = lines[lines.index("特殊技能 -闪回识破- 0费"):lines.index("【状态效果声明】")]
        self.assertEqual(cards, special + lines[lines.index("【技能组】") + 1:])

    def test_wounds_record_fractional_damage_and_burst_independently(self):
        for stacks, attack, stored in ((4, 0, 0), (5, 0, 50), (8, 2, 100), (24, 3, 500)):
            with self.subTest(stacks=stacks, attack=attack):
                b = self.battle()
                b.status(b.actor, ATTACK, attack)
                b.status(b.enemy, WOUND, stacks)
                b.status(b.enemy, "裂伤", 8)
                die = b.cards["流华幻影"].get_current_die(b.game)
                b.ctx.stack.extend([b.enemy, 5, "normal", "slash"])
                b.ctx.execute_op(OpCode.DAMAGE, damage_die=die)
                self.assertEqual(b.enemy.rule_state["裂伤存伤（Emyake）"], stored)
                self.assertEqual(b.enemy.rule_state["裂伤存伤"], 50)
                b.status(b.enemy, WOUND, 25)
                self.assertEqual(b.enemy.hp, 95 - (stored + 99) // 100)
                self.assertNotIn(WOUND, b.enemy.statuses)
                self.assertEqual(b.enemy.rule_state["裂伤存伤（Emyake）"], 0)
                self.assertEqual((b.enemy.statuses["裂伤"], b.enemy.rule_state["裂伤存伤"]), (8, 50))

    def test_restraint_limits_only_the_matching_wound_and_spends_once_per_round(self):
        b = self.battle()
        b.status(b.enemy, RESTRAINT, 2)
        b.status(b.enemy, "裂伤", 25)
        self.assertNotIn("裂伤", b.enemy.statuses)
        self.assertEqual(b.enemy.statuses[RESTRAINT], 2)
        for _ in range(2):
            b.status(b.enemy, WOUND, 25)
            self.assertEqual((b.enemy.statuses[WOUND], b.enemy.statuses[RESTRAINT]), (24, 1))
        b.enemy.begin_dice_round()
        b.status(b.enemy, WOUND, 25)
        self.assertNotIn(RESTRAINT, b.enemy.statuses)
        self.assertEqual(b.enemy.statuses[WOUND], 24)

    def test_status_burst_does_not_spend_the_next_dice_multiplier(self):
        for choice, damage, left in ((None, 0, 1), ("pay", 2, 0)):
            with self.subTest(choice=choice):
                b = self.battle()
                b.status(b.enemy, WOUND, 24)
                b.enemy.rule_state["裂伤存伤（Emyake）"] = 120
                b.status(b.enemy, "致命失衡", 1)
                b.fight("刻刃护卫", choose=lambda _: choice)
                segments = [(e["source"], e["amount"]) for k, e in b.events if k == "direct_damage"]
                self.assertEqual(segments, [("裂伤爆发", 2), (b.actor.name, damage)])
                self.assertEqual(b.enemy.statuses.get("致命失衡", 0), left)

    def test_storm_is_usable_without_marks_and_enhances_only_its_own_wound(self):
        for marks, choice, enhanced in ((2, "pay", False), (3, None, False), (3, "pay", True),
                                        (12, None, False), (13, None, True)):
            with self.subTest(marks=marks, choice=choice):
                b = self.battle()
                other = Character(dict(id="second", name="队友", rank="NORMAL", max_hp=100, skills=[]), b.right)
                b.right.characters.append(other)
                b.status(b.actor, "铭刻", marks)
                with patch.object(b.game.rng, "randint", return_value=3):
                    storm = b.fight("刻刃风暴", choose=lambda _: choice)
                self.assertEqual(b.actor.statuses.get("铭刻", 0), marks - (3 if enhanced else 0))
                self.assertEqual([d.roll_max for d in storm.instantiated_dice], [8, 8, 16] if enhanced else [6, 6, 12])
                self.assertEqual([d.final_score for d in storm.instantiated_dice], [11, 11, 8] if enhanced else [9, 9, 6])
                for target in (b.enemy, other):
                    self.assertEqual(target.hp, 97 if enhanced else 99)
                    self.assertNotIn(RESTRAINT, target.statuses)
                    self.assertNotIn(WOUND, target.statuses)
                    self.assertNotIn("裂伤爆发增幅", target.rule_state)
                    target.rule_state["裂伤存伤（Emyake）"] = 300
                    b.status(target, WOUND, 25)
                    self.assertEqual(target.hp, 93 if enhanced else 96)
                    self.assertEqual(target.rule_state["裂伤爆发增幅（Emyake）"], 0)

    def test_storm_quarters_once_and_rewards_only_a_successful_negation(self):
        for occupied in (False, True):
            with self.subTest(occupied=occupied):
                b = self.battle()
                next_card = b.opposition([15])
                later = b.opposition([15])
                b.game.place_in_duel(1, b.cards["刻刃风暴"], 0)
                b.game.place_in_duel(2, next_card, 1)
                if occupied:
                    b.game.place_in_duel(2, later, 2)
                b.start_duel()
                self.assertEqual(next_card.instantiated_dice[0].final_score, 3)
                self.assertEqual(b.actor.statuses.get(END, 0), int(occupied))
                self.assertNotIn("羽流·终", b.actor.statuses)
                if occupied:
                    self.assertEqual(later.state, later.state.NEGATED)

    def test_flicker_reads_only_its_own_wound_stacks(self):
        for wounds, bonus, draws in ((7, 0, 1), (8, 1, 1), (15, 1, 1), (16, 2, 2), (24, 3, 2)):
            with self.subTest(wounds=wounds):
                b = self.battle()
                b.status(b.enemy, "裂伤", 24 - wounds)
                b.status(b.enemy, WOUND, wounds)
                hand = len(b.left.cardspace.hand.content)
                with patch.object(b.game.rng, "randint", return_value=2):
                    card = b.fight("铭刻闪动")
                self.assertEqual([d.final_score for d in card.instantiated_dice], [3 + bonus] * 2)
                self.assertEqual(len(b.left.cardspace.hand.content) - hand, draws)
                self.assertEqual((b.actor.shield, b.actor.statuses["铭刻"], b.enemy.statuses["虚弱"]), (2, 5, 1))

    def test_guard_checks_wounds_after_each_slash(self):
        for wounds, shield, damage in ((5, 0, 0), (6, 1, 0), (10, 2, 1), (22, 2, 2)):
            for choice, paid in ((None, 0), ("pay", 1)):
                with self.subTest(wounds=wounds, choice=choice):
                    b = self.battle()
                    b.status(b.enemy, WOUND, wounds)
                    b.fight("刻刃护卫", choose=lambda _: choice)
                    self.assertEqual((b.enemy.hp, b.actor.shield), (100 - damage - paid, shield))
                    self.assertEqual((b.enemy.statuses[WOUND], b.actor.statuses["铭刻"]), (wounds + 2, 3 - paid))

    def test_first_slash_overflow_feeds_folded_credit(self):
        b = self.battle()
        b.status(b.actor, ATTACK, 3)
        b.status(b.actor, "羽流·势", 2)
        b.fight("虚空障壁", [-1] * 4)
        self.assertNotIn("羽流·势", b.actor.statuses)
        self.assertEqual((b.actor.statuses[ATTACK], b.actor.statuses[END], b.actor.statuses["强壮"]), (3, 1, 1))
        b.game.finish_turn()
        b.game.start_turn()
        b.ctx.dispatch_pipeline("on_turn_start")
        self.assertEqual(b.actor.statuses[FOLDED], 1)
        b.ctx.eval_block([b.actor, "铭刻", 1, OpCode.SPEND_STATUS])
        self.assertEqual(b.actor.turn_state["折影额度（Emyake）"], 0)
        self.assertNotIn("折影化铭刻", b.actor.statuses)

    def test_weave_replacement_and_burst_only_use_the_new_skills_and_wounds(self):
        b = self.battle()
        b.fight("折影交织", [-1, -1], range_level=1)
        self.assertEqual((b.enemy.hp, b.enemy.statuses[WOUND], b.left.turn_cost_adjustment), (97, 2, 3))
        self.assertIn(b.cards["折影交织"], b.left.cardspace.hand.content)
        self.assertEqual([e["card"] for k, e in b.events if k == "skill_used"].count("闪回识破"), 1)
        b = self.battle()
        b.status(b.enemy, WOUND, 23)
        b.status(b.enemy, "裂伤", 24)
        b.fight("折影交织")
        self.assertEqual([e["grade"] for k, e in b.events
                          if k == "direct_damage" and e.get("source") == "裂伤爆发"], ["concept"])
        self.assertNotIn(WOUND, b.enemy.statuses)
        self.assertEqual(b.enemy.statuses["裂伤"], 24)
