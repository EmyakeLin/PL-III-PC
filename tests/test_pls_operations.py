"""Operation signatures, receipts, hook permissions and live stack interoperability."""

import json
import unittest
from decimal import Decimal
from unittest.mock import patch

from entry.commands import builtins
from entry.compiler import compile_program
from entry.entry import Entry, EntryExecution
from entry.pls.native import Native
from entry.pls.pipes import Compiler
from entry.program import run_program
from entry.stack_words import WORDS
from models.actions import Internal, Signature, actions
from models.card import Card
from models.die_response import SkillDieTemplate
from models.duel import DuelSlot
from models.observations import ContractError, slot, spelling, value_type
from models.opcode import OpCode
from models.opcodes import DISPATCH_TABLE, OPERANDS
from models.values import ValueBounds
from tests.test_pls_interfaces import actor, game, pls


def battle():
    g = game()
    p, q = g.players
    g.first_player = p
    g.turn_number = 1
    g.deploy_rosters([[actor("A")], [actor("B")]])
    a, b = p.characters[0], q.characters[0]

    def card(ch):
        return Card(
            ch.player,
            dict(
                id="Demo",
                name="Demo",
                cost=1,
                dice=[dict(type="slash", level=2), dict(type="slash", level=2)],
            ),
            ch,
        )

    c = card(a)
    e = card(b)
    d = c.get_current_die(g)
    od = e.get_current_die(g)
    s = DuelSlot(g)
    g.duelspace.append_new_duel(s)
    p.cardspace.hand.content.append(card(a))
    q.cardspace.hand.content.append(card(b))
    p.cardspace.draw.content.append(card(a))
    return g, a, b, c, d, e, od, s


def run(line, opts=None):
    g, a, b, c, d, e, od, s = battle()
    ctx = g.context
    ctx.stack[:] = [99, 12]
    ctx.register_entries(a, [pls(line)])
    ctx.dispatch_pipeline(
        "on_turn_start",
        source=a,
        target=b,
        card=c,
        die=d,
        opponent_card=e,
        opponent_die=od,
        duel=s,
        side=1,
        **(opts or {}),
    )
    assert ctx.stack == [99, 12], ctx.stack
    return a, b, c, d, g


def exercise(name, act):
    g, a, b, c, d, e, od, s = battle()
    ctx = g.context
    spec = Entry.from_spec(a, dict(trigger="on_turn_start", operation={"op": "program", "code": []}))
    ctx.executions.append(EntryExecution(spec))

    comp = Compiler(Native(g), {}, "Character")
    variables = {}

    def input_value(t, p=None, field=""):
        if p and p.choices:
            return p.choices[0]
        if p and p.domain == "effect":
            return "Burn"
        if p and p.domain == "zone":
            return "hand"
        if p and p.domain == "memory":
            return "Val-Test"
        if p and p.domain == "ability":
            return "TestAbility"
        if p and p.domain == "form":
            return None
        if t == "SkillDieTemplate":
            return SkillDieTemplate.capture(c, 1)
        if t == "PrintedDie":
            return c.printed_dice()[0]
        if t == "ValueBounds":
            return bounds
        if t.startswith("list[list"):
            return ((1,),)
        if t.startswith("list"):
            return (1, 2)
        if t == "Card":
            return e if field in ("receiving_card", "target") else c
        if t == "Character":
            return b if field in ("target", "new_target") else a
        if t == "Dice":
            return d
        if t == "Player":
            return a.player
        if t == "DuelSlot":
            return s
        if t == "DuelSpace":
            return g.duelspace
        if t == "str":
            return "Test"
        if t == "bool":
            return True
        return 1

    def assigned(v):
        tp = value_type(v)
        token = slot(tp) + str(len(variables) + 1)
        comp.types[token] = tp
        variables[token] = v
        return token

    bounds = ValueBounds()
    g.ability_rules["TestAbility"] = {}
    target = ""
    if act.owner:
        receiver = input_value(act.owner.split("|")[0], field="receiver")
        target = " -> " + assigned(receiver)
    parts = []
    for k, p in act.inputs:
        v = input_value(p.kind.split("|")[0], p, k)
        parts.append("Effect." + v if p.domain == "effect" else ("None" if v is None else assigned(v)))
    line = "Operate " + name + (" " + ", ".join(parts) if parts else "") + target
    if act.result and act.result != "dynamic":
        line += " | Log -> " + slot(act.result) + "89"
    wire = comp.build(line)
    code = compile_program(json.loads(json.dumps(wire)))
    ctx.stack[:] = [901]
    ctx.hit_modifiers[d] = []
    pending = OpCode.RESOLVE_FINAL_SCORE if act.owner == "ValueBounds" else OpCode.DAMAGE
    with ctx.binding(
        source=a,
        target=b,
        side=1,
        card=c,
        die=d,
        opponent_card=e,
        opponent_die=od,
        duel=s,
        value_ref=bounds,
        hit_modifiers=ctx.hit_modifiers[d],
        timing="BEFORE",
        opcode=pending.name,
        opcode_frame=len(ctx.op_stack),
        reduction_protections=[],
        _shield_settlement={
            "target": a,
            "remaining": Decimal(3),
            "absorbed": {},
            "eroded": {},
            "erode_pools": ["shield"],
            "borrowed_absorbed": [],
            "borrowed_eroded": [],
        },
    ), ctx._pending(pending):
        run_program(ctx, spec, code, local_scope=variables)
    assert ctx.stack == [901]
    assert "_result" in variables, f"{name} did not execute"
    return variables["_result"]


class NativeOperations(unittest.TestCase):
    def test_catalogue_and_permissions_cover_every_native_signature(self):
        g, *_ = battle()
        catalog = actions()
        self.assertEqual(set(DISPATCH_TABLE), set(OPERANDS))
        # The operation palette also exposes native status activation keywords.
        keywords = {word[:1].upper() + word[1:] for rule in g.status_rules.values()
                    for word in rule.get("activation", {}).get("keywords", ()) if word.isascii()}
        self.assertEqual(set(Native(g).scope.complete("Operate ")), set(catalog) | keywords)
        for opcode, signature in OPERANDS.items():
            with self.subTest(opcode=opcode.name):
                self.assertIsInstance(signature, (Signature, Internal))
                name = spelling(opcode.name)
                if isinstance(signature, Internal):
                    self.assertNotIn(name, catalog)
                    with self.assertRaises(ContractError):
                        Native(g).entry(pls("Operate " + name))
                else:
                    self.assertIs(catalog[name].signature, signature)
        self.assertFalse(set(spelling(k) for k in builtins.definitions) - set(catalog))
        for key, word in WORDS.items():
            self.assertIsInstance(word.contract, (Signature, Internal))
            self.assertEqual(spelling(key) in catalog, isinstance(word.contract, Signature))

    def test_typed_builtin_registers_without_translator_changes(self):
        compiler = Native(game())
        with patch.dict(builtins.definitions):
            try:

                @builtins.define("TEST_NATIVE_SUM")
                def synthetic(left: int, right: int) -> int:
                    return [left, right, OpCode.ADD]

                self.assertIn("TestNativeSum", compiler.scope.complete("Operate Test"))
                a, *_ = run("Operate TestNativeSum 3, 5 | Log | Apply Effect.Energy + Val -> @S")
                self.assertEqual(a.statuses["Energy"], 8)
                with self.assertRaises(ContractError):
                    compiler.entry(pls("Operate TestNativeSum 3, False"))
            finally:
                actions.cache_clear()
        self.assertNotIn("TestNativeSum", compiler.scope.complete("Operate Test"))

    def test_named_builtin_and_opcode_share_parameter_order_after_binding(self):
        a, b, c, d, g = run(
            "Operate Shield reinforced, 3 -> @T | Operate Damage 5, normal -> @T | "
            "Log -> Val-Lost | Operate Heal Val-Lost -> @T | Log | Apply Effect.Energy + Val -> @S"
        )
        self.assertEqual((a.statuses["Energy"], b.hp, b.reinforced_shield), (2, 24, 0))
        a, b, *_ = run(
            "Operate Shield normal, 3 -> @T | Operate Damage 5, concept -> @T | Log | "
            "Apply Effect.Energy + Val -> @S"
        )
        self.assertEqual((a.statuses["Energy"], b.hp), (5, 19))

    def test_target_is_reinserted_at_native_index(self):
        a, b, c, d, g = run("Operate Roll 3, 3, 0 -> @D | Log -> Val1 | Operate DieFinalAdd Val1 -> @D")
        self.assertEqual((d.value, d.final_bonus), (3, 3))
        a, b, c, d, g = run(
            "Get @S Status.Hand | Operate First List | Log -> Inst-Card | "
            "Operate TransferHandCard @S-P, Inst-Card -> @T | Log -> Inst-Moved | "
            "Apply Effect.Energy +1 -> @S If Inst-Moved === Inst-Card"
        )
        self.assertEqual((len(a.player.cardspace.hand.content), len(b.player.cardspace.hand.content)), (0, 2))
        self.assertEqual(a.statuses["Energy"], 1)

    def test_actual_next_die_and_payment(self):
        for amount in (2, 3):
            a, b, c, d, g = run(
                f"Apply Effect.Energy +{amount} -> @S | Operate NextDieOnCard -> @C | "
                "Log -> Inst-Next | Spend:Full @S Effect.Energy 3 | Log -> Val-Paid | "
                "Operate DieLevelAdd 2 -> Inst-Next If Val-Paid == 3 && Inst-Next != None"
            )
            self.assertEqual(d.level.value, 2)
            self.assertEqual(c.instantiated_dice[1].level.value, 4 if amount == 3 else 2)
            self.assertEqual(a.statuses.get("Energy", 0), 0 if amount == 3 else amount)

    def test_recipes_have_isolated_locals_and_multiple_outputs(self):
        a, b, c, d, g = run(
            "Set Val1 = 4 | Operate Divmod 7, 3 | Log List | Operate First List | Log Val2 | "
            "Operate CeilDiv 7, 3 | Log | Apply Effect.Energy + Val1 + Val2 + Val -> @S"
        )
        self.assertEqual(a.statuses["Energy"], 9)
        a, b, c, d, g = run(
            "Operate Status Effect.Burn, 4 -> @S | Operate TransferStatus @S, Effect.Burn, 3 -> @T | "
            "Log | Operate CapStatus Effect.Burn, 1 -> @T | Apply Effect.Energy + Val -> @S"
        )
        self.assertEqual((a.statuses["Burn"], b.statuses["Burn"], a.statuses["Energy"]), (1, 1, 3))

    def test_zero_argument_and_long_signature(self):
        a, b, c, d, g = run(
            "Operate RepeatDie -> @D | Log Bool | Operate CaptureSkillDie 2 -> @C | "
            'Log Inst | Operate GrantDieResponse Inst, 1, "test", None, use, 1 -> @S If Bool'
        )
        self.assertTrue(d.repeat_requested)
        self.assertEqual(a.reserved_dice[0].template.position, 2)

    def test_zero_response_count_returns_false_without_a_reservation(self):
        script = ('Operate CaptureSkillDie 2 -> @C | Log Inst | '
                  'Operate GrantDieResponse Inst, {}, "test", None, use, 1 -> @S | Log Bool | '
                  'Apply Effect.Burn +1 -> @S If Bool == False')
        a, *_ = run(script.format(0))
        self.assertFalse(a.reserved_dice)
        self.assertEqual(a.statuses["Burn"], 1)
        with self.assertRaises(ContractError):
            run(script.format(-1))

    def test_dotted_local_respects_native_field_guards(self):
        self.assertEqual(compile_program([{"local": "chosen.character"}]),
                         compile_program(["$local.chosen.character"]))
        for bad in ("chosen.__dict__", "chosen._private", "chosen.foo()", "chosen..name"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                compile_program([{"local": bad}])
        g, a, _, card, *_ = battle()
        g.context.register_entries(a, [dict(trigger="on_turn_start", operation=dict(
            op="program", code=["$event.card", "chosen", "STORE", {"local": "chosen.get_current_die"}]))])
        with self.assertRaisesRegex(ValueError, "只能读取数据字段"):
            g.context.dispatch_pipeline("on_turn_start", source=a, card=card)

    def test_group_and_dynamic_results(self):
        a, b, c, d, g = run(
            "Get @G Status.Players | Operate RandomItem List | Log -> Inst-Player | "
            "Operate NextTurnCost 2 -> Inst-Player | Operate TurnCostAdd 1 -> @G-A"
        )
        self.assertEqual(sum(p.next_turn_common_cost for p in g.players), 2)
        self.assertEqual((a.turn_cost_adjustment, b.turn_cost_adjustment), (1, 1))

    def test_storage_cannot_modify_engine_flags(self):
        a, b, c, d, g = run(
            'Operate SetSkillState "Bool-Ready", True -> @C | Get @C Status.Bool-Ready | '
            "Apply Effect.Energy +1 -> @S If Bool"
        )
        self.assertEqual(a.statuses["Energy"], 1)
        self.assertNotIn("blank_skill", c.use_state)
        with self.assertRaises(ContractError):
            run('Operate SetSkillState "blank_skill", True -> @C')

    def test_markers_and_quoted_literals(self):
        a, b, c, d, g = run(
            'Operate RecordRoundTrigger "A, B | X -> Y If Z" -> @S | '
            'Operate RoundTriggerCount "A, B | X -> Y If Z" -> @S | Log | '
            "Apply Effect.Energy + Val -> @S"
        )
        self.assertEqual(a.statuses["Energy"], 1)

    def test_reject_invalid_before_registration(self):
        g, *_ = battle()
        for code in (
            "Operate SetHP True -> @T",
            "Operate Heal 2 -> @S-P",
            "Operate RepeatDie 1 -> @D",
            "Operate RepeatDie -> @D | Log Val1",
            "Operate Draw 1.25",
            "Operate Damage 1, normal, slash, 2 -> @T",
            "Operate Shield unknown, 1",
            "Operate DieLevelAdd 1 -> @C",
            "Operate UpdateRoll set, 2 -> @D | Log",
            "Operate Roll 3, 3 -> @D",
            "Operate First 2",
            "Operate RandomInt 1, 2 -> @S",
            "Operate HEAL 2",
            "Operate Damage 2 -> @T -> Val",
            'Operate Status "Burn", 2 -> @T',
            "Operate Status Effect.NotRegistered, 1 -> @S",
            "Operate SetHP 1 -> @G",
            'Operate Publish "topic", True',
            "Operate Eval Val",
            "Operate Destroy -> @G",
            "Operate Damage 2 -> @T-A | Log Val1",
        ):
            with self.subTest(line=code), self.assertRaises(ContractError):
                Native(g).entry(pls(code))

    def test_dynamic_type_privacy_and_group_preflight(self):
        for wrong in ("wrong", False):
            with self.assertRaises(ContractError):
                run(
                    "Get @G Status.Event | Get Inst Status.Input -> Inst1 | Operate Draw 1 -> Inst1",
                    {"input": wrong},
                )
        g, a, b, c, d, e, od, s = battle()
        ctx = g.context
        ctx.register_entries(
            a,
            [
                pls(
                    "Get @G Status.Event | Get Inst Status.Objects -> List1 | "
                    "Operate SetHP 5 -> List1.extract"
                )
            ],
        )
        with self.assertRaises(ContractError):
            ctx.dispatch_pipeline("on_turn_start", source=a, target=b, side=1, objects=(a, c))
        self.assertEqual(a.hp, 24)
        with self.assertRaises(ContractError):
            run('Operate ZoneCards "hand" -> @T-P')
        with self.assertRaises(ContractError):
            run(
                "Get @G Status.Event | Get Inst Status.OtherCard -> Inst-X | Operate Destroy -> Inst-X",
                {"other_card": c},
            )
        self.assertFalse(c.destroyed)

    def test_privacy_when_a_hidden_card_reference_is_in_the_event(self):
        g, a, b, c, d, e, od, s = battle()
        card = b.player.cardspace.hand.content[0]
        g.context.register_entries(
            a, [pls("Get @G Status.Event | Get Inst Status.Hidden -> Inst-X | Operate Destroy -> Inst-X")]
        )
        with self.assertRaises(ContractError):
            g.context.dispatch_pipeline("on_turn_start", source=a, target=b, side=1, hidden=card)
        self.assertFalse(card.destroyed)

    def test_nullable_receiver_is_not_an_authorization_fallback(self):
        for operation, opcode in (("MoveCard draw", "MOVE_CARD"), ("Destroy", "DESTROY")):
            for delay in ("", " After Turn +1"):
                for indirect in (False, True):
                    with self.subTest(operation=operation, delayed=bool(delay), indirect=indirect):
                        g, a, b, *_ = battle()
                        ctx = g.context
                        hidden = b.player.cardspace.hand.content[0]
                        prefix = "Get @G Status.Event | Get Inst Status.OpponentCard -> Inst-X | " if indirect else ""
                        line = prefix + f"Operate {operation} -> " + ("Inst-X" if indirect else "@T-C") + delay
                        ctx.register_entries(a, [pls(line)])
                        attempts = []
                        def record(vm):
                            attempts.append(vm.event["opcode"])
                        ctx.register_entries(None, [dict(trigger="BEFORE "+opcode, operation=record)])
                        with self.assertRaisesRegex(ContractError, "隐藏对象"):
                            ctx.dispatch_pipeline("on_turn_start", source=a, target=b, side=1, opponent_card=hidden)
                        self.assertFalse(attempts or ctx.scheduled_effects or hidden.destroyed)
                        self.assertIn(hidden, b.player.cardspace.hand.content)
                        ctx.dispatch_pipeline("on_turn_start", source=a, target=b, side=1, opponent_card=None)
                        if delay:
                            self.assertFalse(attempts)
                            g.turn_number += 1
                            ctx.dispatch_pipeline("on_turn_prepared")
                        self.assertEqual(attempts, [opcode])

    def test_effect_visibility_is_rechecked_after_compilation(self):
        g, a, b, c, d, e, od, s = battle()
        g.status_rules["Scoped"] = {"studio_pack": "local"}
        op = pls("Operate Status Effect.Scoped, 1 -> @T")
        with self.assertRaises(ContractError):
            Native(g, pack="other").entry(op)
        wire = json.loads(json.dumps(Native(g, pack="local").entry(op)))
        g.status_rules["Scoped"]["studio_pack"] = "other"
        g.context.register_entries(a, [wire])
        with self.assertRaises(ContractError):
            g.context.dispatch_pipeline("on_turn_start", source=a, target=b, side=1)
        self.assertNotIn("Scoped", b.statuses)

    def test_real_authority_and_actual_cancellation_receipt(self):
        for rank, intercept, expected in [(1, 0, 14), (0, 1, 10)]:
            g, a, b, c, d, e, od, s = battle()
            a.hp = 10
            ctx = g.context
            ctx.register_entries(
                None, [dict(trigger="BEFORE HEAL", authority=intercept, operation={"op": "cancel"})]
            )
            ctx.register_entries(
                a,
                [
                    dict(
                        pls(
                            "Operate Heal 4 -> @S | Log -> Val1 | "
                            "Apply Effect.Energy +1 -> @S If Val1 == None"
                        ),
                        authority=rank,
                    )
                ],
            )
            ctx.dispatch_pipeline("on_turn_start", source=a, target=b, side=1)
            self.assertEqual(a.hp, expected)
            self.assertEqual(a.statuses.get("Energy", 0), int(expected == 10))

    def test_real_settlement_windows(self):
        g, a, b, c, d, e, od, s = battle()
        ctx = g.context
        ctx.register_entries(
            a,
            [
                dict(
                    pls(
                        "Operate ProtectDamageAmount | Operate AddDamageModifier modifiers, "
                        "damage_add, 2 -> @T",
                        "BEFORE DAMAGE",
                    ),
                    subject="any",
                )
            ],
        )
        ctx.deal_damage(a, b, 4)
        self.assertEqual(b.hp, 18)
        g, a, b, c, d, e, od, s = battle()
        ctx = g.context
        ctx.register_entries(
            a,
            [
                dict(
                    pls(
                        "Get @G Status.Event | Get Inst Status.ValueRef -> Inst-Limit | "
                        "Operate ValueFloor 5 -> Inst-Limit | Operate ValueCeiling 7 -> Inst-Limit",
                        "BEFORE RESOLVE_FINAL_SCORE",
                    ),
                    subject="any",
                )
            ],
        )
        for raw, expected in [(3, 5), (9, 7)]:
            ctx.stack.extend((d, raw))
            self.assertEqual(ctx.execute_op(OpCode.RESOLVE_FINAL_SCORE), expected)
        g, a, b, c, d, e, od, s = battle()
        ctx = g.context
        a.shield = 6
        b.reinforced_shield = 1
        b.shield = 3
        ctx.register_entries(
            a,
            [
                dict(
                    pls(
                        "Operate SkipShieldErosion normal | Operate ShieldAbsorb normal, 2, 2 -> @S | "
                        "Operate ShieldErode normal, 1 -> @S",
                        "AFTER SHIELD_ABSORB",
                    ),
                    subject="any",
                )
            ],
        )
        ctx.deal_damage(a, b, 5, penetration="pierce")
        self.assertEqual((a.shield, b.shield, b.hp), (3, 3, 22))

    def test_unauthorized_windows(self):
        for text in (
            "Operate ProtectDamageAmount",
            "Operate AddDamageModifier modifiers, armor, 2 -> @S",
            "Operate ShieldAbsorb normal, 1, 1 -> @S",
            "Operate SkipShieldErosion normal",
        ):
            with self.subTest(text=text), self.assertRaises(ContractError):
                run(text)

    def test_word_chains_and_sealed_card_data(self):
        a, b, *_ = run(
            "Operate Pair @T, @T | Log List | Operate Unique List | Log List | "
            "Operate Contains List, @T | Log Bool | Operate Size List | Log | "
            "Apply Effect.Energy + Val -> @S If Bool"
        )
        self.assertEqual(a.statuses["Energy"], 1)
        a, b, *_ = run(
            "Operate SkillCopy @C -> @T | Log Inst-Sample | Operate SkillUse 1 -> Inst-Sample | "
            "Log Inst-Use | Get Inst-Use Status.Card | Get Inst Status.Owner | "
            "Apply Effect.Energy +1 -> @S If Inst === @T"
        )
        self.assertEqual(a.statuses["Energy"], 1)
        with self.assertRaises(ContractError):
            run("Operate SkillCopy @C -> @T | Log Inst-Sample | Get Inst-Sample Status.Data")

    def test_named_event_dispatches_native_entry_once(self):
        g, a, b, c, d, e, od, s = battle()
        ctx = g.context
        ctx.register_entries(
            a,
            [
                pls('Operate Publish "TurnPulse"'),
                dict(pls("Apply Effect.Energy +2 -> @S", "TurnPulse"), trigger_type="event", subject="any"),
            ],
        )
        ctx.dispatch_pipeline("on_turn_start", source=a, target=b, side=1)
        self.assertEqual(a.statuses["Energy"], 2)

    def test_captured_printing_preserves_the_die_definition(self):
        g, a, b, c, d, e, od, s = battle()
        c.dice[1]["base_value"] = 4
        ctx = g.context
        ctx.register_entries(
            a, [pls("Operate CaptureSkillDie 2 -> @C | Log Inst | Operate PrependPrintedDie Inst, 1 -> @C")]
        )
        ctx.dispatch_pipeline("on_turn_start", source=a, target=b, card=c, die=d, side=1)
        self.assertEqual([v.get("base_value") for v in c.dice], [4, None, 4])

    def test_usage_completion_and_compiler_share_the_same_signature(self):
        vm = Native(game())
        self.assertEqual(vm.scope.complete("Operate Shield re"), ["reinforced"])
        self.assertEqual(vm.scope.complete("Operate Damage 1, pi"), ["pierce"])
        self.assertIn("Effect.Burn", vm.scope.complete("Operate Status Effect.Bu"))
        for name in actions():
            with self.subTest(action=name):
                usage = vm.scope.usage(name)
                compiler = Compiler(vm, {}, "Character")
                compiler.types.update(usage.variables)
                compile_program(json.loads(json.dumps(compiler.build(usage.source))))

    def test_each_public_signature_round_trips_and_executes(self):
        for name, spec in actions().items():
            with self.subTest(action=name):
                exercise(name, spec)
