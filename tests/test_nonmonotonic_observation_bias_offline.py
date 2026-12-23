"""Hand-counted negative controls; no real labels, network, or model calls."""
import copy
import json

import pytest

from eval.nonmonotonic_review import PAIRS, payload_hash, validate_review_packet
from examples.nonmonotonic_observation_bias_offline import (
    evaluate_observed, fixture_rows, observation_masks, observe, run_example,
)


@pytest.mark.parametrize("name,counts,denominators,ids", [
    ("complete", [2, 2, 2], [8, 8, 8],
     [["syn-003", "syn-004"], ["syn-002", "syn-004"], ["syn-002", "syn-006"]]),
    ("cascade", [0, 0, 0], [4, 2, 2], [[], [], []]),
    ("no_pro", [2, 0, 0], [8, 0, 0], [["syn-003", "syn-004"], [], []]),
])
def test_hand_counts(name, counts, denominators, ids):
    oracle, masks = fixture_rows(), observation_masks()
    before = copy.deepcopy((oracle, masks))
    rows = observe(oracle, masks[name])
    rows_before = copy.deepcopy(rows)
    result = evaluate_observed(rows)
    assert (oracle, masks) == before
    assert rows == rows_before
    packet = result["packet"]
    assert len(rows) == 8
    assert validate_review_packet(packet)["n_cases"] == sum(counts)
    for pair, count, denominator, expected_ids in zip(PAIRS, counts, denominators, ids):
        metric = f"{pair[0]}_ok_{pair[1]}_wrong"
        for summary in (result["analysis"]["overall"], result["analysis"]["by_source"][0]):
            assert summary[metric] == count
            assert summary[metric + "_denominator"] == denominator
            assert summary[metric + "_ids"] == expected_ids
            assert summary[metric + "_rate"] == (count / denominator if denominator else None)
        cases = [c for c in packet["cases"] if c["pair"] == list(pair)]
        assert [c["id"] for c in cases] == expected_ids
        for case in cases:
            assert case["observed_correctness"][pair[0]] is True
            assert case["observed_correctness"][pair[1]] is False
            assert case["denominator"] == denominator
            assert case["review_status"] == "not_reviewed"


def test_every_hidden_cell_flip_is_unobservable():
    oracle, mask = fixture_rows(), observation_masks()["cascade"]
    baseline = evaluate_observed(observe(oracle, mask))
    changed = 0
    for i, row in enumerate(oracle):
        for tier, visible in zip(("local", "flash", "pro"), mask[row["id"]]):
            if visible:
                continue
            alternate = copy.deepcopy(oracle)
            alternate[i][f"correct_{tier}"] = not row[f"correct_{tier}"]
            assert evaluate_observed(observe(alternate, mask)) == baseline
            changed += 1
    assert changed == 10


def test_routing_metadata_cannot_supply_missing_correctness():
    rows = observe(fixture_rows(), observation_masks()["cascade"])
    baseline = evaluate_observed(rows)["analysis"]
    for row in rows:
        row["label"], row["predicted_tier"] = 0, 0
    result = evaluate_observed(rows)
    assert result["analysis"] == baseline
    assert result["packet"]["cases"] == []
    assert sum(r["correct_pro"] is None for r in result["packet"]["inputs"]) == 6


def test_json_hash_and_nonidentification():
    result = run_example()
    assert json.loads(json.dumps(result, allow_nan=False)) == result
    assert result["fixture_hash"] == payload_hash({"oracle": fixture_rows(), "masks": observation_masks()})
    assert result["fixture_hash"] == "2c84b5880a5c848e39a68ccad56e99aa08f3b8817a9c099d611a289d96e4406d"
    assert result["hidden_oracle_control"]["same_observed_result_and_packet"] is True
    metric = "local_ok_pro_wrong_rate"
    assert result["results"]["complete"]["analysis"]["overall"][metric] == 0.25
    assert result["hidden_oracle_control"]["alternate_full_scope"]["overall"][metric] == 0
    assert result["results"]["cascade"]["analysis"]["overall"][metric] == 0
    assert run_example() == result
