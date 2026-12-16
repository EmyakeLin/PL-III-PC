"""Exercise the same effect IDs in packs, compiled commands and combat."""

import json
import unittest

from context.context import Context
from entry.commands import builtins, read_operands
from entry.stack_words import WORDS
from game import Game
from loader import PACKS, load_characters_from_packs
from models.opcode import OpCode
from models.opcodes import OPERANDS
from player.player import Player


def values(node):
    yield node
    if isinstance(node, (dict, list)):
        for child in node.values() if isinstance(node, dict) else node:
            yield from values(child)


class EffectIdentifierTests(unittest.TestCase):
    def test_native_registry_and_references(self):
        challenges = sorted((PACKS / "challenges").glob("*.json"))
        roster = load_characters_from_packs(extra_packs=challenges)
        rules, abilities = roster[0]["status_rules"], roster[0]["ability_rules"]
        self.assertTrue(rules.keys().isdisjoint(abilities))
        for key, rule in {**rules, **abilities}.items():
            self.assertRegex(key, r"^[A-Za-z][A-Za-z0-9_]*$")
            self.assertTrue(rule["display_name"])
            self.assertNotIn("aliases", rule)
        self.assertLessEqual(roster[0]["status_entries"].keys(), rules.keys())
        self.assertLessEqual(set(roster[0]["turn_end_statuses"]), rules.keys())
        for path in (*PACKS.glob("*.json"), *(PACKS / "effects").glob("*.json"), *challenges):
            with self.subTest(pack=path.name):
                for part in values(json.loads(path.read_text(encoding="utf-8-sig"))):
                    if isinstance(part, dict):
                        for field in ("status", "requires_status", "pre_reveal_requires_status",
                                      "resident_statuses", "sustain"):
                            refs = part.get(field, ())
                            for key in (refs,) if isinstance(refs, str) else refs:
                                self.assertIn(key, rules)
                        if str(part.get("field")).endswith((".statuses", ".status_overflow")) and "key" in part:
                            self.assertIn(part["key"], rules)
                        if "opposes" in part:
                            self.assertIn(part["opposes"], abilities)
                    elif isinstance(part, str):
                        self.check_command(part, rules)

    def check_command(self, text, rules):
        from entry import builtin_operations  # register native command signatures
        command, space, operands = text.partition(" ")
        if not space:
            return
        if command in builtins.definitions:
            params = tuple(builtins.definitions[command][0].parameters)
        else:
            params = OPERANDS.get(OpCode.__members__.get(command), ())
        field = "name" if command == "STATUS" else "status"
        if field in params:
            value = list(read_operands(operands))[params.index(field)]
            if isinstance(value, dict) and "literal" in value:
                self.assertIn(value["literal"], rules, text)

    def test_display_labels_and_old_spellings_never_create_balances(self):
        left, right = Player(1, "A"), Player(2, "B")
        game = Game([left, right])
        game.deploy_rosters([[dict(id=i, name=i, rank="NORMAL", max_hp=12, skills=[])] for i in ("A", "B")])
        actor, ctx = left.characters[0], game.context
        actor.add_status("Energy", 2)
        ctx.push(23)
        for bad in (game.status_rules["Energy"]["display_name"], "energy", "ENERGY", "Unknown"):
            for op in (OpCode.STATUS, OpCode.SPEND_STATUS, OpCode.SET_STATUS_OVERFLOW):
                with self.subTest(key=bad, op=op), self.assertRaises(ValueError):
                    ctx.eval_block([actor, bad, 1, op])
                self.assertEqual(ctx.stack, [23])
        self.assertEqual(dict(actor.statuses), {"Energy": 2})
        self.assertFalse(actor.status_overflow)
        self.assertIn("能源 2", actor.combat_summary())

    def test_distinct_ids_with_the_same_display_name_stay_independent(self):
        from models.character import Character
        rules = {key: {"display_name": "同名"} for key in ("First", "Second")}
        actor = Character(dict(id="A", name="A", rank="NORMAL", max_hp=8, skills=[],
                               status_rules=rules), Player(1, "A"))
        ctx = Context()
        actor.add_status("First", 2)
        actor.add_status("Second", 5)
        for key, amount in (("First", 2), ("Second", 5)):
            ctx.eval_block([actor, key, WORDS["STATUS_COUNT"]])
            self.assertEqual(ctx.pop(), amount)
        with self.assertRaises(ValueError):
            actor.add_status("同名", 1)
