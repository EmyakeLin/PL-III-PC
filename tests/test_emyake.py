"""Exercise Emyake's printed programs on physical cards and actual combat rounds."""
import random
import unittest
from unittest.mock import patch

from battle_mcp.challenges import CHALLENGES
from battle_ui.match import BattleMatch
from displayer import Displayer
from entry.entry import Entry
from game import Game
from loader import load_characters_from_packs
from models.card import Card
from models.character import Character
from models.opcode import OpCode
from player.player import Player


class EmyakeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = next(s for s in load_characters_from_packs() if s["id"] == "emyake_lin_yu")

    def setUp(self, *, allies=()):
        self.left, self.right = Player(1, "林羽方"), Player(2, "陪练方")
        self.game = Game([self.left, self.right], rng=random.Random(151))
        self.game.status_rules.update({key: {} for key in ('RestoreEntry', 'PracticeUse', 'ExternalEffect', 'HitMarker', 'ClashReward')})
        self.game.first_player = self.left
        dummy = dict(id="dummy", name="陪练", rank="NORMAL", max_hp=100, skills=[])
        self.game.deploy_rosters([[self.spec, *allies], [dummy]])
        self.actor, self.enemy = self.left.characters[0], self.right.characters[0]
        self.ctx = self.game.context
        self.game.start_turn()
        self.cards = {c.name: c for c in self.actor.skills}
        self.events = []
        self.ctx.record = lambda event, **data: self.events.append((event, data))

    def status(self, holder, name, balance):
        change = balance - holder.statuses.get(name, 0)
        if change:
            self.ctx.eval_block([holder, name, change, OpCode.STATUS])

    def opposition(self, scores, **traits):
        dice = [dict(type="slash", level=1, calc_formula=str(v), entries=[]) for v in scores]
        return Card(self.right, dict(id="opponent", name="对练", cost=0, dice=dice, **traits), self.enemy)

    def fight(self, name, scores=(), *, choose=None, **traits):
        card = self.cards[name]
        self.assertTrue(self.game.place_in_duel(1, card, 0))
        if scores:
            self.assertTrue(self.game.place_in_duel(2, self.opposition(scores, **traits), 0))
        self.start_duel(choose)
        return card

    def start_duel(self, choose=None):
        self.game.reveal_cards()
        self.game.pipeline.start_duel_combat()
        self.run_duel(choose)

    def run_duel(self, choose=None):
        for _ in range(2000):
            if not self.game.pipeline.in_duel_phase:
                return
            pending = self.game.special.option_decision
            if pending:
                self.assertEqual(self.game.next_step(), "wait_option_choice")
                options = self.game.special.options(pending.player)
                wanted = choose(pending) if choose else None
                action = next((o for o in options if wanted is not None and o.option_id == wanted), None)
                if action is None:
                    action = next((o for o in options if o.kind == "decline_option"), options[0])
                self.game.special.apply(pending.player, action)
            elif pending_card := self.game.special.card_decision:
                options = self.game.special.options(pending_card.player)
                self.game.special.apply(pending_card.player, options[-1])
            else:
                self.game.next_step()
        self.fail("交锋未能结束")

    def test_roster_and_all_printed_programs(self):
        self.assertEqual((self.actor.max_hp,self.actor.statuses["Inscription"]), (12,3))
        self.assertEqual((len(self.left.cardspace.draw.content),len(self.left.cardspace.out_of_combat.content)),(11,1))
        for card in self.cards.values():
            for face in (card.data, *card.data.get("forms", {}).values()):
                for raw in face.get("entries",()):
                    Entry.from_spec(card, raw)
                for data in face["dice"]:
                    die = self.game.init_dice(data)
                    die.card = card
                    for raw in data.get("entries",()):
                        if isinstance(raw,dict):
                            Entry.from_spec(die,raw)
                    self.assertIn(data["printed_text"],card.describe())

    def test_riposte_keeps_only_its_clash_reversal_under_extreme_range(self):
        card = self.fight("羽流剑反", [100, 100, 100], range_level=3)
        for die in card.instantiated_dice:
            self.assertEqual((die.type, die.clash_result, die.win_branch_skipped, die.landed_hits),
                             ("blank", "win", True, 0))
        self.assertNotIn("Wound", self.enemy.statuses)

    def test_die_blanking_preserves_each_listener_by_rank_and_initiative(self):
        for first, expected in ((self.left, ["high", "highest"]), (self.right, ["high", "highest"])):
            self.game.first_player = first
            seen = []
            entries = [dict(trigger="on_dice_use", authority=power, operation=lambda ctx, p=power: seen.append(p))
                       for power in ("low", "normal", "high", "highest")]
            card = self.opposition([10])
            card.dice[0]["entries"] = entries
            die = card.get_current_die(self.game, register=False)
            with self.ctx.binding(source=self.actor, authority=0):
                self.ctx.eval_block([die, OpCode.BLANK_DIE])
            die.register_entries()
            self.ctx.dispatch_pipeline("on_dice_use", source=self.enemy, card=card, die=die, side=self.right.side)
            self.assertEqual(seen, expected)
            seen.clear()
            with self.ctx.binding(source=self.actor, authority=2):
                self.ctx.eval_block([die, OpCode.BLANK_DIE])
            self.ctx.dispatch_pipeline("on_dice_use", source=self.enemy, card=card, die=die, side=self.right.side)
            self.assertEqual(seen, ["highest"] if first is self.right else [])

    def test_entry_interruption_only_spends_a_use_if_it_can_disable_the_target(self):
        seen = []
        self.ctx.register_entries(self.actor, [dict(trigger="authority_fixture", trigger_type="event",
            authority="high", subject="any", operation=lambda ctx: seen.append("high")),
            dict(trigger="authority_fixture", trigger_type="event", subject="any",
                 operation=lambda ctx: seen.append("normal"))])
        self.ctx.register_entries(self.enemy, [dict(trigger="BEFORE ENTRY", subject="any",
            when=[dict(left="$event.entry_trigger", op="eq", right="authority_fixture")],
            turn_limit={"key": "本次无效", "count": 1}, operation={"op": "cancel"})])
        for _ in range(2):
            self.ctx.publish("authority_fixture", dict(source=self.actor))
        self.assertEqual(seen, ["high", "high", "normal"])

    def test_highest_heal_death_against_highest_protection_uses_initiative(self):
        self.ctx.register_entries(self.enemy, [dict(trigger="BEFORE CHECK_DEATH", subject="target",
            authority="highest", operation={"op": "cancel"})])
        self.enemy.max_lightcore_hp = self.enemy.hp = 12
        for first, alive in ((self.right, True), (self.left, False)):
            self.game.first_player = first
            with self.ctx.binding(source=self.actor):
                self.assertEqual(self.ctx.eval_block([self.enemy, 1, OpCode.HEAL]), 1)
            self.assertEqual(self.enemy.is_alive, alive)

    def test_partial_negation_keeps_stronger_effects_until_redraw(self):
        card = self.cards["羽流剑反"]
        with self.ctx.binding(authority=1, source=self.enemy):
            self.assertTrue(self.ctx.eval_block([card, OpCode.NEGATE_SKILL]))
        self.assertTrue(card.blanked)
        die = card.get_current_die(self.game)
        self.assertEqual((die.type, die.reverses_clash), ("blank", True))
        self.assertFalse(self.ctx.eval_block([card, OpCode.NEGATE_SKILL]))
        self.game.first_player = self.right
        with self.ctx.binding(authority=2, source=self.enemy):
            self.assertTrue(self.ctx.eval_block([card, OpCode.NEGATE_SKILL]))
        self.assertEqual(card.state.name, "NEGATED")
        card.reset_for_draw()
        die = card.get_current_die(self.game)
        self.assertEqual((die.type, die.reverses_clash), ("slash", True))

    def test_blanking_cannot_bypass_pierce_destroy_protection(self):
        card = self.cards["片羽穿空"]
        attacker = self.opposition([10], range_level=3)
        card.set_range_opponent(attacker)
        self.assertTrue(card.blanked)
        self.assertFalse(self.ctx.eval_block([card, OpCode.DESTROY]))
        self.assertFalse(card.destroyed)
        with self.ctx.binding(authority=1, source=self.enemy):
            self.assertTrue(self.ctx.eval_block([card, OpCode.DESTROY]))
        self.assertTrue(card.destroyed)

    def test_phantom_per_confirmed_hit_and_actual_spend(self):
        cases = [([100,100,-1],0,'pay',0), ([-1,100,-1],1,'pay',1),
                 ([-1,-1,-1],2,'pay',2), ([-1,-1,-1],2,'one',1),
                 ([-1,-1,-1],2,None,0), ([-1,-1,1000],2,'pay',0)]
        for scores,hits,choice,paid in cases:
            with self.subTest(scores=scores,choice=choice):
                self.setUp()
                self.status(self.actor,'Inscription',6)
                card=self.fight('流华幻影',scores,choose=lambda _:choice,ignore_range=3)
                last_hit=scores[2]<0
                self.assertEqual(card.use_state.get('前骰命中',0),hits)
                self.assertEqual(self.actor.statuses['Inscription'],6-paid)
                self.assertEqual(100-self.enemy.hp,hits+last_hit+paid)
                self.assertEqual(self.enemy.statuses.get('Wound',0),2*hits+2*last_hit+paid)

    def test_folded_credit_and_shield_cleanup(self):
        self.status(self.actor,'PlumeFinale',4)
        self.status(self.actor,'Inscription',12)
        self.ctx.dispatch_pipeline('on_turn_start')
        self.assertEqual((self.actor.statuses['FoldedInscription'],self.actor.statuses['Inscription']),(4,14))
        self.ctx.eval_block([self.actor,'Inscription',2,OpCode.SPEND_STATUS])
        self.assertEqual(self.actor.turn_state['折影额度'],2)
        self.actor.add_shield('normal',4)
        self.actor.hp=8
        self.game.finish_turn()
        self.assertEqual((self.actor.shield,self.actor.hp),(3,9))
        self.assertEqual((self.actor.statuses['Inscription'],self.actor.statuses['FoldedInscription']),(10,4))
        self.game.start_turn()
        self.ctx.dispatch_pipeline('on_turn_start')
        self.assertEqual(self.actor.statuses['FoldedInscription'],8)
        self.assertEqual(self.actor.turn_state['折影额度'],8)

    def test_folded_credit_offers_flashback_and_is_spent_before_ordinary_marks(self):
        for choice, uses, total, credit in (("counter", 1, 0, 0), (None, 0, 4, 3)):
            with self.subTest(choice=choice):
                self.setUp()
                self.status(self.actor, "Inscription", 1)
                self.actor.add_status("FoldedInscription", 3)
                self.assertEqual(Displayer._status_details(self.actor)["FoldedInscription"],
                                 ["本回合剩余额度：3", "普通铭刻：1", "可用铭刻（含额度）：4"])
                offers = []
                def decide(prompt):
                    offers.append(prompt.title)
                    return choice
                self.game.place_in_duel(2, self.opposition([0]), 0)
                self.start_duel(decide)
                self.assertEqual(sum("单方面攻击" in title for title in offers), 1)
                self.assertEqual(self.actor.turn_state.get("闪回识破次数", 0), uses)
                self.assertEqual(self.actor.statuses.get("Inscription", 0), total)
                self.assertEqual(self.actor.turn_state["折影额度"], credit)
                self.assertEqual(self.actor.statuses["FoldedInscription"], 3)
                if not uses:
                    self.ctx.eval_block([self.actor, "Inscription", 2, OpCode.SPEND_STATUS])
                    self.assertEqual((self.actor.statuses["Inscription"], self.actor.turn_state["折影额度"]), (2, 1))
                    self.game.finish_turn()
                    self.assertEqual(self.actor.statuses["Inscription"], 1)

    def test_folded_marks_refresh_once_and_only_grant_accepted_stacks(self):
        self.status(self.actor, "Inscription", 1)
        self.actor.add_status("FoldedInscription", 7)
        self.actor.add_status("FoldedInscription", 5)
        self.assertEqual((self.actor.statuses["Inscription"], self.actor.turn_state["折影额度"]), (9, 8))
        self.ctx.eval_block([self.actor, "Inscription", 5, OpCode.SPEND_STATUS])
        self.actor.add_status("FoldedInscription", -2)
        self.assertEqual((self.actor.statuses["Inscription"], self.actor.turn_state["折影额度"]), (4, 3))
        self.actor.add_status("Inscription", -1)
        self.assertEqual((self.actor.statuses["Inscription"], self.actor.turn_state["折影额度"]), (3, 2))
        self.game.finish_turn()
        self.game.start_turn()
        self.ctx.dispatch_pipeline("on_turn_start")
        self.assertEqual((self.actor.statuses["Inscription"], self.actor.turn_state["折影额度"]), (8, 6))
        self.actor.add_status("FoldedInscription", -6)
        self.assertEqual((self.actor.statuses["Inscription"], self.actor.turn_state["折影额度"]), (2, 0))

    def test_flashback_uses_remaining_credit_for_threshold_and_turn_limit(self):
        for normal, folded, spent, used, prompts, count in (
                (1, 3, 1, 0, 0, 0), (1, 3, 0, 2, 0, 2), (9, 3, 0, 1, 1, 2), (10, 3, 0, 1, 0, 2)):
            with self.subTest(normal=normal, spent=spent, used=used):
                self.setUp()
                self.status(self.actor, "Inscription", normal)
                self.actor.add_status("FoldedInscription", folded)
                if spent:
                    self.ctx.eval_block([self.actor, "Inscription", spent, OpCode.SPEND_STATUS])
                self.actor.turn_state["闪回识破次数"] = used
                offered = []
                def accept(prompt):
                    offered.append(prompt.title)
                    return "counter"
                self.game.place_in_duel(2, self.opposition([0]), 0)
                self.start_duel(accept)
                self.assertEqual(sum("单方面攻击" in title for title in offered), prompts)
                self.assertEqual(self.actor.turn_state["闪回识破次数"], count)

    def test_storage_rounding_damage_credit_and_restraint(self):
        self.status(self.actor,'PlumePursuit',1)
        self.status(self.enemy,'Wound',10)
        die=self.cards['流华幻影'].get_current_die(self.game)
        self.ctx.stack.extend([self.enemy,5,'normal','slash'])
        self.ctx.execute_op(OpCode.DAMAGE,damage_die=die)
        self.assertEqual(self.enemy.rule_state['裂伤存伤'],150)
        self.ctx.eval_block([self.enemy,1,'pierce','none',OpCode.DAMAGE])
        self.assertEqual(self.enemy.rule_state['裂伤存伤'],150)
        self.status(self.enemy,'Wound',20)
        self.status(self.enemy,'WoundRestraint',2)
        for _ in range(2):
            self.ctx.eval_block([self.enemy,'Wound',5,OpCode.STATUS])
            self.assertEqual((self.enemy.statuses['Wound'],self.enemy.statuses['WoundRestraint']),(24,1))
        self.enemy.begin_dice_round()
        self.ctx.eval_block([self.enemy,'Wound',5,OpCode.STATUS])
        self.assertNotIn('WoundRestraint',self.enemy.statuses)
        self.ctx.eval_block([self.enemy,'Wound',1,OpCode.STATUS])
        self.assertNotIn('Wound',self.enemy.statuses)
        self.assertEqual((self.enemy.rule_state['裂伤存伤'],self.enemy.hp),(0,92))

        # Verify 5-stack tiers (20 and 24 both give 40%) and 3-stack 羽流·延攻 (250% * 40% = 100% of damage).
        for wounds, expected_store in ((4, 0), (8, 125), (10, 250), (20, 500), (24, 500)):
            with self.subTest(wounds=wounds):
                self.setUp()
                self.status(self.actor, "PlumePursuit", 3)
                self.status(self.enemy, "Wound", wounds)
                d = self.cards["流华幻影"].get_current_die(self.game)
                self.ctx.stack.extend([self.enemy, 5, "normal", "slash"])
                self.ctx.execute_op(OpCode.DAMAGE, damage_die=d)
                self.assertEqual(self.enemy.rule_state.get("裂伤存伤", 0), expected_store)

    def test_card_target_and_character_target(self):
        card=self.cards['折影吞噬']
        self.left.cardspace.draw.move_card_to(card,self.left.cardspace.hand)
        target=self.opposition([1])
        self.game.place_in_duel(2,target,0)
        ally=Character(dict(id='ally',name='同伴',rank='NORMAL',max_hp=20,skills=[]),self.right)
        self.right.characters.append(ally)
        own,other=self.opposition([1]),self.opposition([1])
        other.character=ally
        for reply in (own,other):
            self.right.cardspace.hand.add_card(reply)
        phase=self.game.pre_reveal
        phase.start()
        duel=phase.declare_attack(card,character=self.enemy)
        self.assertEqual(phase.intercept_cards(self.right,1),[own])
        with self.assertRaises(ValueError):
            phase.intercept(other,1)
        phase.intercept(own,1)
        self.assertIs(duel.target_character,self.enemy)
        self.setUp()
        card=self.cards['折影吞噬']
        self.left.cardspace.draw.move_card_to(card,self.left.cardspace.hand)
        target=self.opposition([1])
        self.game.place_in_duel(2,target,0)
        phase=self.game.pre_reveal
        phase.start()
        duel=phase.declare_attack(card,duel_index=0)
        self.assertTrue(duel.ready)
        self.assertIs(duel.required_card,target)
        self.assertEqual(phase.pending_for(self.right),[])

    def test_flashback_paid_free_mandatory_and_declined(self):
        for marks,free,choice,uses,left in [(4,False,'counter',1,0),(4,False,None,0,4),
                        (13,False,None,1,9),(0,True,'free',0,0),(0,False,None,0,0)]:
            with self.subTest(marks=marks,free=free,choice=choice):
                self.setUp()
                self.status(self.actor,'Inscription',marks)
                self.actor.turn_state['纯粹之心迎击']=free
                self.game.place_in_duel(2,self.opposition([0]),0)
                self.start_duel(lambda _:choice)
                flashed=[e for k,e in self.events if k=='skill_used' and e['card']=='闪回识破']
                self.assertEqual(len(flashed),int(uses>0 or free))
                self.assertEqual(self.actor.turn_state.get('闪回识破次数',0),uses)
                self.assertEqual(self.actor.statuses.get('Inscription',0),left)
                if flashed:
                    self.assertGreaterEqual(self.enemy.statuses.get('Wound',0),2)
                    self.assertNotIn('PlumeMomentum',self.actor.statuses)
                    self.assertEqual(self.actor.statuses.get('PlumeBalance'),1)

    def test_folding_returns_exact_card_and_seals_next_turn(self):
        card=self.cards['折影吞噬']
        def face_turn():
            entry=dict(trigger='on_skill_use',operation={'op':'program','code':['$self','PracticeUse',1,'STATUS']})
            foe=self.opposition([-100],ignore_range=3,entries=[entry])
            self.game.place_in_duel(1,card,0)
            self.game.place_in_duel(2,foe,0)
            self.start_duel()
            return foe
        first=face_turn()
        self.assertIn(first,self.right.cardspace.out_of_combat.content)
        self.assertIn(card,self.left.cardspace.hand.content)
        self.game.finish_turn()
        self.game.start_turn()
        second=face_turn()
        self.assertEqual(self.enemy.statuses.get('PracticeUse'),1)
        self.assertIn(second,self.right.cardspace.out_of_combat.content)
        self.assertIs(self.right.cardspace.draw.content[-1],first)

    def test_sharp_heart_and_stance_results(self):
        for choice,stacks,used in [('hold',24,True),('allow',0,False)]:
            self.setUp()
            self.status(self.enemy,'Wound',24)
            self.fight('羽流剑反',choose=lambda _:choice)
            self.assertEqual(self.enemy.statuses.get('Wound',0),stacks)
            self.assertEqual(self.actor.turn_state.get('锋破间之心已用',False),used)
        for score,key in [(-100,'PlumePursuit'),(100,'PlumeCounter')]:
            self.setUp()
            self.status(self.actor,'PlumeMomentum',2)
            self.fight('虚空障壁',[score]*4)
            self.assertNotIn('PlumeMomentum',self.actor.statuses)
            self.assertEqual(self.actor.statuses.get(key),1)
        self.setUp()
        self.status(self.actor,'PlumeMomentum',2)
        self.status(self.actor,'PlumeBalance',3)
        self.fight('虚空障壁')
        self.assertEqual(self.actor.statuses.get('PlumeFinale'),1)
        self.assertNotIn('PlumeMomentum',self.actor.statuses)

    def test_status_catalog_shows_each_printed_rule_once(self):
        catalog = Displayer(self.game).catalog()["statuses"]
        for name in ("PlumeMomentum", "PlumePursuit", "PlumeCounter", "PlumeBalance", "PlumeFinale",
                     "Wound", "WoundRestraint", "Inscription", "FoldedInscription", "ShadowFold", "ArmorBreak"):
            with self.subTest(name=name):
                self.assertEqual(catalog[name], [self.spec["status_rules"][name]["description"]])
        self.assertTrue(any("回合结束" in line for line in catalog["Vortex"]))

    def test_solo_stance_settles_before_the_first_slash_hits_or_returns_to_hand(self):
        for name, stacks, shield in [("折影吞噬", 2, 1), ("折影交织", 5, 3),
                                     ("折影交织", 4, 0)]:
            with self.subTest(card=name, stacks=stacks):
                self.setUp()
                self.status(self.actor, "PlumeMomentum", stacks)
                at_hit = []
                resolve_hit = self.ctx.resolve_hit

                def observe(**event):
                    if event["card"] is self.cards[name] and event["die"].position == 1:
                        actor = Displayer(self.game).snapshot()["players"][0]["characters"][0]
                        at_hit.append((actor["statuses"].get("PlumeMomentum"), actor["statuses"].get("PlumeBalance"),
                                       actor["shields"]["normal"]))
                    return resolve_hit(**event)

                with patch.object(self.ctx, "resolve_hit", side_effect=observe):
                    card = self.fight(name)
                self.assertEqual(at_hit, [(None, 1, shield)] if shield else [(stacks, None, 0)])
                spent = [e["amount"] for k, e in self.events if k == "status_spent" and e["name"] == "PlumeMomentum"]
                self.assertEqual(spent, [stacks] if shield else [])
                if name == "折影吞噬":
                    self.assertIn(card, self.left.cardspace.hand.content)

    def test_probe_roll_bonus_survives_first_slash_spending_momentum(self):
        for stacks, expected_roll in [(1, 1), (2, 4)]:
            with self.subTest(stacks=stacks):
                self.setUp()
                self.status(self.actor, "PlumeMomentum", stacks)
                with patch.object(self.game.rng, "randint", side_effect=lambda low, high: low):
                    self.fight("试探交锋")

                attacks = [event["detail"] for kind, event in self.events if kind == "solo_attack"]
                self.assertEqual([(die["position"], die["rolled_value"]) for die in attacks],
                                 [(2, expected_roll), (3, expected_roll), (4, expected_roll)])
                spent = [event["amount"] for kind, event in self.events
                         if kind == "status_spent" and event["name"] == "PlumeMomentum"]
                self.assertEqual(spent, [2] if stacks == 2 else [])
                self.assertEqual(self.actor.statuses.get("PlumeBalance", 0), int(stacks == 2))
                self.assertEqual(self.actor.statuses.get("PlumeMomentum", 0), 0 if stacks == 2 else stacks)

    def test_weave_spends_five_once_for_the_first_slash_verdict(self):
        for score, stance in [(1, "PlumePursuit"), (8, "PlumeBalance"), (100, "PlumeCounter")]:
            with self.subTest(score=score):
                self.setUp()
                self.status(self.actor, "PlumeMomentum", 5)
                with patch.object(self.game.rng, "randint", side_effect=lambda low, high: low):
                    self.fight("折影交织", [score] * 4)
                self.assertEqual(self.actor.statuses.get(stance), 1)
                self.assertNotIn("PlumeMomentum", self.actor.statuses)
                self.assertEqual([e["amount"] for k, e in self.events
                                  if k == "status_spent" and e["name"] == "PlumeMomentum"], [5])
                if stance == "PlumeCounter":
                    self.assertEqual(len(self.left.cardspace.hand.content), 3)
                elif stance == "PlumeBalance":
                    self.assertEqual(self.actor.shield, 3)
                else:
                    self.assertEqual(self.actor.statuses["Strength"], 3)

    def test_stance_requires_an_actual_gain_and_does_not_transfer_to_the_next_slash(self):
        self.status(self.actor, "PlumeMomentum", 5)
        # A lower-ranked cancellation cannot block the first slash. Exercise
        # a zero receipt independently of that authority comparison.
        self.ctx.register_entries(self.actor, [{
            "trigger": "BEFORE STATUS", "subject": "target",
            "when": [{"left": "$event.status", "op": "eq", "right": "PlumeBalance"},
                     {"left": "$event.die.position", "op": "eq", "right": 1}],
            "operation": {"op": "program", "code": [0, "MIN"]},
        }])
        self.fight("折影交织")
        self.assertEqual(self.actor.statuses["PlumeMomentum"], 5)
        self.assertNotIn("PlumeBalance", self.actor.statuses)
        self.assertEqual(self.actor.shield, 0)
        self.assertFalse(any(k == "status_spent" and e["name"] == "PlumeMomentum" for k, e in self.events))

    def test_unopposed_first_slash_can_settle_even_when_range_prevents_the_hit(self):
        self.status(self.actor, "PlumeMomentum", 2)
        self.fight("虚空障壁", [-100], range_level=1)
        self.assertEqual(self.actor.statuses.get("PlumeBalance"), 1)
        self.assertNotIn("PlumeMomentum", self.actor.statuses)
        self.assertFalse(any(k == "solo_attack" for k, _ in self.events))
        self.assertEqual(self.enemy.hp, self.enemy.max_hp)

    def test_weave_replacement_on_either_trigger(self):
        for ranged in (False,True):
            self.setUp()
            card=self.cards['折影交织']
            self.game.place_in_duel(1,card,0)
            if ranged:
                self.game.place_in_duel(2,self.opposition([-100,-100],range_level=1),0)
            else:
                self.ctx.eval_block([card,OpCode.DESTROY])
            self.start_duel()
            self.assertIn(card,self.left.cardspace.hand.content)
            self.assertEqual(self.left.turn_cost_adjustment,3)
            self.assertEqual([e['card'] for k,e in self.events if k=='skill_used'].count('闪回识破'),1)
            self.assertNotIn('折影交织',[e['card'] for k,e in self.events if k=='skill_used'])
            self.assertEqual(self.enemy.hp,97)

    def test_flash_evade_and_weave_skill_keep_their_own_hit_carrier_scope(self):
        for woven, enemy_range, expected in ((False, 0, [2]), (False, 3, [2]), (True, 3, [])):
            with self.subTest(woven=woven, enemy_range=enemy_range):
                self.setUp()
                card = self.cards["折影交织" if woven else "闪回识破"]
                foe = self.opposition([100, 100], range_level=enemy_range)
                hit_attempts = []
                self.ctx.register_entries(self.enemy, [{"trigger": "before_dice_hit",
                    "operation": lambda ctx: hit_attempts.append(ctx.event["die"].position)}])
                for die in foe.dice:
                    die["entries"] = [
                        "1超穿甲",
                        {"trigger": "on_dice_hit", "operation": {"op": "program",
                         "code": ["$event.target", "HitMarker", 1, "STATUS"]}},
                        {"trigger": "on_clash_win", "operation": {"op": "program",
                         "code": ["$event.target", "ExternalEffect", 1, "STATUS", "$self", "ClashReward", 1, "STATUS"]}},
                    ]
                self.assertTrue(self.game.place_in_duel(1, card, 0))
                self.assertTrue(self.game.place_in_duel(2, foe, 0))
                self.start_duel()
                self.assertEqual([d.position for d in foe.instantiated_dice if d.landed_hits], expected)
                self.assertEqual(hit_attempts, expected)
                self.assertEqual(self.actor.hp, 12 - len(expected))
                self.assertEqual(self.actor.statuses.get("HitMarker", 0), len(expected))
                self.assertEqual(self.actor.statuses.get("ExternalEffect", 0), len(expected))
                self.assertEqual(self.enemy.statuses["ClashReward"], 2)
                self.assertEqual(self.actor.statuses.get("PlumeCounter", 0), int(woven or not enemy_range))

    def test_gaining_ignore_range_restores_the_same_die_but_not_an_explicit_blank(self):
        for explicit, expected in ((False, "slash"), (True, "blank")):
            with self.subTest(explicit=explicit):
                self.setUp()
                spec = dict(type="slash", level=1, calc_formula="50", entries=[
                            "2超穿甲", {"trigger": "on_clash_win", "operation": {"op": "program",
                                       "code": ["$self", "RestoreEntry", 1, "STATUS"]}}],
                            ignore_range_amount={"value": {"field": "$event.card.use_state",
                                                           "key": "无视", "default": 0}})
                card = Card(self.left, dict(id="scope", name="测试", cost=0, dice=[spec]), self.actor)
                observed = []
                def grant(ctx):
                    die = ctx.event["die"]
                    observed.append((die, die.type))
                    if explicit:
                        ctx.eval_block([die, OpCode.BLANK_DIE])
                    ctx.eval_block([card, "无视", 3, OpCode.SET_SKILL_STATE])
                    observed.append((die, die.type))
                self.ctx.register_entries(self.actor, [dict(trigger="before_dice_use", operation=grant)])
                self.game.place_in_duel(1, card, 0)
                self.game.place_in_duel(2, self.opposition([1], range_level=3), 0)
                self.start_duel()
                die, = card.instantiated_dice
                self.assertEqual(observed, [(die, "blank"), (die, expected)])
                self.assertEqual(die.landed_hits, int(not explicit))
                self.assertEqual(self.enemy.hp, 100 if explicit else 98)
                self.assertEqual(self.actor.statuses.get("RestoreEntry", 0), int(not explicit))

    def test_extreme_range_only_blanks_the_die_reached_in_each_round(self):
        for skill_range in (0, 3):
            with self.subTest(skill_range=skill_range):
                self.setUp()
                self.status(self.actor, "Inscription", 1)
                dice = [dict(type=kind, level=1, calc_formula="50", entries=["1超穿甲"],
                             resource_cost={"status": "Inscription", "amount": 1})
                        for kind in ("slash", "pierce", "blunt")]
                if skill_range:
                    dice[1]["ignore_range"] = 3
                card = Card(self.left, dict(id="per_die", name="逐骰核对", cost=0, dice=dice), self.actor)
                foe = self.opposition([1, 1, 1], range_level=skill_range)
                if not skill_range:
                    foe.dice[0]["range_level"] = foe.dice[2]["range_level"] = 3
                planned = list(card.planned_dice(self.game))
                snapshots = []

                def observe(ctx):
                    snapshots.append(tuple((d.type, d.blanked, d.range_deficit) for d in planned))

                self.ctx.register_entries(self.actor, [
                    dict(trigger="on_skill_use", operation=observe),
                    dict(trigger="before_dice_use", operation=observe),
                ])
                self.assertTrue(self.game.place_in_duel(1, card, 0))
                self.assertTrue(self.game.place_in_duel(2, foe, 0))
                self.start_duel()
                slash, pierce, blunt = ((d["type"], False, 0) for d in dice)
                blank = ("blank", True, 3)
                self.assertEqual(snapshots, [
                    (slash, pierce, blunt), (blank, pierce, blunt),
                    (blank, pierce, blunt), (blank, pierce, blank),
                ])
                self.assertEqual(card.instantiated_dice, planned)
                self.assertEqual([d.landed_hits for d in planned], [0, 1, 0])
                self.assertEqual([d.resource_paid for d in planned], [False, True, False])
                self.assertNotIn("Inscription", self.actor.statuses)

    def test_weave_against_carrier_brand_keeps_both_public_clashes_after_flash_dissolves(self):
        for route in ("regular", "intercept", "pull"):
            for first in (1, 2):
                with self.subTest(route=route, first=first):
                    match = BattleMatch([["emyake_lin_yu"], ["structured_carrier"]], seed=151,
                                        extra_packs=CHALLENGES["carrier"].packs, open_rosters=True)
                    game = match.game
                    left, right = game.players
                    actor, boss = left.characters[0], right.characters[0]
                    game.first_player = game.players[first - 1]
                    game.start_turn()
                    weave = next(c for c in actor.skills if c.name == "折影交织")
                    brand = next(c for c in boss.skills if c.name == "威压烙印")
                    if route != "intercept":
                        self.assertTrue(game.place_in_duel(1, weave, 0))
                    if route == "regular":
                        self.assertTrue(game.place_in_duel(2, brand, 0))
                        game.reveal_cards()
                        game.pipeline.start_duel_combat()
                    else:
                        phase = game.pre_reveal
                        slot = phase.stage_attack(brand, actor if route == "intercept" else None,
                                                  0 if route == "pull" else None, right.cardspace.draw)
                        if route == "intercept":
                            if weave not in left.cardspace.hand.content:
                                left.cardspace.draw.move_card_to(weave, left.cardspace.hand)
                            phase.phase = "intercept"
                            phase.intercept(weave, 1)
                        slot.ready = True
                        phase.phase = "ready"
                        phase.begin_resolution()
                    rolls = []
                    for _ in range(500):
                        if not game.pipeline.in_duel_phase:
                            break
                        if player := game.special.decision_owner:
                            options = game.special.options(player)
                            game.special.apply(player, next((o for o in options if o.kind.startswith("decline")), options[0]))
                            continue
                        nodes = game.next_step()
                        if isinstance(nodes, tuple) and match._combat_stop(nodes) and "logic_dice_clash" in nodes:
                            sides = match.snapshot()["frame"]["combat"]["sides"]
                            rolls.append([(s["card_id"], s["die_number"]) for s in sides])
                    else:
                        self.fail("迎击未结算完毕")
                    self.assertEqual(rolls, [[("emyake_flash", n), ("carrier_brand", n)] for n in (1, 2)])
                    self.assertIn(weave, left.cardspace.hand.content)
                    self.assertEqual(left.turn_cost_adjustment, 3)
                    frame = match.snapshot()["frame"]
                    slot, = frame["duels"] if route == "regular" else frame["pre_reveal"]["duels"]
                    resolved, = slot["sides"][0]["resolved_cards"]
                    self.assertEqual(resolved["name"], "闪回识破")
                    self.assertTrue(resolved["no_hit_carrier"])
                    self.assertEqual([d["no_hit_carrier"] for d in resolved["dice"]], [True, False])
                    self.assertEqual([d["position"] for d in resolved["live_dice"]], [1, 2])
                    self.assertTrue(all(d["result"] in ("win", "lose", "draw") for d in resolved["live_dice"]))
                    self.assertEqual(slot["sides"][0]["cards"], [])
                    self.assertFalse(slot["sides"][1]["cards"][0]["skipped"])

    def test_weave_bursts_at_24_after_increases_in_either_initiative(self):
        for first in (1,2):
            self.setUp()
            self.game.first_player=self.game.players[first-1]
            self.status(self.actor,'Inscription',13)
            self.status(self.enemy,'Wound',23)
            self.enemy.rule_state['裂伤存伤']=140
            self.fight('折影交织')
            bursts=[e for k,e in self.events if k=='direct_damage' and e.get('source')=='裂伤爆发']
            self.assertEqual([e['grade'] for e in bursts],['concept'])
            self.assertNotIn('Wound',self.enemy.statuses)

    def test_heart_keeps_printed_and_negative_modifiers(self):
        self.enemy.add_shield('normal',5)
        self.fight('纯粹之心',[-1]*4,choose=lambda _:'normal',ignore_range=3)
        self.assertTrue(self.enemy.turn_state.get('suppress_dice_increases'))
        self.ctx.eval_block([self.enemy,'normal',2,OpCode.SHIELD])
        self.assertEqual(self.enemy.shield,0)
        card=Card(self.right,dict(id='score',name='计分',cost=0,dice=[dict(type='slash',level=4,final_bonus=3)]),self.enemy)
        die=card.get_current_die(self.game)
        self.ctx.eval_block([die,7,OpCode.DIE_FINAL_ADD,die,-2,OpCode.DIE_FINAL_ADD,
                             card,2,OpCode.SKILL_LEVEL_ADD,die,-1,OpCode.DIE_LEVEL_ADD])
        self.status(self.enemy,'Strength',4)
        self.status(self.enemy,'Weakness',1)
        die.value=4
        self.assertEqual((die.get_value(),die.level.value),(4+3-2-1,3))
        self.assertEqual(sum(k=='clash_scored' for k,e in self.events),1)

    def test_storm_optional_mark_enhancement_and_payment_block(self):
        cases = [
            (2, "pay", 2, [2, 2, 4], 0, 99, 0),
            (3, None, 3, [2, 2, 4], 0, 99, 0),
            (3, "pay", 0, [3, 3, 5], 2, 97, 2),
            (13, None, 10, [3, 3, 5], 2, 97, 2),
        ]
        for marks, choice, left, levels, final_add, expected_hp, expected_amp in cases:
            with self.subTest(marks=marks, choice=choice):
                self.setUp()
                self.status(self.actor, "Inscription", marks)
                with patch.object(self.game.rng, "randint", return_value=2):
                    card = self.fight("刻刃风暴", choose=lambda _: choice)
                self.assertEqual(sum(k == "skill_used" for k, _ in self.events), 1)
                self.assertEqual(self.actor.statuses.get("Inscription", 0), left)
                self.assertEqual([d.level.value for d in card.instantiated_dice], levels)
                expected_scores = [2 * 3 + final_add, 2 * 3 + final_add, 2 * 2 + final_add]
                self.assertEqual([d.final_score for d in card.instantiated_dice], expected_scores)
                self.assertEqual(self.enemy.hp, expected_hp)
                self.assertEqual(self.enemy.rule_state.get("裂伤爆发增幅", 0), expected_amp)

        # Unaffordable surcharge cancels the require_full payment without spending marks; a price discount pays in full.
        self.setUp()
        self.status(self.actor, "Inscription", 5)
        self.ctx.register_entries(self.actor, [{
            "trigger": "BEFORE SPEND_STATUS", "subject": "target",
            "when": [{"left": "$event.status", "op": "eq", "right": "Inscription"}],
            "operation": {"op": "program", "code": [6, "MAX"]},
        }])
        card = self.fight("刻刃风暴", choose=lambda _: "pay")
        self.assertEqual(self.actor.statuses.get("Inscription", 0), 5)
        self.assertEqual([d.level.value for d in card.instantiated_dice], [2, 2, 4])
        self.assertEqual(self.enemy.hp, 99)
        self.assertEqual(self.enemy.rule_state.get("裂伤爆发增幅", 0), 0)

        self.setUp()
        self.status(self.actor, "Inscription", 5)
        self.ctx.register_entries(self.actor, [{
            "trigger": "BEFORE SPEND_STATUS", "subject": "target",
            "when": [{"left": "$event.status", "op": "eq", "right": "Inscription"}],
            "operation": {"op": "program", "code": [2, "MIN"]},
        }])
        card = self.fight("刻刃风暴", choose=lambda _: "pay")
        self.assertEqual(self.actor.statuses.get("Inscription", 0), 3)
        self.assertEqual([d.level.value for d in card.instantiated_dice], [3, 3, 5])
        self.assertEqual(self.enemy.hp, 97)
        self.assertEqual(self.enemy.rule_state.get("裂伤爆发增幅", 0), 2)

    def test_storm_ignores_external_level_effects_while_keeping_score_rules(self):
        for paid, expected_levels, expected_bonus in (
            (False, [2, 2, 4], 0),
            (True, [3, 3, 5], 2),
        ):
            with self.subTest(paid=paid):
                self.setUp()
                self.status(self.actor, "Inscription", 4)
                self.status(self.actor, "DieLevelDown", 3)
                self.status(self.actor, "DieLevelUp", 5)
                self.status(self.actor, "DieLevelImmunity", 1)
                storm = self.cards["刻刃风暴"]
                first_die = storm.get_current_die(self.game)
                self.ctx.eval_block([storm, -2, OpCode.SKILL_LEVEL_ADD])
                self.ctx.eval_block([storm, 3, OpCode.SKILL_LEVEL_ADD])
                self.ctx.eval_block([first_die, -1, OpCode.DIE_LEVEL_ADD])
                self.ctx.eval_block([first_die, 2, OpCode.DIE_LEVEL_ADD])
                self.assertEqual(storm.level_bonus, 0)
                self.assertEqual(first_die._level_bonus, 0)
                with patch.object(self.game.rng, "randint", return_value=1):
                    self.fight("刻刃风暴", choose=lambda _: ("pay" if paid else None))
                self.assertEqual([d.level.value for d in storm.instantiated_dice], expected_levels)
                self.assertEqual([d.roll_max for d in storm.instantiated_dice],
                                 [8, 8, 16] if paid else [6, 6, 12])
                self.assertEqual([d.final_score for d in storm.instantiated_dice],
                                 [3 + expected_bonus, 3 + expected_bonus, 2 + expected_bonus])

    def test_storm_aoe_wound_burst_amplification_and_slot_locks(self):
        ally_enemy = Character(dict(id="foe2", name="副陪练", rank="NORMAL", max_hp=100, skills=[]), self.right)
        self.right.characters.append(ally_enemy)
        self.status(self.actor, "Inscription", 6)
        # Slot 1: enemy dummy card to take clashes; Slot 2: enemy score 15 -> 15 // 4 = 3; Slot 3: enemy card negated -> +1 羽流·终; Slot 4: untouched (15).
        c1 = self.opposition([1, 1, 1], ignore_range=3)
        c2 = Card(self.right, dict(id="s2", name="二槽技", cost=0,
                                   dice=[dict(type="slash", level=1, calc_formula="15", entries=[])]), self.enemy)
        c3 = Card(self.right, dict(id="s3", name="三槽技", cost=0,
                                   dice=[dict(type="slash", level=1, calc_formula="20", entries=["5物理"])]), self.enemy)
        c4 = Card(self.right, dict(id="s4", name="四槽技", cost=0,
                                   dice=[dict(type="slash", level=1, calc_formula="15", entries=[])]), self.enemy)
        self.game.place_in_duel(1, self.cards["刻刃风暴"], 0)
        for idx, foe_card in enumerate((c1, c2, c3, c4)):
            self.game.place_in_duel(2, foe_card, idx)
        self.start_duel(lambda _: "pay")
        self.assertEqual((self.enemy.hp, ally_enemy.hp), (97, 97))
        self.assertEqual((self.enemy.rule_state.get("裂伤爆发增幅"), ally_enemy.rule_state.get("裂伤爆发增幅")), (2, 2))
        self.assertEqual(c2.instantiated_dice[0].final_score, 3)
        self.assertEqual(c3.state, c3.state.NEGATED)
        self.assertIsNone(c3.instantiated_dice)
        self.assertEqual(self.actor.statuses.get("PlumeFinale"), 1)
        self.assertEqual(c4.instantiated_dice[0].final_score, 15)

        # Verify pre-ceil multiplication precision and one-shot reset on burst:
        # 3.00 * (1 + 20%) = 3.60 -> 4, then resets to 0%; 5.00 * (1 + 20%) = 6.000 -> 6 (exact integer boundary).
        self.enemy.rule_state["裂伤存伤"] = 300
        self.status(self.enemy, "Wound", 25)
        self.assertEqual(self.enemy.hp, 93)
        self.assertEqual(self.enemy.rule_state.get("裂伤爆发增幅"), 0)
        self.enemy.rule_state["裂伤存伤"] = 300
        self.status(self.enemy, "Wound", 25)
        self.assertEqual(self.enemy.hp, 90)

        ally_enemy.rule_state["裂伤存伤"] = 500
        self.status(ally_enemy, "Wound", 25)
        self.assertEqual(ally_enemy.hp, 91)

    def test_storm_second_die_grants_end_only_when_a_skill_is_actually_negated(self):
        # Empty slot +2 gives 0 羽流·终; if enemy later places into slot +2 before it starts, it gets negated and awards 1 羽流·终.
        self.status(self.actor, "Inscription", 3)
        self.game.place_in_duel(1, self.cards["刻刃风暴"], 0)
        self.game.place_in_duel(2, self.opposition([1, 1, 1], ignore_range=3), 0)
        self.start_duel(lambda _: "pay")
        self.assertNotIn("PlumeFinale", self.actor.statuses)

        # Dynamic placement into locked slot +2 during combat before slot +2 resolves:
        self.setUp()
        self.status(self.actor, "Inscription", 3)
        late_card = Card(self.right, dict(id="late", name="后补技", cost=0,
                                          dice=[dict(type="slash", level=1, calc_formula="10", entries=["2物理"])]), self.enemy)
        self.right.cardspace.hand.add_card(late_card)
        filler = Card(self.left, dict(id="f2", name="二槽占位", cost=0,
                                      dice=[dict(type="evade", level=1, entries=[])]), self.actor)
        # At end of duel 1, enemy places late_card into slot index 2 (duel 3).
        self.ctx.register_entries(self.enemy, [{
            "trigger": "on_duel_end",
            "turn_limit": {"key": "补三槽", "count": 1},
            "operation": lambda ctx: ctx.game.place_in_duel(2, late_card, 2),
        }])
        self.game.place_in_duel(1, self.cards["刻刃风暴"], 0)
        self.game.place_in_duel(2, self.opposition([1, 1, 1], ignore_range=3), 0)
        self.game.place_in_duel(1, filler, 1)
        self.start_duel(lambda _: "pay")
        self.assertEqual(late_card.state, late_card.state.NEGATED)
        self.assertEqual(self.actor.statuses.get("PlumeFinale"), 1)
        self.assertEqual(self.actor.hp, 12)

    def test_narrow_loss_to_draw(self):
        self.status(self.actor,'PlumeBalance',2)
        with patch.object(self.game.rng,'randint',return_value=1):
            self.fight('铭刻闪动',[4,5],ignore_range=3)
        results=[tuple(row[4] for row in e['sides']) for k,e in self.events if k=='clash_scored']
        self.assertEqual(results,[('draw','draw'),('lose','win')])


    def test_paid_response_follows_the_actual_redirected_target(self):
        teammate = Character(dict(id='ally',name='队友',rank='NORMAL',max_hp=40,skills=[]),self.left)
        self.left.characters.append(teammate)
        ally_card=Card(self.left,dict(id='ally_skill',name='队友技能',cost=0,
                         dice=[dict(type='evade',level=1)]),teammate)
        attack=self.opposition([100])
        attack.dice[0]['entries']=['3物理',dict(trigger='before_dice_pair',operation={'op':'program',
            'code':['$event.die','$player','OPPONENT',{'field':'characters'},'FIRST','ROUTE_DIE_ATTACK']})]
        self.status(self.actor,'Inscription',4)
        self.game.place_in_duel(1,ally_card,0)
        self.game.place_in_duel(2,attack,0)
        self.game.reveal_cards()
        self.game.pipeline.start_duel_combat()
        self.run_duel(lambda _:'counter')
        self.assertEqual(self.actor.hp,12)
        self.assertEqual(self.actor.turn_state.get('闪回识破次数'),1)
        self.assertEqual(self.enemy.statuses.get('Wound'),2)

    def test_riposte_replaces_a_teammate_and_spends_no_marks_as_a_payment(self):
        teammate = Character(dict(id='ally',name='队友',rank='NORMAL',max_hp=40,skills=[]),self.left)
        self.left.characters.append(teammate)
        old=Card(self.left,dict(id='old',name='旧牌',cost=0,dice=[]),teammate)
        self.game.place_in_duel(1,old,0)
        card=self.cards['羽流剑反']
        self.left.cardspace.draw.move_card_to(card,self.left.cardspace.hand)
        move=next(o for o in self.game.special.options(self.left) if o.kind=='replace' and o.target_card is old)
        self.game.special.apply(self.left,move)
        self.assertIn(old,self.left.cardspace.hand.content)
        self.assertFalse(card.get_current_die(self.game).reverses_clash)
        foe=self.opposition([0,0,0],ignore_range=3)
        self.game.place_in_duel(2,foe,0)
        self.game.reveal_cards()
        self.game.pipeline.start_duel_combat()
        self.run_duel()
        self.assertEqual(self.actor.statuses['Inscription'],2)
        self.assertFalse(any(k=='status_spent' and e['name']=='Inscription' for k,e in self.events))
        self.assertTrue(all(s[0][2]%4==0 for k,e in self.events if k=='clash_scored' for s in [e['sides']]))

    def test_counter_stance_shared_action_budget_and_personal_fee(self):
        self.status(self.actor,'PlumeCounter',3)
        self.ctx.dispatch_pipeline('on_turn_start')
        self.assertEqual(self.actor.available_cost,4)
        self.assertEqual(self.actor.ability_effects['PlaceOrReplaceCard'],2)
        for key in ['place','replace']:
            self.assertEqual(self.actor.ability_permission(key),'PlaceOrReplaceCard')
            self.assertTrue(self.actor.spend_ability_effect(self.actor.ability_permission(key)))
        self.assertIsNone(self.actor.ability_permission('place'))

    def test_probe_unlocks_only_after_an_actual_non_win(self):
        for score, unlocked in [(100,True),(-100,False)]:
            self.setUp()
            card=self.fight('试探交锋',[score]*4)
            self.assertEqual(bool(card.use_state.get('激活剩余骰子')),unlocked)
            self.assertEqual(sum(k=='clash_scored' for k,_ in self.events),4 if unlocked else 2)



    def test_piercing_repeat_spends_all_and_caps_end_bonus(self):
        self.status(self.actor, "Inscription", 7)
        self.status(self.actor, "PlumeFinale", 5)
        self.fight("片羽穿空", [-100, 1000, -100], choose=lambda _: "pay", ignore_range=3)
        self.assertNotIn("Inscription", self.actor.statuses)
        self.assertEqual(self.enemy.hp, 92)
        self.assertEqual(sum(event == "clash_scored" for event, _ in self.events), 3)
        self.assertTrue(any(event == "card_destroyed" for event, _ in self.events))

    def test_guard_stance_sum_and_fractional_payment(self):
        self.status(self.actor, "PlumeMomentum", 5)
        for key in ("PlumePursuit", "PlumeCounter", "PlumeBalance"):
            self.status(self.actor, key, 3)
        card = self.fight("刻刃护卫", choose=lambda _: "pay")
        self.assertEqual(card.level_bonus, 3)
        self.assertEqual(self.actor.statuses["PlumeMomentum"], 5)
        self.assertEqual(self.actor.statuses["Inscription"], 2)
        self.assertEqual(self.enemy.hp, 99)
        self.assertEqual(self.enemy.statuses["Wound"], 2)

    def test_balance_stance_amplifies_debuffs_and_low_cost_wound_synergies(self):
        # Preserve balance stance amplification check via 羽流剑反 (束缚 +2, 限制 +1).
        self.status(self.actor, "PlumeBalance", 3)
        self.fight("羽流剑反")
        self.game.finish_turn()
        self.game.prepare_turn()
        self.assertEqual(self.enemy.statuses.get("Bind"), 3)
        self.assertTrue(any(k == "status_changed" and e["name"] == "Restriction" and e["total"] == 2
                            for k, e in self.events))

        # 铭刻闪动: +1 final score per 8 wound (up to +3) and extra draw at wound >= 16.
        for wounds, expected_score_add, expected_draws in (
            (7, 0, 1),
            (8, 1, 1),
            (15, 1, 1),
            (16, 2, 2),
            (24, 3, 2),
        ):
            with self.subTest(wounds=wounds):
                self.setUp()
                self.status(self.enemy, "Wound", wounds)
                initial_hand = len(self.left.cardspace.hand.content)
                with patch.object(self.game.rng, "randint", return_value=2):
                    card = self.fight("铭刻闪动")
                self.assertEqual([d.final_score for d in card.instantiated_dice],
                                 [2 + 1 + expected_score_add, 2 + 1 + expected_score_add])
                self.assertEqual(len(self.left.cardspace.hand.content) - initial_hand, expected_draws)

        # 刻刃护卫: shield when target wound >= 8 after +1 wound, and +1 pierce damage per 12 wound (max +2) on die 3.
        self.setUp()
        self.status(self.enemy, "Wound", 6)
        self.fight("刻刃护卫", choose=lambda _: "pay")
        # Die 1: 6 -> 7 (<8, 0 shield); Die 2: 7 -> 8 (>=8, +1 shield); Die 3: 8 wound (+0) + 1 mark (+1) = 1 pierce.
        self.assertEqual(self.actor.shield, 1)
        self.assertEqual(self.enemy.hp, 99)

        self.setUp()
        self.status(self.enemy, "Wound", 10)
        self.fight("刻刃护卫", choose=lambda _: None)
        # Die 1: 10 -> 11 (+1 shield); Die 2: 11 -> 12 (+1 shield); Die 3: 12 wound (+1) + 0 mark = 1 pierce.
        self.assertEqual(self.actor.shield, 2)
        self.assertEqual(self.enemy.hp, 99)

        self.setUp()
        self.status(self.enemy, "Wound", 22)
        self.status(self.enemy, "WoundRestraint", 2)
        self.fight("刻刃护卫", choose=lambda _: "pay")
        # Die 1: 22 -> 23 (+1 shield); Die 2: 23 -> 24 (+1 shield); Die 3: 24 wound (+2) + 1 mark = 3 pierce.
        self.assertEqual(self.actor.shield, 2)
        self.assertEqual(self.enemy.hp, 97)

    def test_wound_status_details_and_status_icons_are_projected(self):
        from battle_ui.status_icons import discover_status_visuals

        self.status(self.actor, "PlumePursuit", 1)
        self.status(self.enemy, "Wound", 10)
        die = self.cards["流华幻影"].get_current_die(self.game)
        self.ctx.stack.extend([self.enemy, 5, "normal", "slash"])
        self.ctx.execute_op(OpCode.DAMAGE, damage_die=die)
        snap1 = Displayer(self.game).snapshot()["players"][1]["characters"][0]
        self.assertEqual(snap1["status_details"]["Wound"], ["已存储伤害：1.5", "预计爆发伤害：2"])

        self.fight("刻刃风暴", choose=lambda _: "pay")
        snap2 = Displayer(self.game).snapshot()["players"][1]["characters"][0]
        self.assertEqual(snap2["status_details"]["Wound"],
                         ["已存储伤害：2.4", "下次爆发增幅(%)：20", "预计爆发伤害：3"])

        visuals = discover_status_visuals({self.spec["id"]: self.spec})
        self.assertIn("icon_url", visuals["Wound"])
        self.assertIn("icon_url", visuals["WoundRestraint"])
        for status_name in ("Wound", "WoundRestraint", "Inscription", "FoldedInscription", "PlumeMomentum", "PlumePursuit", "PlumeCounter", "PlumeBalance", "PlumeFinale"):
            self.assertIn("color", visuals[status_name])


    def test_phantom_bonus_follows_the_receipt_when_a_payment_is_reduced(self):
        self.status(self.actor, "Inscription", 6)
        self.ctx.register_entries(self.actor, [{
            "trigger": "BEFORE SPEND_STATUS", "subject": "target",
            "when": [{"left": "$event.status", "op": "eq", "right": "Inscription"}],
            "operation": {"op": "program", "code": [1, "MIN"]},
        }])
        self.fight("流华幻影", [-1] * 3, choose=lambda _: "pay", ignore_range=3)
        self.assertEqual((self.actor.statuses["Inscription"], self.enemy.hp, self.enemy.statuses["Wound"]), (5, 96, 7))

    def test_only_two_paid_response_skills_in_one_turn(self):
        self.status(self.actor, "Inscription", 20)
        self.game.place_in_duel(2, self.opposition([100] * 7), 0)
        self.start_duel(lambda _: "counter")
        flashes = [event for event, data in self.events if event == "skill_used" and data["card"] == "闪回识破"]
        self.assertEqual((len(flashes), self.actor.statuses["Inscription"]), (2, 12))
