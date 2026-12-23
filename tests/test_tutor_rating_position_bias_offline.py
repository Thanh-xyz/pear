from copy import deepcopy
import json
import socket

import pytest

from eval.chain_eval import RUBRIC_CRITERIA
from eval.tutor_review_packet import _hash, validate_tutor_review_packet
from examples.tutor_rating_position_bias_offline import (
    build_crossover, build_fixture, fixture_returns, offline_only, paired_analysis,
    run_example,
)


@pytest.fixture
def setup():
    packet = build_fixture()
    crossover = build_crossover(packet)
    return packet, crossover, deepcopy(crossover["mapping"])


def test_reproducible_export_and_blinding(tmp_path):
    first = run_example(tmp_path)
    assert first == run_example()
    packet, cross = first["packet"], first["crossover"]
    assert validate_tutor_review_packet(packet)["n_not_reviewed"] == 8
    assert cross["schedules"]["A"] == cross["schedules"]["B"][::-1]
    assert {i["payload"]["mode"] for i in packet["items"]} == {"hint", "full"}
    bindings = {entry["review_id"]: entry for entry in cross["mapping"]["entries"]}
    config_names = {entry["config"] for entry in bindings.values()}
    for name, rows in cross["schedules"].items():
        assert cross["schedule_hashes"][name] == _hash(rows)
        assert json.loads((tmp_path / "reviewer" / f"schedule_{name}.json").read_text()) == rows
        for row in rows:
            assert "config" not in row and "id" not in row and "payload_hash" not in row
            binding = bindings[row["review_id"]]
            assert row["question"] == f"Synthetic question {binding['id']}; not a real evaluation."
            assert row["response"] == f"Synthetic response {binding['id']} {binding['mode']}; fixture only."
            for field in ("question", "response"):
                assert all(config not in row[field] for config in config_names)
            assert row["review_status"] == "not_reviewed"
            assert row["reviewer_kind"] is None
            assert set(row["scores"]) == set(RUBRIC_CRITERIA)
    unsigned = deepcopy(first)
    assert unsigned.pop("result_hash") == _hash(unsigned)
    with pytest.raises(FileExistsError):
        run_example(tmp_path)


@pytest.mark.parametrize("arm,expected", [("content_invariant", 0), ("early_bonus", -1)])
def test_hand_computed_effects_and_return_order(setup, arm, expected):
    packet, cross, reference = setup
    returned = fixture_returns(packet, cross, arm)
    result = paired_analysis(packet, cross, returned, reference_mapping=reference)
    assert len(result["cells"]) == 32
    for cell in result["cells"]:
        assert cell["position_a"] + cell["position_b"] == 9
        assert cell["signed_late_minus_early"] == expected
        # Early bonus is lost for early A items and gained for late A items.
        assert cell["signed_b_minus_a"] == (expected if cell["position_a"] <= 4 else -expected)
    total = result["summaries"][0]
    assert total["n_expected_pairs"] == total["n_pairs"] == 32
    assert total["n_identities"] == 8
    assert total["signed_b_minus_a"] == 0  # cancellation is NOT evidence of no position effect
    for row in result["summaries"]:
        assert row["signed_late_minus_early"] == expected
    returned["A"].reverse()
    returned["B"] = returned["B"][3:] + returned["B"][:3]
    assert result == paired_analysis(packet, cross, returned, reference_mapping=reference)
    assert all(row["reviewer_kind"] == "fixture" for rows in returned.values() for row in rows)


@pytest.mark.parametrize("mutation", ["mapping", "payload", "schedule", "hash", "policy", "seed"])
def test_corruption_rejected(setup, mutation):
    packet, cross, reference = setup
    returned = fixture_returns(packet, cross, "early_bonus")
    if mutation == "mapping":
        cross["mapping"]["entries"][0]["id"] = "002"
        cross["mapping"]["mapping_hash"] = _hash(cross["mapping"]["entries"])
    elif mutation == "payload":
        packet["items"][0]["payload"]["response"] += " tampered"
    elif mutation == "schedule":
        cross["schedules"]["B"].reverse()
        cross["schedule_hashes"]["B"] = _hash(cross["schedules"]["B"])
    elif mutation == "hash":
        cross["mapping"]["entries"][0]["payload_hash"] = "0" * 64
    elif mutation == "policy":
        cross["policy"]["early_bonus"] = 2
    else:
        cross = build_crossover(packet, seed=297)
    with pytest.raises(ValueError):
        paired_analysis(packet, cross, returned, reference_mapping=reference)


@pytest.mark.parametrize("mutation", ["duplicate", "missing", "content", "human", "judge", "score"])
def test_invalid_returns_rejected(setup, mutation):
    packet, cross, reference = setup
    returned = fixture_returns(packet, cross, "early_bonus")
    row = returned["A"][0]
    if mutation == "duplicate":
        returned["A"][1] = deepcopy(row)
    elif mutation == "missing":
        returned["B"].pop()
    elif mutation == "content":
        row["response"] += "changed"
    elif mutation in {"human", "judge"}:
        row["reviewer_kind"] = mutation
    else:
        row["scores"][RUBRIC_CRITERIA[0]] = 6
    with pytest.raises(ValueError):
        paired_analysis(packet, cross, returned, reference_mapping=reference)


def test_network_blocked():
    with offline_only():
        for call in (lambda: socket.socket(), lambda: socket.getaddrinfo("example.com", 443),
                     lambda: socket.create_connection(("example.com", 443))):
            with pytest.raises(RuntimeError, match="network disabled"):
                call()
        assert run_example()["live_calls"] == 0
