"""Opt the comparison fixtures into archived PLScript printings only."""
from loader import PACKS, load_characters_from_packs

PRINTINGS = tuple(sorted(PACKS.with_name("_packs_legacy").glob("*_plscript.json")))


def load_with_printings():
    return load_characters_from_packs(extra_packs=PRINTINGS)
