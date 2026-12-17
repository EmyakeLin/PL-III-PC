"""Run the original combat scenarios against the separately registered PLScript printing."""
import unittest

from tests.pls_archive import load_with_printings
from tests import test_plan_b_sa as original


class ScriptSa(original.PlanBSaTests):
    @classmethod
    def setUpClass(cls):
        cls.pack = next(c for c in load_with_printings() if c["id"] == "plan_b_sa_plscript")
