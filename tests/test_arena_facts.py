import json
import random
from types import SimpleNamespace
import unittest

from battle_mcp.arena_facts import fact_view, observe_combat
from battle_mcp.engine import ArenaEngine
from battle_ui.match import BattleMatch
from game import Game
from loader import load_characters_from_packs
from models.card import Card, CardState
from models.character import Character
from models.die_response import DieResponse, SkillDieTemplate
from models.duel import DuelSlot
from models.opcode import OpCode
from player.draw_choice import DrawChoice
from player.player import Player


class ArenaFactsTest(unittest.TestCase):
    def setUp(self):
        self.left, self.right = Player(1, "A"), Player(2, "B")
        self.game = Game([self.left, self.right], rng=random.Random(7))
        self.engine = SimpleNamespace(game=self.game)
        observe_combat(self.engine)
        for side in self.game.players:
            for suffix in ("a", "b"):
                actor_id = str(side.side) + suffix
                actor = Character(dict(id=actor_id, name=actor_id, rank="NORMAL",
                                       skills=[], max_hp=50), side)
                side.characters.append(actor)
                actor.independent_cost = 1
            side.max_cost = 10
        self.game.turn_number = 1
        self.game.first_player = self.left
        self.game.cards_revealed = True
        self.slot = DuelSlot(self.game)
        self.game.duelspace.append_new_duel(self.slot)

    def card(self, player, *, cost=2, faces=None):
        if faces is None:
            faces = [dict(type="slash", level=1, roll_max=1, entries=["2"])]
        card = Card(player, dict(id="same", name="same", cost=cost, dice=faces), player.characters[0])
        card.state = CardState.PLACED_FACE_UP
        return card

    def view(self, side=1, frame=None):
        data = fact_view(self.engine, side, frame or {}, [], {})
        json.dumps(data, allow_nan=False)
        return data

    def play(self):
        self.game.pipeline.start_duel_combat()
        for _ in range(300):
            if not self.game.pipeline.in_duel_phase:
                return
            self.game.next_step()
            yield self.view()
        self.fail("combat did not complete")

    def test_visible_plans_do_not_materialize_dice_or_disclose_unseen_cards(self):
        visible = self.card(self.left, faces=[dict(type="skip"), dict(type="slash", level=2)])
        hidden = self.card(self.right)
        concealed = self.card(self.right)
        concealed.state = CardState.PLACED_FACE_DOWN
        self.left.cardspace.hand.add_card(visible)
        self.right.cardspace.hand.add_card(hidden)
        self.slot.add_content(2, concealed)
        for _ in range(2):
            self.left.cardspace.draw.add_card(self.card(self.left))
        draw = self.game.pending_draw = DrawChoice.from_deck(self.left, 1, 1)
        self.engine._draw_candidate_keys = lambda choice: {"private-key": choice.candidates[0]}
        candidate = draw.candidates[0]
        frame = {"draw_select": {"side": 1, "candidates": [{"id": "same", "instance_id": candidate.instance_id}]}}
        view = self.view(1, frame)
        self.assertEqual(set(view["cards"]), {str(visible.instance_id), str(draw.candidates[0].instance_id)})
        self.assertEqual([row["position"] for row in view["cards"][str(visible.instance_id)]["planned_faces"]], [2])
        self.assertIsNone(visible.instantiated_dice)
        self.assertEqual(view["cards"][str(candidate.instance_id)]["action_key"], "private-key")
        self.assertEqual(self.view(None)["cards"], {})
        self.assertEqual(set(self.view(2, frame)["cards"]), {str(hidden.instance_id), str(concealed.instance_id)})
        self.assertEqual(view, self.view(1, frame))

    def test_seat_prompt_keys_are_exactly_the_keys_accepted_by_the_real_engine(self):
        roster = [actor["id"] for actor in load_characters_from_packs() if actor["rank"] == "NORMAL"]
        engine = ArenaEngine([roster[:3], roster[3:6]], seed=7)
        for _ in range(20):
            if engine.required_sides():
                break
            engine.advance()
        self.assertEqual(engine._mode(), "draw_select")
        side, = engine.required_sides()
        frame = engine.state(side)
        prompt = frame["draw_select"]
        rows = prompt["candidates"]
        self.assertTrue(rows)
        mine = fact_view(engine, side, frame, engine.options(side), {})["cards"]
        other = fact_view(engine, 3 - side, engine.state(3 - side), [], {})["cards"]
        keys = []
        for row in rows:
            instance = str(row["instance_id"])
            self.assertNotIn(instance, other)
            self.assertEqual(mine[instance]["action_key"], row["action_key"])
            keys.append(mine[instance]["action_key"])
        engine.draw_bottom(side, keys[:prompt["discard_count"]])
        after = fact_view(engine, side, engine.state(side), [], {})["cards"]
        self.assertTrue(all(str(c["instance_id"]) in after for c in rows[prompt["discard_count"]:]))
        self.assertTrue(all(str(c["instance_id"]) not in after for c in rows[:prompt["discard_count"]]))

    def test_response_copy_never_publishes_original_hand_instance(self):
        attack = self.card(self.left)
        self.slot.add_content(1, attack)
        private = self.card(self.right, faces=[dict(type="block", level=2), dict(type="slash", level=3)])
        self.right.cardspace.hand.add_card(private)
        target = self.right.characters[0]
        target.reserved_dice.append(DieResponse(SkillDieTemplate.capture(private, 1),
                                                "before_one_sided_attack", 1, None, "use", 1))
        responses = []
        for frame in self.play():
            self.assertNotIn(str(private.instance_id), frame["cards"])
            for lane in frame["lanes"]:
                if not lane["response"]:
                    continue
                responses.append(lane["instance_id"])
                self.assertEqual(frame["cards"][lane["instance_id"]]["character_id"], target.id)
                own = self.view(2)["cards"]
                self.assertEqual(len(own[str(private.instance_id)]["planned_faces"]), 2)
                self.assertEqual(len(own[lane["instance_id"]]["planned_faces"]), 1)
        self.assertEqual(len(set(responses)), 1)
        self.assertNotIn(private.instance_id, {e.get("instance_id") for e in self.view()["events"]})

    def test_repeated_die_and_individual_hit_recipients_share_one_receipt(self):
        card = self.card(self.left)
        self.slot.add_content(1, card)
        die = card.get_current_die(self.game, register=False)
        die.request_repeat()
        die.queued_hits.append(("full", None, self.right.characters[1]))
        plan = self.view()["cards"][str(card.instance_id)]["planned_faces"]
        self.assertEqual([(f["position"], f["is_repeat"]) for f in plan], [(1, False), (1, True)])
        snapshots = list(self.play())
        events = snapshots[-1]["events"]
        receipts = [e for e in events if e["kind"] == "skill_payment"]
        self.assertEqual(len(receipts), 1)
        self.assertEqual(receipts[0]["payment"]["personal_paid"], 1)
        self.assertEqual(receipts[0]["payment"]["common_paid"], 1)
        hits = [e for e in events if e["kind"] == "hit"]
        self.assertEqual([e["target_id"] for e in hits], ["2a", "2b", "2a"])
        self.assertEqual({e["use_id"] for e in hits}, {receipts[0]["use_id"]})
        self.assertEqual(len({e["hit_id"] for e in hits}), 3)
        self.assertEqual(len({e["die_id"] for e in hits}), 2)
        self.assertEqual(len({e["roll_id"] for e in hits}), 2)
        self.assertTrue(any(lane.get("hit_target_id") == "2b" for s in snapshots for lane in s["lanes"]))
        damage = [e for e in events if e["kind"] == "damage_settled"]
        self.assertEqual([(e["hit_id"], e["target_id"]) for e in damage],
                         [(e["hit_id"], e["target_id"]) for e in hits])
        self.assertEqual(self.view(2)["events"], events)

    def test_same_value_reroll_keeps_die_identity_and_only_changes_one_roll(self):
        for player in self.game.players:
            self.slot.add_content(player.side, self.card(player))
        self.game.pipeline.pause_on_clash_scores = True
        changed = False
        for current in self.play():
            if self.game.last_step != ("clash_scores_ready", "clash_scores_ready"):
                continue
            pair = self.game.pipeline.current_clash_pair
            die = pair.dice_dict[1]
            with self.game.context.binding(clash_pair=pair):
                self.assertTrue(self.game.context.eval_block([die, OpCode.REROLL_DIE]))
            after = self.view()
            before_a, before_b = current["lanes"]
            after_a, after_b = after["lanes"]
            self.assertEqual(before_a["die_id"], after_a["die_id"])
            self.assertEqual(before_a["rolled_value"], after_a["rolled_value"])
            self.assertNotEqual(before_a["roll_id"], after_a["roll_id"])
            self.assertEqual(before_b, after_b)
            self.assertEqual(after["events"][-1]["kind"], "die_rerolled")
            changed = True
        self.assertTrue(changed)
        outcomes = [e["result"] for e in self.view()["events"] if e["kind"] == "clash_scored"]
        self.assertEqual(outcomes, ["draw", "draw"])

    def test_same_printed_card_on_two_lanes_and_second_use_in_later_slot(self):
        first = self.card(self.left)
        rear = self.card(self.left)
        self.slot.add_content(1, first)
        self.slot.add_rear_content(1, rear)
        self.slot.add_content(2, self.card(self.right))
        list(self.play())
        rows = [e for e in self.view()["events"] if e["kind"] == "skill_payment" and e["side"] == 1]
        self.assertEqual({e["lane"] for e in rows}, {"front", "rear"})
        self.assertEqual(len({e["use_id"] for e in rows}), 2)
        first.reset_for_draw()
        first.state = CardState.PLACED_FACE_UP
        second = DuelSlot(self.game)
        self.game.duelspace.append_new_duel(second)
        second.add_content(1, first)
        list(self.play())
        paid = [e for e in self.view()["events"]
                if e["kind"] == "skill_payment" and e["instance_id"] == first.instance_id]
        self.assertEqual([e["duel_number"] for e in paid], [1, 2])
        self.assertNotEqual(paid[0]["use_id"], paid[1]["use_id"])

    def test_bounded_log_ignores_private_facts_and_is_not_drained_by_views(self):
        self.game.context.record("hidden_card_replaced", new_card_name="private")
        for _ in range(240):
            self.left.characters[0].record("shield_balance", field="shield", before=1, after=0)
        view = self.view()
        self.assertEqual(view["seq"], 240)
        self.assertLess(len(view["events"]), 240)
        self.assertEqual(view, self.view())
        self.assertEqual(view["events"][-1]["seq"], view["seq"])

    def _host_combat(self, *, observed=True):
        self.engine = ArenaEngine(seed=9) if observed else BattleMatch(seed=9)
        self.game = self.engine.game
        self.left, self.right = self.game.players
        self.game.turn_number = 1
        self.game.first_player = self.left
        self.game.cards_revealed = True
        self.game.context.record("turn_opened", number=1)
        for player in self.game.players:
            player.max_cost = 10
        self.slot = DuelSlot(self.game)
        self.game.duelspace.append_new_duel(self.slot)

    def _host_steps(self):
        self.game.pipeline.start_duel_combat()
        for _ in range(300):
            if not self.game.pipeline.in_duel_phase or self.game.is_over:
                return
            nodes = self.game.next_step()
            if not self.game.is_over and isinstance(nodes, tuple):
                self.engine._combat_stop(nodes)
            yield nodes
        self.fail("host combat did not complete")

    def test_fx_pair_batches_initial_roll_and_replays_only_the_rerolled_die(self):
        self._host_combat()
        for player in self.game.players:
            self.slot.add_content(player.side, self.card(player))
        for nodes in self._host_steps():
            if nodes == ("clash_scores_ready", "clash_scores_ready"):
                pair = self.game.pipeline.current_clash_pair
                with self.game.context.binding(clash_pair=pair):
                    for _ in range(2):
                        self.assertTrue(self.game.context.eval_block([pair.dice_dict[1], OpCode.REROLL_DIE]))
        effects = self.engine.presentation.events
        rolls = [e for e in effects if e["kind"] == "dice_roll"]
        self.assertEqual([len(e["sides"]) for e in rolls], [2, 1, 1])
        self.assertTrue(all(e["reroll"] for e in rolls[1:]))
        self.assertEqual(len({e["sides"][0]["roll_id"] for e in rolls}), 3)
        self.assertEqual(len({e["sides"][0]["die_id"] for e in rolls}), 1)
        clash, = [e for e in effects if e["kind"] == "dice_clash"]
        self.assertTrue(clash["already_rolled"])
        self.assertEqual(clash["sides"][0]["roll_id"], rolls[-1]["sides"][0]["roll_id"])
        self.assertEqual(clash["sides"][1]["roll_id"], rolls[0]["sides"][1]["roll_id"])
        self.assertEqual({r["roll_id"] for e in rolls for r in e["sides"]},
                         {e["roll_id"] for e in self.view()["events"] if e["kind"] in ("die_rolled", "die_rerolled")})

    def test_fx_repeated_hits_keep_position_order_and_lethal_receipt(self):
        self._host_combat()
        attack = self.card(self.left, faces=[dict(type="skip"),
                                           dict(type="slash", level=1, entries=["2"])])
        attack.advance_die()
        self.slot.add_content(1, attack)
        target = self.right.characters[0]
        target.hp = 3
        die = attack.get_current_die(self.game, register=False)
        die.queued_hits.append(("full", None, target))
        seen = {}
        for _ in self._host_steps():
            for event in self.engine.presentation.events:
                self.assertEqual(seen.setdefault(event["seq"], json.dumps(event)), json.dumps(event))
        effects = self.engine.presentation.events
        strikes = [e for e in effects if e["kind"] == "combat_strike"]
        hits = [e for e in self.view()["events"] if e["kind"] == "hit"]
        self.assertFalse(target.is_alive)
        self.assertEqual([e["hit_index"] for e in strikes], [1, 2])
        self.assertEqual([e["position"] for e in strikes], [2, 2])
        self.assertEqual([e["hit_id"] for e in strikes], [e["hit_id"] for e in hits])
        self.assertEqual(len({e["roll_id"] for e in strikes}), 1)
        self.assertEqual([e["kind"] for e in effects if e["kind"] in ("dice_roll", "combat_strike", "damage")],
                         ["dice_roll", "combat_strike", "damage", "combat_strike", "damage"])

    def test_unobserved_match_keeps_existing_roll_and_strike_protocol(self):
        self._host_combat(observed=False)
        self.slot.add_content(1, self.card(self.left))
        list(self._host_steps())
        self.assertFalse(hasattr(self.game, "_arena_facts"))
        self.assertEqual([e["kind"] for e in self.engine.presentation.events
                          if e["kind"] in ("dice_roll", "combat_strike", "damage")],
                         ["dice_roll", "combat_strike", "damage"])
