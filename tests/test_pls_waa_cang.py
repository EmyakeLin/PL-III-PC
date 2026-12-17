"""Replay the original combat cases with the three PLScript printings."""
import json
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tests.pls_archive import PRINTINGS, load_with_printings
from entry.pls.native import Native
from entry.references import read_path
from models.card import Card
from models.observations import View
from models.opcode import OpCode
from tests import test_cang_feng as original
from tests.test_pls_interfaces import actor, game

PACKS = Path(__file__).resolve().parents[1] / "_packs"
IDS = ("cang_feng_he_lian", "cang_feng_ji_lan", "cang_feng_ji_xia")


def entries(value):
    if isinstance(value, list):
        for item in value:
            yield from entries(item)
    elif isinstance(value, dict):
        if "operation" in value:
            yield value
        else:
            for item in value.values():
                yield from entries(item)


class CangFengScriptTests(original.CangFengTests):
    def setUp(self):
        if not hasattr(self, "enterContext"):  # Python 3.10
            stack = ExitStack()
            self.addCleanup(stack.close)
            self.enterContext = stack.enter_context

    @classmethod
    def setUpClass(cls):
        cls.pack_pool = {c["id"]: c for c in load_with_printings()}
        cls.printings = [cls.pack_pool[key + "_plscript"] for key in IDS]
        cls.originals = [cls.pack_pool[key] for key in IDS]
        # The inherited combat fixture constructs Character directly.
        translated, _ = Native(game()).prepare_rosters([cls.printings, [actor("B")]])
        cls.pack_pool.update(zip(IDS, translated))

    def test_core_command_cancel_refunds_per_turn_and_returns_to_placement(self):
        def match(*, roster, **kwargs):
            return real_match(extra_packs=PRINTINGS, roster=(roster[0] + "_plscript", roster[1]), **kwargs)

        real_match = original.BattleMatch
        with patch.object(original, "BattleMatch", match):
            super().test_core_command_cancel_refunds_per_turn_and_returns_to_placement()

    def test_printings_preserve_structure_and_triggers(self):
        old, new = [
            json.loads(((PACKS.with_name("_packs_legacy") if suffix else PACKS) / f"waa_cang_feng{suffix}.json").read_text(encoding="utf8"))
            for suffix in ("", "_plscript")
        ]
        self.assertEqual(set(new), {"characters", "faction", "faction_passives"})
        for a, b in zip(old["characters"], new["characters"], strict=True):
            self.assertEqual(b["id"], a["id"] + "_plscript")
            self.assertEqual(b["rules_id"], a["id"])
            self.assertEqual(b["name"], a["name"] + " plscript")
            self.assertEqual([s["id"] for s in a["skills"]], [s["id"] for s in b["skills"]])
        for key, count, scripted in (("characters", 115, 96), ("faction_passives", 2, 1)):
            before, after = (list(entries(pack[key])) for pack in (old, new))
            self.assertEqual(len(before), count)
            self.assertEqual(sum("plscript" in a["operation"] for a in after), scripted)
            for a, b in zip(before, after, strict=True):
                for field in ("trigger", "subject", "description", "damage_part", "hidden"):
                    self.assertEqual(a.get(field), b.get(field))
                self.assertEqual(a["operation"].get("damage_part"), b["operation"].get("damage_part"))

    def deploy(self, roster):
        g = game()
        p, q = g.players
        g.first_player = p
        g.turn_number = 1
        g.deploy_rosters([roster, [actor("target")]])
        return g.context, p, q.characters[0]

    def test_furnace_third_and_fourth_shield_hits(self):
        for roster in (self.originals, self.printings):
            ctx, p, enemy = self.deploy([roster[1]])
            guard = p.characters[0]
            guard.shield = 10
            with ctx.binding(source=enemy, target=guard, side=2):
                for burn, heat, cards in [(2, 1, 0), (4, 2, 0), (6, 0, 1), (6, 0, 1)]:
                    ctx.eval_block([guard, 1, "normal", "slash", OpCode.DAMAGE])
                    self.assertEqual(enemy.statuses["Burn"], burn)
                    self.assertEqual(guard.statuses.get("FurnaceHeat", 0), heat)
                    self.assertEqual([c.id for c in p.cardspace.hand.content],
                                     ["cang_feng_ji_lan_furnace_burial"] * cards)

    def test_faction_is_registered_once_in_both_orders(self):
        for first, rest in ((self.originals, self.printings), (self.printings, self.originals)):
            ctx, p, _ = self.deploy([first[0], *rest[1:]])
            for ally in p.characters:
                ally.statuses["DeflectionField"] = 1
            ctx.dispatch_pipeline("on_turn_start", side=1)
            self.assertEqual(p.turn_cost_adjustment, 2)
            self.assertEqual([c.shield for c in p.characters], [5, 4, 4])

    def test_furnace_discount_only_consumed_on_success_including_zero_price(self):
        for roster in (self.originals, self.printings):
            for discount in (0, 3):
                with self.subTest(printing=roster[1]["id"], discount=discount):
                    ctx, p, enemy = self.deploy([roster[1]])
                    hero = p.characters[0]
                    hero.shield = 10
                    with ctx.binding(source=enemy, side=2):
                        for _ in range(3):
                            ctx.eval_block([hero, 1, "normal", "slash", OpCode.DAMAGE])
                    card, = p.cardspace.hand.content
                    observed = []
                    def receive(vm):
                        observed.append((vm.event["paid"], vm.event["result"]))
                    ctx.register_entries(None, [dict(trigger="AFTER PAY_COST", operation=receive)])
                    with ctx.binding(source=hero, card=card, side=1, paid=True):
                        p.max_cost = 1
                        failed = ctx.pay_skill_cost(card)
                        self.assertFalse(failed["paid"])
                        p.max_cost = 15
                        first = ctx.pay_skill_cost(card, discount=discount)
                        self.assertEqual((first["paid"], first["cost"]), (True, 3-discount))
                        self.assertEqual(ctx.pay_skill_cost(card)["cost"], 4)
                    self.assertEqual(observed, [(False, False), (True, True), (True, True)])

    def test_printing_id_is_distinct_from_the_shared_native_character_identity(self):
        ctx, p, enemy = self.deploy([self.printings[0]])
        member = p.characters[0]
        view = View(p)
        self.assertNotEqual(member.id, member.rules_id)
        self.assertEqual(read_path(member, ["id"]), view.read(member, "ID"))
        self.assertEqual(read_path(member, ["rules_id"]), view.read(member, "RulesID"))
        other = SimpleNamespace(id="instance", rules_id="generic")
        self.assertEqual(read_path(other, ["id"], shared_rule=True), "instance")
        # An authored flag, origin or event field cannot impersonate a native
        # shared rule, even when the real shared effect runs in the same match.
        ctx.register_entries(member, [dict(
            trigger="on_identity", origin="status", shared_rule=True,
            when=[dict(left="$self.id", op="eq", right=member.id)],
            operation=dict(op="program", code=[
                "$self", "registration", "$self.id", "SET_CHARACTER_STATE",
                "$self", "indirect", "$event.source", {"field": "id"}, "SET_CHARACTER_STATE",
                "$self", "rules", "$self.rules_id", "SET_CHARACTER_STATE",
            ]))])
        ctx.dispatch_pipeline("on_identity", source=member, shared_rule=True)
        self.assertEqual([member.rule_state[k] for k in ("registration", "indirect", "rules")],
                         [member.id, member.id, member.rules_id])
        with ctx.binding(source=member, side=1):
            ctx.eval_block([enemy, "ScabbardSuppression", 1, OpCode.STATUS])
        self.assertEqual(member.statuses.get("ExternalScabbard"), 1)

    def test_mixed_native_counter_options_and_replacement_after_representative_death(self):
        for first, rest in ((self.originals, self.printings), (self.printings, self.originals)):
            with self.subTest(first=first[0]["id"]):
                ctx, p, enemy = self.deploy([first[0], *rest[1:]])
                leader, second, third = p.characters
                self.assertIs(p.faction_representatives[leader.faction], leader)
                leader.statuses["DeflectionField"] = 1
                second.shield = 2
                attack = Card(enemy.player, dict(id="attack", name="attack", cost=1,
                              dice=[dict(type="slash", level=1)]), enemy)
                die = attack.get_current_die(ctx.game)
                die.landed_hits = 1
                ctx.dispatch_pipeline("after_dice_use", source=enemy, side=2, target=leader, card=attack, die=die)
                choice = ctx.game.special.option_decision
                self.assertEqual([o.id for o in choice.options],
                                 ["he_lian_counter", "ji_lan_counter", "ji_xia_counter"])
                self.assertTrue(ctx.game.special.apply(p, original.SpecialAction("decline_option")))
                ctx.eval_block([leader, OpCode.INSTANT_DEATH])
                self.assertIs(p.faction_representatives[leader.faction], second)
                second.statuses["DeflectionField"] = third.statuses["DeflectionField"] = 1
                ctx.dispatch_pipeline("on_turn_start", side=1)
                self.assertEqual(p.turn_cost_adjustment, 2)
                self.assertEqual([second.shield, third.shield], [6, 4])

    def test_shift_barrier_weakness_survives_source_death_once(self):
        for roster in (self.originals, self.printings):
            ctx, p, enemy = self.deploy([roster[1]])
            card = self._card_by_id(p, "cang_feng_ji_lan_shift_barrier")
            card.current_dice_index = 1
            die = card.get_current_die(ctx.game)
            ctx.dispatch_pipeline("on_dice_hit", source=card.character, target=enemy,
                                  card=card, die=die, side=1)
            card.character.is_alive = False
            ctx.dispatch_pipeline("on_turn_prepared")
            self.assertNotIn("Weakness", enemy.statuses)
            ctx.game.turn_number += 1
            ctx.dispatch_pipeline("on_turn_prepared")
            ctx.dispatch_pipeline("on_turn_prepared")
            self.assertEqual(enemy.statuses["Weakness"], 1)

    def test_furnace_burial_combines_ally_shields_before_rounding_and_capping(self):
        for roster in (self.originals, self.printings):
            for normal, reinforced, damage in [(1, 1, 2), (1, 2, 3), (8, 8, 6)]:
                ctx, p, enemy = self.deploy(roster[1:])
                guard, ally = p.characters
                guard.shield, ally.reinforced_shield = normal, reinforced
                card = self._card_by_id(p, "cang_feng_ji_lan_furnace_burial")
                card.current_dice_index = 1
                die = card.get_current_die(ctx.game)
                before = enemy.hp
                ctx.dispatch_pipeline("on_dice_hit", source=guard, target=enemy,
                                      card=card, die=die, side=1)
                self.assertEqual(before - enemy.hp, damage)
                self.assertEqual((guard.shield, ally.reinforced_shield), (0, 0))
