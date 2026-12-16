"""核对「林羽 Emyake」确认后的牌面，以及与「林羽」同场时的结算。"""
import unittest
from unittest.mock import patch

from battle_ui.match import BattleMatch
from displayer import Displayer
from loader import PACKS, load_characters_from_packs
from models.character import Character
from models.opcode import OpCode
from tests import test_emyake


WOUND = "Wound"
RESTRAINT = "WoundRestraint"
ATTACK = "PlumePursuit"
END = "EmyakePlumeFinale"
FOLDED = "EmyakeFoldedInscription"


class LinYuEmyakeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pool = {s["id"]: s for s in load_characters_from_packs()}

    def battle(self, spec_id="lin_yu_emyake", *, allies=()):
        # Reuse the same real duel and choice driver as the other printing.
        b = test_emyake.EmyakeTests()
        b.spec = self.pool[spec_id]
        b.setUp(allies=[self.pool[key] for key in allies])
        return b

    def test_pure_heart_keeps_the_free_response_after_regular_flashbacks(self):
        cases = (
            (4, ["normal", "counter", "free"], 1),
            (8, ["normal", "counter", "normal", "counter", "free"], 2),
            (13, ["normal", "free", "counter"], 2),
            (4, ["normal", None, "free", "counter"], 1),
            (4, ["free", "counter"], 1),
        )
        for spec_id in ("emyake_lin_yu", "lin_yu_emyake"):
            for marks, choices, paid in cases:
                with self.subTest(character=spec_id, marks=marks, choices=choices):
                    b = self.battle(spec_id)
                    b.status(b.actor, "Inscription", marks)
                    actions = iter(choices)
                    offered = []

                    def choose(prompt):
                        action = next(actions, "unexpected")
                        offered.append(action)
                        self.assertNotEqual(action, "unexpected")
                        if action in ("normal", "free"):
                            self.assertIn("额外", prompt.title)
                            self.assertTrue(b.actor.turn_state["纯粹之心迎击"])
                        else:
                            self.assertIn("消耗4铭刻", prompt.title)
                        return action

                    b.fight("纯粹之心", [-1] * 10, ignore_range=3, choose=choose)
                    self.assertEqual(offered, choices)
                    flashes = [e for k, e in b.events if k == "skill_used" and e["card"] == "闪回识破"]
                    self.assertEqual(len(flashes), paid + 1)
                    self.assertEqual(b.actor.turn_state["闪回识破次数"], paid)
                    self.assertEqual(b.actor.statuses.get("Inscription", 0), marks - 4 * paid)
                    self.assertFalse(b.actor.turn_state["纯粹之心迎击"])

    def test_pure_heart_requires_a_successful_insertion_and_expires_at_turn_end(self):
        for spec_id in ("emyake_lin_yu", "lin_yu_emyake"):
            with self.subTest(character=spec_id):
                b = self.battle(spec_id)
                b.status(b.actor, "Inscription", 0)
                with patch.object(b.game.pipeline, "insert_skill", return_value=False) as insert:
                    b.fight("纯粹之心", [-1] * 3, ignore_range=3, choose=lambda _: "free")
                    insert.assert_called_once()
                self.assertTrue(b.actor.turn_state["纯粹之心迎击"])
                self.assertFalse(any(k == "skill_used" and e["card"] == "闪回识破" for k, e in b.events))
                b.game.finish_turn()
                b.game.start_turn()
                self.assertFalse(b.actor.turn_state.get("纯粹之心迎击"))

    def test_both_printings_can_deploy_and_have_disjoint_cards(self):
        match = BattleMatch(["emyake_lin_yu", "lin_yu_emyake"], seed=37)
        old, new = (p.characters[0] for p in match.game.players)
        self.assertEqual((old.name, new.name), ("林羽", "林羽 Emyake"))
        self.assertTrue({c.id for c in old.skills}.isdisjoint(c.id for c in new.skills))
        self.assertEqual((new.max_hp, new.rank.name, new.statuses["Inscription"]), (12, "EMPOWERED_BOSS", 3))
        self.assertEqual(len(new.player.cardspace.draw.content) + len(new.player.cardspace.hand.content), 11)
        self.assertEqual([c.name for c in new.player.cardspace.out_of_combat.content], ["闪回识破"])

    def test_printed_passives_statuses_and_skill_faces_follow_the_source(self):
        printed = (PACKS / "printed" / "林羽 Emyake.txt").read_text(encoding="utf-8")
        lines = [s for s in printed.splitlines() if s]
        game = self.battle().game
        catalog = Displayer(game).catalog()
        hero = catalog["players"][0]["characters"][0]
        passives = []
        for passive in hero["passives"]:
            passives.extend([f"-{passive['name']}-", *passive["display_lines"]])
        self.assertEqual(passives, lines[lines.index("【被动技能】") + 1:lines.index("特殊技能 -闪回识破- 0费")])

        rules = []
        for key in (WOUND, "PlumeMomentum", ATTACK, "PlumeCounter", "PlumeBalance", END, "Inscription", FOLDED, "ShadowFold"):
            label = game.status_rules[key]["display_name"]
            if label.startswith("羽流·"):
                rules.append("-" + label.removesuffix("（Emyake）") + ("-" if key == "PlumeMomentum" else "-X"))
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

    def test_wounds_record_fractional_damage_and_round_once_at_burst(self):
        for stacks, attack, stored in ((4, 0, 0), (5, 0, 50), (8, 2, 100), (24, 3, 500)):
            with self.subTest(stacks=stacks, attack=attack):
                b = self.battle()
                b.status(b.actor, ATTACK, attack)
                b.status(b.enemy, WOUND, stacks)
                die = b.cards["流华幻影"].get_current_die(b.game)
                b.ctx.stack.extend([b.enemy, 5, "normal", "slash"])
                b.ctx.execute_op(OpCode.DAMAGE, damage_die=die)
                self.assertEqual(b.enemy.rule_state["裂伤存伤"], stored)
                b.status(b.enemy, WOUND, 25)
                self.assertEqual(b.enemy.hp, 95 - (stored + 99) // 100)
                self.assertNotIn(WOUND, b.enemy.statuses)
                self.assertEqual(b.enemy.rule_state["裂伤存伤"], 0)

    def test_both_printings_use_the_same_sixteen_wounds_for_flicker(self):
        for first, second in (("emyake_lin_yu", "lin_yu_emyake"), ("lin_yu_emyake", "emyake_lin_yu")):
            with self.subTest(first=first):
                b = self.battle(first, allies=[second])
                other = b.left.characters[1]
                flicker = next(c for c in other.skills if c.name == "铭刻闪动")
                self.assertTrue(b.game.place_in_duel(1, b.cards["折影交织"], 0))
                self.assertTrue(b.game.place_in_duel(1, flicker, 1))
                with patch.object(b.game.rng, "randint", side_effect=lambda low, high: low):
                    b.start_duel()
                self.assertEqual(b.enemy.statuses[WOUND], 16)
                self.assertEqual(b.enemy.rule_state["裂伤存伤"], 30)
                self.assertEqual([d.final_score for d in flicker.instantiated_dice], [4, 4])
                self.assertEqual(len(b.left.cardspace.hand.content), 2)
                self.assertEqual((b.actor.statuses["Inscription"], other.statuses["Inscription"]), (3, 5))

    def test_shared_wounds_use_each_attacker_stance_then_burst_only_once(self):
        b = self.battle(allies=["emyake_lin_yu"])
        old = b.left.characters[1]
        b.status(b.enemy, WOUND, 8)
        for source, layers, stored in ((b.actor, 2, 100), (old, 1, 175)):
            b.status(source, ATTACK, layers)
            card = next(c for c in source.skills if c.name == "流华幻影")
            b.ctx.stack.extend([b.enemy, 5, "normal", "slash"])
            b.ctx.execute_op(OpCode.DAMAGE, damage_die=card.get_current_die(b.game))
            self.assertEqual(b.enemy.rule_state["裂伤存伤"], stored)
        self.assertEqual((b.actor.statuses[ATTACK], old.statuses[ATTACK]), (2, 1))
        b.status(b.enemy, WOUND, 24)
        b.fight("刻刃护卫", choose=lambda _: "allow")
        bursts = [e["amount"] for k, e in b.events if k == "direct_damage" and e["source"] == "裂伤爆发"]
        self.assertEqual(bursts, [2])
        self.assertEqual((b.enemy.statuses[WOUND], b.enemy.rule_state["裂伤存伤"]), (1, 0))

    def test_restraint_limits_shared_wounds_and_spends_once_per_round(self):
        b = self.battle()
        b.status(b.enemy, RESTRAINT, 2)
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
                b.enemy.rule_state["裂伤存伤"] = 120
                b.status(b.enemy, "FatalStagger", 1)
                b.fight("刻刃护卫", choose=lambda _: choice)
                segments = [(e["source"], e["amount"]) for k, e in b.events if k == "direct_damage"]
                self.assertEqual(segments, [("裂伤爆发", 2), (b.actor.name, damage)])
                self.assertEqual(b.enemy.statuses.get("FatalStagger", 0), left)

    def test_storm_is_usable_without_marks_and_enhances_the_next_shared_burst(self):
        for marks, choice, enhanced in ((2, "pay", False), (3, None, False), (3, "pay", True),
                                        (12, None, False), (13, None, True)):
            with self.subTest(marks=marks, choice=choice):
                b = self.battle()
                other = Character(dict(id="second", name="队友", rank="NORMAL", max_hp=100, skills=[]), b.right)
                b.right.characters.append(other)
                b.status(b.actor, "Inscription", marks)
                with patch.object(b.game.rng, "randint", return_value=3):
                    storm = b.fight("刻刃风暴", choose=lambda _: choice)
                self.assertEqual(b.actor.statuses.get("Inscription", 0), marks - (3 if enhanced else 0))
                self.assertEqual([d.roll_max for d in storm.instantiated_dice], [8, 8, 16] if enhanced else [6, 6, 12])
                self.assertEqual([d.final_score for d in storm.instantiated_dice], [11, 11, 8] if enhanced else [9, 9, 6])
                for target in (b.enemy, other):
                    self.assertEqual(target.hp, 97 if enhanced else 99)
                    self.assertNotIn(RESTRAINT, target.statuses)
                    self.assertNotIn(WOUND, target.statuses)
                    self.assertEqual(target.rule_state.get("裂伤爆发增幅", 0), 2 if enhanced else 0)
                    target.rule_state["裂伤存伤"] = 300
                    b.status(target, WOUND, 25)
                    self.assertEqual(target.hp, 93 if enhanced else 96)
                    self.assertEqual(target.rule_state["裂伤爆发增幅"], 0)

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
                self.assertNotIn("PlumeFinale", b.actor.statuses)
                if occupied:
                    self.assertEqual(later.state, later.state.NEGATED)

    def test_flicker_reads_the_targets_wound_stacks(self):
        for wounds, bonus, draws in ((7, 0, 1), (8, 1, 1), (15, 1, 1), (16, 2, 2), (24, 3, 2)):
            with self.subTest(wounds=wounds):
                b = self.battle()
                b.status(b.enemy, WOUND, wounds)
                hand = len(b.left.cardspace.hand.content)
                with patch.object(b.game.rng, "randint", return_value=2):
                    card = b.fight("铭刻闪动")
                self.assertEqual([d.final_score for d in card.instantiated_dice], [3 + bonus] * 2)
                self.assertEqual(len(b.left.cardspace.hand.content) - hand, draws)
                self.assertEqual((b.actor.shield, b.actor.statuses["Inscription"], b.enemy.statuses["Weakness"]), (2, 5, 1))

    def test_guard_checks_wounds_after_each_slash(self):
        for wounds, shield, damage in ((5, 0, 0), (6, 1, 0), (10, 2, 1), (22, 2, 2)):
            for choice, paid in ((None, 0), ("pay", 1)):
                with self.subTest(wounds=wounds, choice=choice):
                    b = self.battle()
                    b.status(b.enemy, WOUND, wounds)
                    b.fight("刻刃护卫", choose=lambda _: choice)
                    self.assertEqual((b.enemy.hp, b.actor.shield), (100 - damage - paid, shield))
                    self.assertEqual((b.enemy.statuses[WOUND], b.actor.statuses["Inscription"]), (wounds + 2, 3 - paid))

    def test_first_slash_overflow_feeds_folded_credit(self):
        b = self.battle()
        b.status(b.actor, ATTACK, 3)
        b.status(b.actor, "PlumeMomentum", 2)
        b.fight("虚空障壁", [-1] * 4)
        self.assertNotIn("PlumeMomentum", b.actor.statuses)
        self.assertEqual((b.actor.statuses[ATTACK], b.actor.statuses[END], b.actor.statuses["Strength"]), (3, 1, 1))
        b.game.finish_turn()
        b.game.start_turn()
        b.ctx.dispatch_pipeline("on_turn_start")
        self.assertEqual(b.actor.statuses[FOLDED], 1)
        b.ctx.eval_block([b.actor, "Inscription", 1, OpCode.SPEND_STATUS])
        self.assertEqual(b.actor.turn_state["折影额度（Emyake）"], 0)
        self.assertNotIn("FoldedInscription", b.actor.statuses)

    def test_first_slash_uses_the_result_only_while_it_is_still_a_slash(self):
        cases = (
            ([-1] * 4, "win", ATTACK),
            ([100] * 4, "lose", "PlumeCounter"),
            ([4] * 4, "draw", "PlumeBalance"),
            ([-1], "skip", "PlumeBalance"),
        )
        for spec_id in ("emyake_lin_yu", "lin_yu_emyake"):
            for level in (2, 3):
                for scores, result, stance in cases:
                    with self.subTest(character=spec_id, level=level, result=result):
                        b = self.battle(spec_id)
                        b.status(b.actor, "PlumeMomentum", 2)
                        with patch.object(b.game.rng, "randint", return_value=1):
                            card = b.fight("虚空障壁", scores, range_level=level)
                        slash = card.instantiated_dice[3]
                        self.assertEqual(slash.clash_result, result)
                        self.assertEqual(slash.win_branch_skipped, result == "win")
                        blank = level == 3 or result == "skip"
                        self.assertEqual(slash.type, "blank" if blank else "slash")
                        self.assertEqual(slash.landed_hits, 0)
                        self.assertNotIn(WOUND, b.enemy.statuses)
                        for status in (ATTACK, "PlumeCounter", "PlumeBalance"):
                            self.assertEqual(b.actor.statuses.get(status, 0), int(not blank and status == stance))
                        self.assertEqual(b.actor.statuses.get("Strength", 0), int(not blank and result == "win"))
                        self.assertEqual(len(b.left.cardspace.hand.content), int(not blank and result == "lose"))
                        self.assertEqual(b.actor.shield, int(not blank and stance == "PlumeBalance"))
                        self.assertEqual(b.actor.statuses.get("PlumeMomentum", 0), 2 if blank else 0)
                        self.assertEqual([e["amount"] for k, e in b.events
                                          if k == "status_spent" and e["name"] == "PlumeMomentum"], [] if blank else [2])

    def test_first_slash_settles_before_opposing_loss_effects_and_only_once(self):
        for spec_id in ("emyake_lin_yu", "lin_yu_emyake"):
            with self.subTest(character=spec_id):
                b = self.battle(spec_id)
                b.game.first_player = b.right
                b.status(b.actor, "PlumeMomentum", 3)
                seen = []
                b.ctx.register_entries(b.enemy, [dict(
                    trigger="on_clash_lose", subject="source",
                    operation=lambda ctx: seen.append(b.actor.statuses.get(ATTACK, 0)))])
                card = b.fight("羽流剑反", [100] * 3, range_level=2)
                self.assertTrue(all(d.win_branch_skipped for d in card.instantiated_dice))
                self.assertEqual(seen, [1, 1, 1])
                self.assertEqual((b.actor.statuses[ATTACK], b.actor.statuses["Strength"]), (1, 2))
                self.assertNotIn("PlumeMomentum", b.actor.statuses)
                self.assertEqual(b.enemy.hp, 100)

    def test_extreme_range_blanks_riposte_but_not_a_slash_ignoring_range(self):
        for spec_id in ("emyake_lin_yu", "lin_yu_emyake"):
            for name, scores, blank in (("羽流剑反", [100] * 3, True), ("流华幻影", [-1] * 3, False)):
                with self.subTest(character=spec_id, card=name):
                    b = self.battle(spec_id)
                    b.status(b.actor, "PlumeMomentum", 3)
                    card = b.fight(name, scores, range_level=3)
                    first = card.instantiated_dice[0]
                    self.assertEqual(first.clash_result, "win")
                    self.assertEqual(first.type, "blank" if blank else "slash")
                    self.assertEqual(b.actor.statuses.get("PlumeMomentum", 0), 3 if blank else 0)
                    self.assertEqual(b.actor.statuses.get(ATTACK, 0), 0 if blank else 1)
                    self.assertEqual(b.actor.statuses.get("Strength", 0), 0 if blank else 2)
                    self.assertEqual(bool(card.use_state.get("羽流已结算")), not blank)

    def test_blanking_after_dice_use_prevents_the_stance_at_verdict(self):
        for spec_id in ("emyake_lin_yu", "lin_yu_emyake"):
            with self.subTest(character=spec_id):
                b = self.battle(spec_id)
                b.status(b.actor, "PlumeMomentum", 2)
                b.ctx.register_entries(b.actor, [dict(
                    trigger="on_dice_use", subject="source",
                    when=[dict(left="$event.die.type", op="eq", right="slash")],
                    operation={"op": "program", "code": ["$event.die", "BLANK_DIE"]})])
                card = b.fight("虚空障壁", [-1] * 4)
                self.assertEqual(card.instantiated_dice[3].type, "blank")
                self.assertEqual(b.actor.statuses.get("PlumeMomentum"), 2)
                self.assertNotIn(ATTACK, b.actor.statuses)
                self.assertNotIn("羽流已结算", card.use_state)

    def test_high_authority_cannot_suppress_the_first_slash_or_its_rewards(self):
        for spec_id in ("emyake_lin_yu", "lin_yu_emyake"):
            for matched in (True, False):
                with self.subTest(character=spec_id, matched=matched):
                    b = self.battle(spec_id)
                    b.game.first_player = b.right
                    b.status(b.actor, "PlumeMomentum", 2 if matched else 1)
                    b.ctx.register_entries(b.enemy, [
                        dict(trigger="BEFORE ENTRY", subject="any", authority="high",
                             when=[dict(left="$event.entry_trigger", op="eq", right=trigger)],
                             operation={"op": "cancel"})
                        for trigger in ("on_skill_use", "before_dice_use", "on_clash_result_recorded",
                                        "羽流首斩结算", "羽流首斩结算（Emyake）")
                    ])
                    b.ctx.register_entries(b.enemy, [
                        dict(trigger="BEFORE STATUS", subject="any", authority="high",
                             when=[dict(left="$event.status", op="eq", right=status)],
                             operation={"op": "cancel"}) for status in (ATTACK, "Strength")
                    ])
                    b.fight("虚空障壁", [-1] * 4)
                    self.assertEqual(b.actor.statuses.get(ATTACK, 0), int(matched))
                    self.assertEqual(b.actor.statuses.get("Strength", 0), int(matched))
                    self.assertEqual(b.actor.statuses.get("PlumeMomentum", 0), 0 if matched else 1)

    def test_skipping_the_first_slash_awards_balance_without_transferring_to_the_next(self):
        for spec_id in ("emyake_lin_yu", "lin_yu_emyake"):
            with self.subTest(character=spec_id):
                b = self.battle(spec_id)
                b.status(b.actor, "PlumeMomentum", 1)
                foe = b.opposition([0, -1, -1], ignore_range=3)
                foe.dice[0] = {"type": "skip", "entries": []}
                card = b.cards["刻刃护卫"]
                self.assertTrue(b.game.place_in_duel(1, card, 0))
                self.assertTrue(b.game.place_in_duel(2, foe, 0))
                b.start_duel()
                self.assertEqual([d.clash_result for d in card.instantiated_dice], ["skip", "win", "win"])
                self.assertEqual((b.actor.statuses["PlumeBalance"], b.actor.shield), (1, 1))
                self.assertNotIn(ATTACK, b.actor.statuses)
                self.assertNotIn("PlumeMomentum", b.actor.statuses)

    def test_marks_are_spent_before_checking_the_eight_mark_wound_bonus(self):
        for spec_id in ("emyake_lin_yu", "lin_yu_emyake"):
            for choice in ("pay", None):
                with self.subTest(character=spec_id, choice=choice):
                    b = self.battle(spec_id)
                    b.status(b.enemy, WOUND, 1)
                    b.status(b.actor, "Inscription", 8)
                    b.status(b.actor, END if spec_id == "lin_yu_emyake" else "PlumeFinale", 1)
                    b.fight("折影交织", choose=lambda _: choice)
                    stacks = [e["total"] for k, e in b.events if k == "status_changed" and e["name"] == WOUND]
                    self.assertEqual(stacks, [1, 6, 11, 14, 17, 23 if choice else 24])
                    self.assertEqual(b.actor.statuses["Inscription"], 5 if choice else 8)
                    self.assertEqual(b.enemy.statuses.get(WOUND, 0), 23 if choice else 0)
                    self.assertEqual(b.enemy.rule_state["裂伤存伤"], 150 if choice else 0)
                    bursts = [e["amount"] for k, e in b.events if k == "direct_damage" and e["source"] == "裂伤爆发"]
                    self.assertEqual(bursts, [] if choice else [1])
                    self.assertEqual(b.enemy.hp, 91 if choice else 92)

                    b = self.battle(spec_id)
                    b.actor.hp = 9
                    b.status(b.actor, "Inscription", 8)
                    b.fight("虚空障壁", choose=lambda _: choice)
                    self.assertEqual((b.actor.hp, b.actor.statuses["Inscription"]), (10, 7 if choice else 8))
                    self.assertEqual((b.enemy.hp, b.enemy.statuses[WOUND]), (99, 2) if choice else (100, 3))

    def test_weave_replacement_and_super_piercing_burst(self):
        b = self.battle()
        b.fight("折影交织", [-1, -1], range_level=1)
        self.assertEqual((b.enemy.hp, b.enemy.statuses[WOUND], b.left.turn_cost_adjustment), (97, 2, 3))
        self.assertIn(b.cards["折影交织"], b.left.cardspace.hand.content)
        self.assertEqual([e["card"] for k, e in b.events if k == "skill_used"].count("闪回识破"), 1)
        b = self.battle()
        b.status(b.enemy, WOUND, 23)
        b.fight("折影交织")
        self.assertEqual([e["grade"] for k, e in b.events
                          if k == "direct_damage" and e.get("source") == "裂伤爆发"], ["concept"])
        self.assertNotIn(WOUND, b.enemy.statuses)
        self.assertEqual(b.enemy.rule_state["裂伤存伤"], 0)
