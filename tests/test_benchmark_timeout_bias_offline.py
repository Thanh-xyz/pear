"""Deterministic reference and metamorphic checks; no network or sleeping."""
import copy
import json
import random

import pytest

from examples.benchmark_timeout_bias_offline import main, summarize_fixture, synthetic_fixture


def _by_config(result):
    return {r["config_name"]: r for r in result["summaries"]}


def test_reference_and_survivorship_rank_reversal():
    result = summarize_fixture(synthetic_fixture())
    fast, reliable = (_by_config(result)[c] for c in ("timeout_heavy", "reliable"))
    assert result["official_benchmark"] is False
    assert fast["n_attempted"] == reliable["n_attempted"] == 8
    assert (fast["n_completed"], fast["n_timeout"], fast["n_transport_error"]) == (3, 4, 1)
    assert (reliable["n_completed"], reliable["n_timeout"], reliable["n_transport_error"]) == (7, 0, 1)
    assert fast["completion_rate"] == .375
    assert reliable["completion_rate"] == .875
    assert fast["n_latency_known"] == reliable["n_latency_known"] == 7
    assert fast["n_timeout_elapsed_known"] == 4
    assert fast["n_success_latency_known"] == 2
    assert reliable["n_success_latency_known"] == 6
    assert fast["success_only_p50_ms"] == 15
    assert fast["success_only_p95_ms"] == pytest.approx(19.5)
    assert reliable["success_only_p50_ms"] == 150
    assert reliable["success_only_p95_ms"] == pytest.approx(195)
    assert fast["observed_attempt_elapsed_p50_ms"] == 1000
    assert fast["observed_attempt_elapsed_p95_ms"] == 1000
    assert reliable["observed_attempt_elapsed_p50_ms"] == 140
    assert reliable["observed_attempt_elapsed_p95_ms"] == pytest.approx(194)
    assert fast["success_only_p50_ms"] < reliable["success_only_p50_ms"]
    assert fast["completion_rate"] < reliable["completion_rate"]
    assert fast["observed_attempt_elapsed_p50_ms"] > reliable["observed_attempt_elapsed_p50_ms"]
    assert (fast["n_correctness_known"], fast["n_correct"]) == (3, 2)
    assert fast["accuracy_graded_completed"] == pytest.approx(2 / 3)
    assert fast["total_cost_usd"] is None
    assert fast["n_cost_unknown"] == 4
    assert fast["known_cost_subtotal_usd"] == pytest.approx(.032)
    assert reliable["total_cost_usd"] == pytest.approx(.072)


def test_row_permutation_invariance_and_input_not_mutated():
    original = synthetic_fixture()
    shuffled = copy.deepcopy(original)
    random.Random(221).shuffle(shuffled["records"])
    before = copy.deepcopy(shuffled)
    assert summarize_fixture(shuffled) == summarize_fixture(original)
    assert shuffled == before


def test_all_timeouts_are_ungraded_and_censored():
    fixture = synthetic_fixture()
    for row in fixture["records"]:
        row.update(transport_status="timeout", elapsed_ms=500, correct=None, cost_usd=None)
    for summary in summarize_fixture(fixture)["summaries"]:
        assert summary["completion_rate"] == 0
        assert summary["n_completed"] == summary["n_correctness_known"] == 0
        assert summary["n_timeout"] == summary["n_timeout_elapsed_known"] == 8
        assert summary["success_only_p50_ms"] is summary["success_only_p95_ms"] is None
        assert summary["observed_attempt_elapsed_p50_ms"] == 500
        assert summary["accuracy_graded_completed"] is None
        assert summary["known_cost_subtotal_usd"] is summary["total_cost_usd"] is None


def test_no_latency_is_unknown_not_zero_and_completion_is_still_known():
    fixture = synthetic_fixture()
    for row in fixture["records"]:
        row["elapsed_ms"] = None
    for summary in summarize_fixture(fixture)["summaries"]:
        assert summary["n_latency_known"] == 0
        assert summary["n_latency_unknown"] == 8
        assert summary["completion_rate"] > 0
        for key in ("success_only_p50_ms", "success_only_p95_ms",
                    "observed_attempt_elapsed_p50_ms", "observed_attempt_elapsed_p95_ms"):
            assert summary[key] is None


@pytest.mark.parametrize("field,value", [("elapsed_ms", -1), ("elapsed_ms", True),
    ("elapsed_ms", float("nan")), ("elapsed_ms", float("inf")),
    ("cost_usd", -1), ("cost_usd", "unknown"), ("correct", 1),
    ("id", 1), ("transport_status", "wrong_answer")])
def test_invalid_fields_rejected(field, value):
    fixture = synthetic_fixture()
    fixture["records"][0][field] = value
    with pytest.raises(ValueError):
        summarize_fixture(fixture)


def test_duplicate_unpaired_and_graded_timeout_rejected():
    fixture = synthetic_fixture()
    duplicate = copy.deepcopy(fixture)
    duplicate["records"].append(duplicate["records"][0])
    unpaired = copy.deepcopy(fixture)
    unpaired["records"].pop()
    graded_timeout = copy.deepcopy(fixture)
    graded_timeout["records"][2]["correct"] = False
    for bad in (duplicate, unpaired, graded_timeout, {"records": []}):
        with pytest.raises(ValueError):
            summarize_fixture(bad)


def test_empty_fixture_and_zero_measurements():
    assert summarize_fixture({"fixture_kind": "synthetic_timeout_bias_v1", "records": []})["summaries"] == []
    fixture = synthetic_fixture()
    for row in fixture["records"]:
        row.update(elapsed_ms=0, cost_usd=0)
    for summary in summarize_fixture(fixture)["summaries"]:
        assert summary["total_cost_usd"] == 0
        assert summary["observed_attempt_elapsed_p50_ms"] == 0


def test_cli_reads_synthetic_fixture(tmp_path, capsys):
    path = tmp_path / "synthetic.json"
    path.write_text(json.dumps(synthetic_fixture()))
    assert main(["--fixture", str(path)]) == 0
    assert json.loads(capsys.readouterr().out) == summarize_fixture(synthetic_fixture())
