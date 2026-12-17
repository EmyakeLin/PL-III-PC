"""Focused regression suite for entry authors, the compiler and the executor.

Run with python -m unittest tests.entry_semantics.
"""
MODULES = (
    "tests.test_pls_interfaces",
    "tests.test_pls_restored",
    "tests.test_pls_contracts",
    "tests.test_pls_exposure",
    "tests.test_pls_event_source",
    "tests.test_pls_event_combat",
    "tests.test_pls_diagnostics",
    "tests.test_pls_operations",
    "tests.test_pls_hit_parts",
    "tests.test_pls_waa_east",
    "tests.test_pls_waa_cang",
    "tests.test_pls_plan_b",
    "tests.test_pls_sa",
    "tests.test_pls_printings",
    "tests.test_effect_ids",
    "tests.test_angel",
    "tests.test_empire_first_sequence",
    "tests.test_emyake",
    "tests.test_lin_yu_emyake",
    "tests.test_liu_yin",
    "tests.test_plan_b_sa",
    "tests.test_waa_east_four",
    "tests.test_carrier_challenge.CarrierTests",
    "tests.test_lan_qing",
    "tests.test_sp_characters",
    "tests.test_witness_residue",
    "tests.test_entry_authoring_contract",
    "tests.test_entry_execution_paths",
    "tests.test_die_response_semantics",
    "tests.test_range_amount_semantics",
    "tests.test_scheduled_effect_semantics",
    "tests.test_shared_status_entries",
    "tests.test_restricted_hand_play",
    "tests.test_rear_duel",
    "tests.test_shield_defense",
    "tests.test_attack_redirect",
    "tests.test_choose_character",
    "tests.test_cang_feng",
)


def load_tests(loader, suite, pattern):
    suite.addTests(loader.loadTestsFromNames(MODULES))
    return suite
