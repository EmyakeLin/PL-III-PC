"""Cross-check room grants, visible objects and combat history at real seat boundaries."""

import io
import unittest
from contextlib import redirect_stdout
from itertools import count

from battle_mcp.room import Room, RoomConflict
from battle_mcp.transport import _dispatch_ws_command


class ArenaProjectionTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(io.StringIO()))
        self.serial = count()

    def start(self, roster, seed, *, hotseat=False):
        room = Room(roster, seed=seed, bot=not hotseat, hotseat=hotseat, start_immediately=True)
        self.addCleanup(room.close)
        return room

    def send(self, room, snapshot, command):
        _dispatch_ws_command(room, 1, room.hotseat, {
            **command, "revision": snapshot["revision"], "request_id": f"projection-{next(self.serial)}",
        })
        return room.canvas_state(1, hotseat=room.hotseat)

    def check_board(self, snapshot):
        arena, frame = snapshot["arena"], snapshot["frame"]
        items = arena["decision"]["items"]
        ids = {m["id"]: m for m in items}
        self.assertEqual(len(ids), len(items))
        grants = {m["id"] for m in snapshot["options"]}
        self.assertEqual({m["command"]["option_id"] for m in items
                          if (m["command"] or {}).get("cmd") == "act"}, grants)
        hand_keys = {c["action_key"] for p in frame["players"] if p["side"] == frame["viewer_side"]
                     for c in p["hand"] or ()}
        spaces = {
            "regular": frame["duels"], "instant": frame["special_duels"],
            "pre_reveal": frame["pre_reveal"]["duels"], "draft": snapshot["pre_reveal_plan"],
        }
        listed = []
        for row in arena["board"]:
            slots = spaces[row["kind"]]
            n = row["number"]
            self.assertGreaterEqual(n, 1)
            if row["index"] is None:
                self.assertTrue(row["destinations"])
                self.assertNotIn(n, [s.get("number", i) for i, s in enumerate(slots, 1)])
            else:
                idx = row["index"]
                self.assertEqual(slots[idx].get("number", idx + 1), n)
            for key in row["destinations"]:
                item = ids[key]
                target = item["target"]
                self.assertEqual(item["command"], {"cmd": "act", "option_id": key})
                self.assertIn(key, grants)
                self.assertEqual(target["side"], frame["viewer_side"])
                self.assertEqual((target["kind"], target["number"], target["lane"]),
                                 (row["kind"], n, row["lane"]))
                self.assertEqual(item["source"]["side"], frame["viewer_side"])
                self.assertIn(item["source"]["id"], hand_keys)
                listed.append(key)
        self.assertCountEqual(listed, [m["id"] for m in items if m["group"] == "place"])

    def check_public(self, snapshot):
        self.assertIsNone(snapshot["frame"]["viewer_side"])
        self.assertFalse(snapshot["options"])
        self.assertFalse(snapshot["arena"]["budget"])
        decision = snapshot["arena"]["decision"]
        self.assertFalse(decision["required"])
        self.assertFalse(decision["items"])
        self.assertFalse(decision.get("reservations"))
        self.assertIsNone(decision["command"])
        self.assertIsNone(decision["prompt"])
        self.assertFalse(any(r["destinations"] for r in snapshot["arena"]["board"]))

    def next_command(self, snapshot):
        """Use the grants as the only source of game moves, including chained effects."""
        d = snapshot["arena"]["decision"]
        if d["ordered"]:
            keys = [item["id"] for item in d["items"] if item["command"] is None]
            return {**d["command"], "card_ids": keys[:d["min"]]}
        if snapshot["can_advance"]:
            return {"cmd": "next"}
        priorities = ("choose", "intercept", "place", "end", "pass", "decline", "attack")
        ranks = {group: index for index, group in enumerate(priorities)}
        candidates = [m for m in d["items"] if m["group"] in ranks]
        self.assertTrue(candidates, (snapshot["frame"]["mode"], [m["kind"] for m in d["items"]]))
        return min(candidates, key=lambda m: ranks[m["group"]])["command"]

    def test_open_destination_is_replaced_by_the_real_slot_after_play(self):
        room = self.start(("emyake_lin_yu", "lan_qing"), seed=37)
        initial = room.canvas_state(1)
        self.check_board(initial)
        self.check_public(room.canvas_state(None))
        row = next(row for row in initial["arena"]["board"] if row["index"] is None)
        self.assertEqual((row["kind"], row["number"], row["lane"]), ("regular", 1, "front"))
        item = next(m for m in initial["arena"]["decision"]["items"] if m["id"] == row["destinations"][0])
        placed = self.send(room, initial, item["command"])
        self.check_board(placed)
        self.check_public(room.canvas_state(None))
        slot = next(r for r in placed["arena"]["board"] if r["kind"] == row["kind"]
                    and r["number"] == row["number"] and r["lane"] == row["lane"])
        self.assertEqual(slot["index"], 0)
        members = placed["frame"]["duels"][slot["index"]]["sides"]
        own = next(member for member in members if member["side"] == 1)
        self.assertIn(item["source"]["instance_id"], [c["instance_id"] for c in own["cards"]])
        self.assertNotIn(item["id"], slot["destinations"])
        with self.assertRaises(PermissionError):
            _dispatch_ws_command(room, 2, False, {
                **item["command"], "revision": placed["revision"], "request_id": "bot-impersonation",
            })

    def test_handoff_and_spectator_receive_no_private_commands(self):
        room = self.start([["plan_b_heris", "plan_b_heck"], ["waa_lake"]], seed=1, hotseat=True)
        curtain = room.canvas_state(1, hotseat=True)
        self.check_public(curtain)
        self.assertEqual(curtain["hotseat_handoff_side"], 1)
        private = self.send(room, curtain, {"cmd": "hotseat_ready", "side": 1})
        self.assertTrue(private["arena"]["decision"]["ordered"])
        self.check_public(room.canvas_state(None))
        ids = {m["target"]["instance_id"] for m in private["arena"]["decision"]["items"]}
        self.assertTrue(ids)
        self.assertTrue(all(str(i) not in curtain["arena"]["facts"]["cards"] for i in ids))
        following = self.send(room, private, self.next_command(private))
        self.check_board(following)
        self.check_public(room.canvas_state(None))

    def test_private_request_is_not_offered_to_the_opposing_viewer(self):
        room = Room([["plan_b_heris", "plan_b_heck"], ["waa_lake"]], seed=1, start_immediately=True)
        self.addCleanup(room.close)
        owner = room.canvas_state(1)["arena"]["decision"]
        other = room.canvas_state(2)["arena"]
        self.assertEqual(owner["command"]["cmd"], "draw_bottom")
        self.assertFalse(other["decision"]["required"])
        self.assertFalse(other["decision"]["items"])
        self.assertIsNone(other["decision"]["prompt"])
        self.assertIsNone(other["decision"]["command"])
        self.assertFalse(other["decision"].get("reservations"))
        for item in owner["items"]:
            self.assertNotIn(str(item["target"]["instance_id"]), other["facts"]["cards"])

    def test_restart_clears_local_history_and_rejects_an_old_submission(self):
        room = self.start([["plan_b_annolin", "plan_b_heris"], ["plan_b_heck"]], seed=19)
        opening = state = room.canvas_state(1)
        first = self.next_command(opening)
        for _ in range(180):
            if state["frame"]["turn"] >= 2 and state["arena"]["decision"].get("reservations"):
                break
            state = self.send(room, state, self.next_command(state))
        self.assertGreaterEqual(state["frame"]["turn"], 2)
        self.assertGreater(state["arena"]["facts"]["seq"], opening["arena"]["facts"]["seq"])
        self.assertTrue(state["can_restart"])
        state = self.send(room, state, state["arena"]["decision"]["reservations"]["replace"])
        declaration, = state["declarations"]
        cancel = state["arena"]["decision"]["reservations"]["replace"]
        self.assertEqual(cancel["declaration"], {"cancel": declaration["id"]})
        fresh = self.send(room, state, {"cmd": "rematch"})
        self.assertEqual(fresh["match_number"], opening["match_number"] + 1)
        self.assertEqual(fresh["frame"]["turn"], opening["frame"]["turn"])
        self.assertEqual(fresh["arena"]["facts"]["seq"], opening["arena"]["facts"]["seq"])
        self.assertEqual(fresh["arena"]["facts"]["events"], opening["arena"]["facts"]["events"])
        self.assertFalse(fresh["arena"]["facts"]["lanes"])
        self.assertFalse(fresh["declarations"])
        self.assertFalse(fresh["pre_reveal_plan"])
        self.assertFalse(fresh["arena"]["budget"]["uses"])
        self.assertFalse(fresh["arena"]["board"])
        with self.assertRaises(RoomConflict):
            self.send(room, opening, first)
        self.assertEqual(room.canvas_state(1)["revision"], fresh["revision"])
        self.check_board(self.send(room, fresh, self.next_command(fresh)))

    def test_bot_matches_reach_a_result_through_projected_commands(self):
        games = (
            (4, ("nova_lin_qiu", "waa_lake")),
            (8, ("plan_b_heck", "plan_b_annolin")),
            (11, ("angel", "emyake_lin_yu")),
            (17, ("emyake_lin_yu", "angel")),
            (37, (["plan_b_heris", "plan_b_annolin"], ["plan_b_heck", "waa_lake"])),
        )
        for seed, roster in games:
            with self.subTest(seed=seed):
                self.play_to_result(self.start(roster, seed))

    def test_a_bot_interrupt_that_asks_the_bot_a_question_never_strands_the_player(self):
        self.play_to_result(self.start(("liu_yin", "cang_feng_he_lian"), seed=29))

    def play_to_result(self, room):
        state = room.canvas_state(1)
        phases, events = set(), set()
        previous_seq = 0
        for _ in range(600):
            self.check_board(state)
            frame, arena = state["frame"], state["arena"]
            facts = arena["facts"]
            self.assertGreaterEqual(facts["seq"], previous_seq)
            previous_seq = facts["seq"]
            self.assertTrue(set(arena["budget"].get("by_option", ())) <=
                            {m["id"] for m in arena["decision"]["items"]})
            if frame["mode"] not in phases:
                self.check_public(room.canvas_state(None))
                phases.add(frame["mode"])
            events.update(e["kind"] for e in facts["events"])
            if frame["is_over"]:
                break
            if not state["can_advance"] and not arena["decision"]["items"]:
                self.fail((frame["mode"], frame["turn"], room.engine.required_sides(), room.engine.event,
                           [m["kind"] for m in room.engine.options(2)]))
            state = self.send(room, state, self.next_command(state))
        self.assertTrue(frame["is_over"], (frame["turn"], frame["mode"]))
        self.assertTrue({"placement", "combat", "finished"} <= phases)
        self.assertTrue({"die_rolled", "skill_payment"} <= events)
        self.assertFalse(arena["decision"]["items"])
        self.assertTrue(state["can_rematch"])
