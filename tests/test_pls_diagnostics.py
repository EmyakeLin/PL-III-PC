"""A draft is parseable before its resources, receivers or public segments exist."""

import unittest

from entry.pls.diagnostics import SyntaxIssue, check_stack_syntax, check_syntax
from entry.pls.native import Native
from models.observations import ContractError
from tests.test_pls_interfaces import game, pls


DRAFTS = (
    "", "  ", "Apply Effect.Pending +1 -> @F", "Get @F-P Status.HandCount",
    "Run Pending | Choose Later", "Get @F Status.Pending -> Inst-X",
    "Set Inst-Old = @F | Apply Effect.Burn +2 -> @F-A", "Operate Pending 1 -> @F",
    "Get @F Status.HP | Apply Effect.Burn +Val -> @T If @F != None",
    "Before Dice.Future: | Operate Draw 1 -> @F", "Set Bool-X = 42",
    "Check Bool-X | True: | Run Missing | False: | Cancel | Check-End",
    "Loop [@F-A] -> Inst-X | Continue If Inst-X === @F | Loop-End",
    'Set Inst-Text = "raw | // [ ] || \\"quote\\"" | Cancel If True || False',
)

MALFORMED = (
    "Apply Effect.Burn +2", "Check True | True: | Cancel", "Set Val-X = [1, 2",
    "Apply Effect.Burn +2 -> @F | | Cancel", "Get @F Status.HP | Set Val-X =",
    'Set Inst-X = "oops', "Get @F", "Loop [1] | Cancel", "Set Val = 1 +",
    "Set List = ][", "Set Val = 1\nCancel", "Check-End", "Operate Pending ->", "Set Val = -",
)


class DraftDiagnostics(unittest.TestCase):
    def test_empty_or_unlinked_drafts_can_still_be_edited(self):
        for source in DRAFTS:
            with self.subTest(source=source):
                self.assertIsNone(check_syntax(source))

    def test_structural_errors_are_checked_even_after_missing_references(self):
        for source in (*MALFORMED, "Run Missing | BadCommand",
                       "Apply Effect.Pending +1 -> @F | Check True | True: | Cancel",
                       "Operate Missing -> @F | Set Val-X ="):
            with self.subTest(source=source), self.assertRaises(SyntaxIssue):
                check_syntax(source)

    def test_saving_does_not_make_an_unbound_entry_publishable(self):
        native = Native(game(), pack="Demo", community=True)
        for source in ("", "Run Missing", "Choose Later", "Apply Effect.Pending +1 -> @F",
                       "Get @F Status.Pending", "Operate Draw 1 -> @F", "Set Bool-X = 42"):
            with self.subTest(source=source):
                check_syntax(source)
                with self.assertRaises(ContractError):
                    native.entry(pls(source))
        native.entry(pls("Apply Effect.Burn +2 -> @F If @F != None"))

    def test_native_drafts_check_token_shapes_without_simulating_the_stack(self):
        for code in ("", [], ["$event.future", "PENDING"], ["ADD"], [{"field": "hidden"}],
                     [{"schedule": {"then": []}}], [{"call": "PENDING", "result": "new_field"}]):
            with self.subTest(code=code):
                self.assertIsNone(check_stack_syntax(code))
        for code in ("not JSON", ["$event."], [{"field": 1}], [{"local": "x..y"}],
                     [[{"unrecognized_token": True}]], [{"call": []}], [{"schedule": {"then": {}}}],
                     [{"schedule": {"source": "$self.", "then": []}}], [{"op": "program", "code": {}}]):
            with self.subTest(code=code), self.assertRaises(SyntaxIssue):
                check_stack_syntax(code)
