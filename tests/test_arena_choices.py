"""Check projected commands against the real fixed-seat room and native continuations."""
import io
import json
import unittest
from contextlib import redirect_stdout
from itertools import count

from battle_mcp.arena_choices import reservation_view
from battle_mcp.room import Room
from battle_mcp.transport import _dispatch_ws_command
from entry.entry import Entry
from models.card import Card
from models.opcode import OpCode


class ArenaChoiceTests(unittest.TestCase):
    def start(self, roster=("nova_lin_qiu", "waa_lake"), seed=4, *, inline=False):
        self.enterContext(redirect_stdout(io.StringIO()))
        self.room = Room(roster, seed=seed, start_immediately=not inline)
        self.addCleanup(self.room.close)
        if inline:
            for side in (1, 2):
                self.room.ready(side, self.room.observe(side)["revision"], "ready", canvas=True)
        self.game = self.room.engine.game
        self.requests = count()

    def decision(self, side):
        state = self.room.canvas_state(side)
        result = state["arena"]["decision"]
        self.assertEqual([i["id"] for i in result["items"] if (i["command"] or {}).get("cmd") == "act"],
                         [m["id"] for m in state["options"]])
        self.assertEqual(len({i["id"] for i in result["items"]}), len(result["items"]))
        return json.loads(json.dumps(result))

    def submit(self, side, command):
        _dispatch_ws_command(self.room, side, False, {
            **command, "request_id": str(next(self.requests)), "revision": self.room.canvas_state(side)["revision"],
        })

    def invoke(self, actor, code, **event):
        entry = Entry.from_spec(actor, {"trigger": "test_choice", "operation": {"op": "program", "code": code}})
        with self.game.context.binding(source=actor, side=actor.player.side, **event):
            self.game.context._invoke(entry)

    def test_deck_order_is_private_and_preserved(self):
        self.start([["plan_b_annolin", "plan_b_heris", "plan_b_heck"], ["waa_lake"]])
        view = self.decision(1)
        self.assertEqual((view["source"], view["required"], view["ordered"]), ("selection", True, True))
        self.assertEqual((view["min"], view["max"]), (2, 2))
        self.assertFalse(self.decision(2)["items"])
        self.assertFalse(self.decision(None)["items"])
        self.assertFalse(self.game.players[0].cardspace.hand.content)
        self.assertTrue(all(i["target"]["zone"] == "draw" and i["command"] is None for i in view["items"]))
        ordered = view["items"][1::-1]
        self.submit(1, {**view["command"], "card_ids": [i["id"] for i in ordered]})
        self.assertEqual([c.id for c in self.game.players[0].cardspace.draw.content[-2:]],
                         [i["card"]["id"] for i in ordered])

    def test_draw_then_discard_resumes_and_revalidates_outstanding_choices(self):
        self.start()
        actor = self.game.players[0].characters[0]
        zones = actor.player.cardspace
        size = len(zones.hand.content)
        discard = ["$player.cardspace.hand.content", {"literal": {
            "then": {"op": "program", "code": ["$player", "$event.chosen_card", "DISCARD"]},
        }}, "CHOOSE_CARD"]
        self.invoke(actor, ["$player", 3, "DRAW", *discard, *discard])
        view = self.decision(1)
        self.assertEqual(len(view["items"]), size + 3)
        self.assertEqual((view["source"], view["min"], view["max"]), ("selection", 1, 1))
        self.assertFalse(self.decision(2)["items"])
        self.assertTrue(all(m["target"]["zone"] == "hand" for m in view["items"]))
        pick = view["items"][-1]
        self.submit(1, pick["command"])
        self.assertEqual(zones.delayed_discard.content[-1].id, pick["card"]["id"])
        following = self.decision(1)
        self.assertNotEqual(view["id"], following["id"])
        self.assertEqual(len(following["items"]), size + 2)
        with self.assertRaises(ValueError):
            self.submit(1, pick["command"])
        self.submit(1, following["items"][0]["command"])
        self.assertIsNone(self.game.special.decision_owner)

    def test_a_live_die_hit_offers_discounted_uses_to_its_owner_only(self):
        self.start(seed=8)
        for _ in range(12):
            side, = self.room.engine.required_sides()
            view = self.decision(side)
            if view["source"] == "selection":
                break
            move = next((m for m in view["items"] if m["kind"] == "place"
                         and m["source"]["id"] == "lin_qiu_surprise"), None)
            self.submit(side, (move or next(m for m in view["items"] if m["group"] == "end"))["command"])
        self.assertEqual(side, 1)
        self.assertEqual(view["source"], "selection")
        self.assertEqual(view["prompt"]["die_position"], 3)
        self.assertFalse(self.decision(2)["items"])
        choice = next(m for m in view["items"] if m["group"] == "choose")
        self.assertEqual(choice["preview"]["discount"], 2)
        self.assertEqual(choice["target"]["zone"], "hand")
        self.submit(1, choice["command"])
        self.assertIsNone(self.game.special.decision_owner)

    def test_an_effect_can_ask_the_other_seat_to_select_its_own_hand(self):
        self.start()
        actor, target = (p.characters[0] for p in self.game.players)
        self.invoke(actor, ["$player", "OPPONENT", "hand", "ZONE_CARDS", {"literal": {
            "chooser": "target", "then": {"op": "program", "code": [
                "$event.chosen_card.player", "$event.chosen_card", "DISCARD",
            ]},
        }}, "CHOOSE_CARD"], target=target)
        self.assertFalse(self.decision(1)["items"])
        answer = self.decision(2)["items"][0]
        self.assertEqual(answer["target"]["side"], 2)
        self.submit(2, answer["command"])
        self.assertEqual(target.player.cardspace.delayed_discard.content[-1].id, answer["card"]["id"])

    def test_same_slot_concealed_targets_are_distinct_without_card_identities(self):
        self.start()
        actor, target = (p.characters[0] for p in self.game.players)
        cards = target.skills[:2]
        for c in cards:
            self.assertTrue(self.game.place_in_duel(2, c, 0))
        self.invoke(actor, ["BOARD_SLOTS", ["$event.item", "$event.target.player.side", "SLOT_CARDS"],
                           "MAP", "FLATTEN", {"literal": {
            "optional": True, "then": {"op": "program", "code": ["$event.chosen_card", "DESTROY"]},
        }}, "CHOOSE_CARD"], target=target)
        view = self.decision(1)
        first, second, skip = view["items"]
        self.assertEqual([m["target"]["position"] for m in (first, second)], [1, 2])
        self.assertEqual(skip["group"], "decline")
        for c in cards:
            self.assertNotIn(c.id, str(view))
            self.assertNotIn(c.name, str(view))
        self.submit(1, second["command"])
        self.assertTrue(cards[1].destroyed)
        self.assertFalse(cards[0].destroyed)

    def test_option_then_actor_uses_only_fresh_move_ids(self):
        self.start()
        actor, enemy = (p.characters[0] for p in self.game.players)
        hp = enemy.hp
        choose = {"title": "选人", "then": {"op": "program", "code": [
            "$event.chosen_character", 2, "normal", "none", "DAMAGE",
        ]}}
        branch = {"id": "mark", "label": "标记", "then": {"op": "program", "code": [
            "$player", "OPPONENT", {"field": "characters"}, {"literal": choose}, "CHOOSE_CHARACTER",
        ]}}
        self.invoke(actor, [{"literal": {"options": [branch]}}, "CHOOSE_OPTION"])
        option, = self.decision(1)["items"]
        self.assertEqual(option["target"], {"type": "option", "id": "mark"})
        self.submit(1, option["command"])
        character, = self.decision(1)["items"]
        self.assertEqual((character["target"]["type"], character["target"]["id"]), ("character", enemy.id))
        self.submit(1, character["command"])
        self.assertEqual(enemy.hp, hp - 2)

    def test_stage_and_retract_use_the_seat_target_list(self):
        self.start(("emyake_lin_yu", "lan_qing"), seed=37)
        if self.game.placing.side == 2:
            self.submit(2, next(i["command"] for i in self.decision(2)["items"] if i["kind"] == "end"))
        items = self.decision(1)["items"]
        self.submit(1, next(i["command"] for i in items if i["group"] == "claim"))
        stage = next(i for i in self.decision(1)["items"] if i["group"] == "stage"
                     and i["target"]["type"] == "character")
        self.assertEqual(stage["target"]["side"], 2)
        self.assertEqual(stage["source"]["id"], stage["command"]["card_id"])
        self.assertEqual(stage["target"]["id"], stage["command"]["target"]["id"])
        self.submit(1, stage["command"])
        unstage = next(i for i in self.decision(1)["items"] if i["group"] == "unstage")
        self.assertEqual(stage["source"], unstage["source"])
        self.assertEqual((unstage["target"]["kind"], unstage["target"]["number"]), ("draft", 1))
        self.submit(1, unstage["command"])
        self.assertTrue(any(i["source"] == stage["source"] and i["group"] == "stage"
                            for i in self.decision(1)["items"]))
        self.submit(1, next(i["command"] for i in self.decision(1)["items"] if i["group"] == "claim"))
        self.assertFalse(self.room.canvas_state(1)["pre_reveal_claimed"])

    def test_stage_claims_initiative_and_commits_only_at_the_matching_window(self):
        self.start(("emyake_lin_yu", "lan_qing"), seed=37)
        if self.game.placing.side == 2:
            self.submit(2, next(i["command"] for i in self.decision(2)["items"] if i["kind"] == "end"))
        stage = next(i for i in self.decision(1)["items"] if i["group"] == "stage"
                     and i["target"]["type"] == "character")
        self.submit(1, stage["command"])
        self.assertFalse(any(i["group"] == "commit" for i in self.decision(1)["items"]))
        self.submit(1, next(i["command"] for i in self.decision(1)["items"] if i["kind"] == "end"))
        for _ in range(2):
            other = next((i for i in self.decision(2)["items"] if i["group"] == "end"), None)
            if not other:
                break
            self.submit(2, other["command"])
        mine = self.decision(1)["items"]
        self.assertIn("commit", [i["group"] for i in mine])
        commit = next(i for i in mine if i["group"] == "commit")
        self.submit(1, commit["command"])
        self.assertFalse(self.room.canvas_state(1)["pre_reveal_plan"])

    def test_ability_has_a_character_source_and_distinct_hand_targets(self):
        self.start(inline=True)
        actor = self.game.players[0].characters[0]
        actor.data = {**actor.data, "actions": [{
            "id": "deduce_discard", "name": "弃置", "window": "placement", "target": "own_hand",
            "operation": {"op": "program", "code": ["$player", "$event.target", "DISCARD"]},
        }]}
        moves = [m for m in self.decision(1)["items"] if (m["source"] or {}).get("ability_id") == "deduce_discard"]
        self.assertGreater(len(moves), 1)
        self.assertTrue(all(m["source"]["type"] == "character" and m["target"]["zone"] == "hand" for m in moves))
        self.assertEqual((moves[0]["source"]["name"], moves[0]["source"]["side"]), (actor.name, 1))
        self.submit(1, moves[-1]["command"])
        self.assertEqual(self.game.players[0].cardspace.delayed_discard.content[-1].id, moves[-1]["card"]["id"])

    def test_active_ability_addresses_concealed_cards_by_position_only(self):
        self.start(inline=True)
        actor, target = (p.characters[0] for p in self.game.players)
        actor.data = {**actor.data, "actions": [{
            "id": "mark", "name": "指定", "window": "placement", "target": "enemy_facedown",
            "operation": {"op": "program", "code": ["$event.target", "DESTROY"]},
        }]}
        for card in target.skills[:2]:
            self.assertTrue(self.game.place_in_duel(2, card, 0))
        rows = [i for i in self.decision(1)["items"] if (i["source"] or {}).get("ability_id") == "mark"]
        self.assertEqual([i["target"]["position"] for i in rows], [1, 2])
        for item in rows:
            self.assertEqual((item["source"]["side"], item["target"]["side"]), (1, 2))
            self.assertIsNone(item["card"])
            self.assertNotIn("instance_id", item["target"])
            self.assertNotIn("id", item["target"])
        self.submit(1, rows[1]["command"])
        self.assertTrue(target.skills[1].destroyed)

    def test_board_slot_responds_through_the_same_option_contract(self):
        self.start()
        caster = self.game.players[0].characters[0]
        for n, card in enumerate(caster.skills[:2]):
            self.assertTrue(self.game.place_in_duel(1, card, n))
        self.invoke(caster, ["$self", "BOARD_SLOTS", ["$self", "Burn", 1, "STATUS"], "CHOOSE_SLOT"])
        view = self.decision(1)
        self.assertEqual([i["target"]["number"] for i in view["items"]], [1, 2])
        self.assertTrue(all(i["target"]["type"] == "slot" for i in view["items"]))
        self.submit(1, view["items"][-1]["command"])
        self.assertIsNone(self.game.special.decision_owner)

    def test_replace_targets_same_name_copies_by_instance(self):
        self.start(inline=True)
        actor = self.game.players[0].characters[0]
        actor.turn_duel_bonus += 2
        first, incoming = actor.player.cardspace.hand.content[:2]
        incoming.data = {**incoming.data, "anytime_replace": True}
        second = Card(actor.player, first.printed_data, actor)
        actor.skills.append(second)
        for card in (first, second):
            self.assertTrue(self.game.place_in_duel(1, card, 0))
        moves = [i for i in self.decision(1)["items"] if i["group"] == "replace"
                 and i["source"]["id"] == incoming.id]
        self.assertEqual([m["target"]["instance_id"] for m in moves], [first.instance_id, second.instance_id])
        self.submit(1, moves[1]["command"])
        self.assertIn(second, actor.player.cardspace.hand.content)
        self.assertNotIn(first, actor.player.cardspace.hand.content)

    def test_each_method_quotes_the_permission_the_command_actually_spends(self):
        for kind in ("place", "special_place"):
            with self.subTest(kind=kind):
                self.start(inline=True)
                p = self.game.placing
                card = p.cardspace.hand.content[0]
                card.character.add_ability_effect("PlaceOrReplaceCard", 2)
                remaining = self.game.placement_capacity - self.game.placed_this_window
                rows = {i["kind"]: i for i in self.decision(p.side)["items"]
                        if i["group"] == "place" and i["source"].get("instance_id") == card.instance_id}
                self.assertEqual(rows["place"]["target"], rows["special_place"]["target"])
                self.assertEqual(rows["place"]["method"]["costs"], [
                    dict(pool="window", name="常规置卡", available=remaining, amount=1)])
                cost, = rows["special_place"]["method"]["costs"]
                self.assertEqual((cost["pool"], cost["id"], cost["available"], cost["amount"]),
                                 ("ability", "PlaceOrReplaceCard", 2, 1))
                self.submit(p.side, rows[kind]["command"])
                self.assertEqual(card.character.ability_effects["PlaceOrReplaceCard"], 2 - int(kind == "special_place"))
                self.assertIn(card, self.game.duelspace.space[0].get_content(p.side))

    def test_same_place_intent_can_be_regular_or_immediate_and_front_or_rear(self):
        self.start(inline=True)
        p = self.game.placing
        front, rear = p.cardspace.hand.content[:2]
        rear.character.turn_duel_bonus += 1
        rear.data = {**rear.data, "rear_duel": True, "anytime_play": ["place", "rear_duel"]}
        self.assertTrue(self.game.place_in_duel(p.side, front, 0))
        rows = [m for m in self.decision(p.side)["items"] if m["group"] == "place"
                and m["source"]["id"] == rear.id]
        self.assertEqual({m["kind"]: m["target"]["lane"] for m in rows},
                         {"place": "front", "special_place": "front",
                          "place_rear": "rear", "special_place_rear": "rear"})
        for item in rows:
            self.assertEqual(len(item["method"]["costs"]), int(not item["kind"].startswith("special_")))
        self.submit(p.side, next(m["command"] for m in rows if m["kind"] == "special_place_rear"))
        self.assertIn(rear, self.game.duelspace.space[0].get_rear_content(p.side))

    def test_default_placement_fills_an_interior_hole_without_mutating_the_legal_move(self):
        self.start()
        p = self.game.placing
        front, later, play = p.cardspace.hand.content[:3]
        front.character.turn_duel_bonus += 3
        self.assertTrue(self.game.place_in_duel(p.side, front, 0))
        self.assertTrue(self.game.place_in_duel(p.side, later, 2))
        move = next(m for m in self.decision(p.side)["items"] if m["kind"] == "place"
                    and m["source"]["id"] == play.id)
        self.assertEqual(move["target"], {"type": "slot", "kind": "regular", "side": p.side,
                                          "zone": "board", "lane": "front", "number": 2})
        self.assertNotIn("duel_number", next(m for m in self.room.canvas_state(p.side)["options"]
                                             if m["id"] == move["id"]))
        self.submit(p.side, move["command"])
        self.assertIn(play, self.game.duelspace.space[1].get_content(p.side))

    def test_mirror_character_choices_use_the_actual_candidate_seat(self):
        self.start(("plan_b_annolin", "plan_b_annolin"))
        actor, enemy = (p.characters[0] for p in self.game.players)
        for who, expected in ((["$player"], actor), (["$player", "OPPONENT"], enemy)):
            self.invoke(actor, [*who, {"field": "characters"}, {"literal": {
                "optional": True, "then": {"op": "program", "code": ["$event.chosen_character", "Burn", 1, "STATUS"]},
            }}, "CHOOSE_CHARACTER"])
            choice, skip = self.decision(1)["items"]
            self.assertEqual((choice["target"]["side"], choice["target"]["id"]),
                             (expected.player.side, expected.id))
            self.submit(1, skip["command"])

    def test_mirror_attacks_point_to_the_opposing_seat_in_both_directions(self):
        self.start(("plan_b_annolin", "plan_b_annolin"), inline=True)
        for seat in self.game.players:
            card = seat.cardspace.hand.content[0]
            card.data = {**card.data, "anytime_play": ["attack"]}
            attack = next(m for m in self.decision(seat.side)["items"] if m["group"] == "attack"
                          and m["target"]["type"] == "character")
            self.assertEqual(attack["target"]["side"], 3 - seat.side)

    def test_borrowed_card_choice_uses_physical_hand_key(self):
        self.start(("plan_b_annolin", "plan_b_annolin"))
        player, enemy = self.game.players
        actor = player.characters[0]
        borrowed = enemy.cardspace.hand.content[0]
        self.game.context.eval_block([enemy, borrowed, actor, OpCode.TRANSFER_HAND_CARD])
        hand = self.room.canvas_state(1)["frame"]["players"][0]["hand"]
        reference = next(c for c in hand if c["instance_id"] == borrowed.instance_id)
        self.invoke(actor, ["$player.cardspace.hand.content", {"literal": {
            "then": {"op": "program", "code": ["$player", "$event.chosen_card", "DISCARD"]},
        }}, "CHOOSE_CARD"])
        row = next(m for m in self.decision(1)["items"] if m["target"]["instance_id"] == borrowed.instance_id)
        self.assertEqual(row["target"]["id"], reference["action_key"])
        self.assertEqual(row["target"]["side"], player.side)
        self.submit(1, row["command"])
        self.assertIn(borrowed, player.cardspace.delayed_discard.content)

    def test_rear_replacement_uses_lane_local_position(self):
        self.start(inline=True)
        actor = self.game.players[0].characters[0]
        actor.turn_duel_bonus += 2
        front, rear, incoming = actor.player.cardspace.hand.content[:3]
        incoming.data = {**incoming.data, "anytime_replace": True}
        self.assertTrue(self.game.place_in_duel(1, front, 0))
        self.assertTrue(self.game.place_in_duel(1, rear, 0, rear=True))
        move = next(m for m in self.decision(1)["items"] if m["group"] == "replace"
                    and m["target"].get("instance_id") == rear.instance_id)
        self.assertEqual((move["target"].get("lane"), move["target"]["position"]), ("rear", 1))
        self.assertEqual(move["source"]["instance_id"], incoming.instance_id)
        self.assertEqual(move["card"]["instance_id"], rear.instance_id)
        self.submit(1, move["command"])
        self.assertIn(incoming, self.game.duelspace.space[0].get_rear_content(1))

    def test_instant_response_points_to_the_pending_series(self):
        self.start(inline=True)
        attacker, defender = self.game.players
        card = attacker.cardspace.hand.content[0]
        card.data = {**card.data, "interceptable": True}
        self.game.special.declare_field_attack(attacker.cardspace.hand.content[0], defender.characters[0])
        view = self.decision(2)
        replies = [m for m in view["items"] if m["group"] in ("intercept", "decline")]
        self.assertGreater(len(replies), 1)
        self.assertTrue(all((m["target"]["kind"], m["target"]["number"]) == ("instant", 1) for m in replies))
        self.submit(2, next(m["command"] for m in replies if m["group"] == "decline"))
        self.assertIsNone(self.game.special.pending_attack)

    def test_timing_reservations_are_exact_per_turn_and_do_not_delete_narrower_plans(self):
        self.start()
        def commands():
            state = self.room.canvas_state(1)
            return reservation_view(1, state["frame"], state["declarations"])
        offers = commands()
        self.assertEqual(set(offers), {"place", "replace"})
        plan = offers["place"]["declaration"]
        self.submit(1, {"cmd": "prepare", "declaration": {**plan, "match": {**plan["match"], "card_id": "x"}}})
        self.assertEqual(commands(), offers)
        self.submit(1, offers["place"])
        self.assertIn("cancel", commands()["place"]["declaration"])
        self.submit(1, commands()["place"])
        self.assertEqual(commands(), offers)
        self.assertEqual(len(self.room.canvas_state(1)["declarations"]), 1)
        frame = self.room.canvas_state(1)["frame"]
        self.assertEqual(reservation_view(2, frame, []), {})
        self.assertEqual(reservation_view(1, frame, None), {})
        for mode in ("draw_select", "skill_choice", "instant_response", "finished"):
            self.assertFalse(reservation_view(1, dict(frame, mode=mode), []))
