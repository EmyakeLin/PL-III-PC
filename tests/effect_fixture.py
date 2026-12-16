"""Keep isolated opcode tests free of unrelated pack listeners and caps."""
from functools import lru_cache
from loader import load_characters_from_packs


@lru_cache(maxsize=1)
def _native_ids():
    return tuple(load_characters_from_packs()[0]["status_rules"])


def empty_status_rules(*test_effects):
    return {key: {} for key in (*_native_ids(), *test_effects)}
