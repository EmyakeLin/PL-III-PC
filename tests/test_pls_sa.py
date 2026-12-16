"""Run the original combat scenarios against the separately registered PLScript printing."""
import unittest

from loader import load_characters_from_packs
from tests import test_plan_b_sa as original


class ScriptSa(original.PlanBSaTests):
    @classmethod
    def setUpClass(cls):
        cls.pack = next(c for c in load_characters_from_packs() if c["id"] == "plan_b_sa_plscript")
