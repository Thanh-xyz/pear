"""Public-boundary counter regressions using synthetic, offline trajectories."""
from copy import deepcopy
import itertools
import json

import pytest

from eval.chain_retry_trajectories import (
    summarize_chain_retry_jsonl,
    summarize_chain_retry_trajectories as summarize,
)


def record(config):
    if config == "C0":
        traces = [{"step": "solve_zero_shot", "attempt": 1}]
    else:
        traces = [
            {"step": "analyze", "attempt": 1},
            {"step": "solve", "attempt": 1},
            {"step": "verify", "attempt": 1, "parsed_json": {"hop_le": True}},
        ]
        if config == "C3":
            traces.append({"step": "tutor", "attempt": 1})
    return dict(id=config, split="val", config=config, final_text="synthetic",
                traces=traces, total_calls=len(traces),
                verify_loops=0 if config == "C0" else 1)


@pytest.mark.parametrize("config", ["C0", "C2", "C3"])
@pytest.mark.parametrize("field", ["total_calls", "verify_loops"])
@pytest.mark.parametrize("bad", [True, False, 0.0, 1.0, 3.0, 4.0, -1, "1"])
@pytest.mark.parametrize("boundary", ["records", "jsonl"])
def test_invalid_counters_rejected_before_diagnostics(tmp_path, config, field, bad, boundary):
    row = record(config)
    row[field] = bad
    before = deepcopy(row)
    # Include values numerically equal to the observed counts: bool/int and
    # integral-float/int equality must never make coverage look complete.
    with pytest.raises(ValueError, match=rf"{field} must be nonnegative integer or null"):
        if boundary == "records":
            summarize([row])
        else:
            path = tmp_path / "counter.jsonl"
            path.write_text(json.dumps(row) + "\n", encoding="utf-8")
            summarize_chain_retry_jsonl(path)
    assert row == before


@pytest.mark.parametrize("config", ["C0", "C2", "C3"])
@pytest.mark.parametrize("field", ["total_calls", "verify_loops"])
@pytest.mark.parametrize("state", ["valid", "missing", "null", "mismatch"])
def test_optional_and_integer_counters_remain_distinct(tmp_path, config, field, state):
    row = record(config)
    if state == "missing":
        row.pop(field)
    elif state == "null":
        row[field] = None
    elif state == "mismatch":
        row[field] += 1
    result = summarize([row])
    item = result["trajectories"][0]
    expected_findings = []
    if field == "total_calls" and state in ("missing", "null"):
        expected_findings = ["total_calls_unknown"]
    elif state == "mismatch":
        expected_findings = [f"{field}_mismatch"]
    assert item["findings"] == expected_findings
    assert item["terminal"] == ("no_verify" if config == "C0" else "pass_first")
    assert item["trace_coverage_complete"] is (field != "total_calls" or state == "valid")
    assert item["total_calls_match"] is (
        None if field == "total_calls" and state in ("missing", "null")
        else not (field == "total_calls" and state == "mismatch")
    )
    group = result["rows"][0]
    assert group["n_total_calls_unknown"] == int("total_calls_unknown" in expected_findings)
    assert group["n_total_calls_mismatch"] == int("total_calls_mismatch" in expected_findings)
    assert item["retry_budget_exhausted"] is None
    path = tmp_path / "counter.jsonl"
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    assert summarize_chain_retry_jsonl(path) == result
    assert json.loads(json.dumps(result, allow_nan=False)) == result


def test_counter_findings_preserve_records_and_permutation_invariance():
    rows = [record(config) for config in ("C0", "C2", "C3")]
    rows[0]["total_calls"] = None
    rows[1]["verify_loops"] = 8
    rows[2]["total_calls"] = 9
    before = deepcopy(rows)
    expected = summarize(rows)
    for permutation in itertools.permutations(rows):
        result = summarize(permutation)
        assert result == expected
        assert result["n_total"] == len(result["trajectories"]) == 3
        assert sum(result["terminal_counts"].values()) == 3
        assert sum(group["n_total"] for group in result["rows"]) == 3
        assert json.loads(json.dumps(result, allow_nan=False)) == result
    assert rows == before


@pytest.mark.parametrize("config", ["C2", "C3"])
def test_reject_terminal_not_changed_by_counter_findings(config):
    row = record(config)
    if config == "C3":
        row["traces"].pop()
        row["traces"][-1]["error"] = "verify_failed"
        row["error"] = "step_error"
        row["final_text"] = None
    row["traces"][-1]["parsed_json"] = {"hop_le": False}
    row["total_calls"] = 99
    row["verify_loops"] = 99
    item = summarize([row])["trajectories"][0]
    assert item["terminal"] == "rejected_at_end"
    assert item["findings"] == ["total_calls_mismatch", "verify_loops_mismatch"]
    assert item["retry_budget_exhausted"] is None
    assert "correct" not in item
