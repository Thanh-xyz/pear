"""Synthetic-only accounting tests: no clients, credentials, or model calls."""
from copy import deepcopy
import json

import pytest

from eval.chain_step_breakdown import main, summarize_chain_step_breakdown as summarize


def trace(step="solve", tier="pro", attempt=1, **changes):
    result = dict(step=step, tier=tier, attempt=attempt, text="SECRET_SOLUTION",
                  cost_usd=1.0, latency_s=2.0, input_tokens=3,
                  output_tokens=4, thinking_tokens=5)
    result.update(changes)
    return result


def record(config="C2", traces=None, **changes):
    traces = traces if traces is not None else [trace()]
    result = dict(id="synthetic", split="val", config=config, final_text="SECRET_SOLUTION",
                  traces=traces, total_calls=len(traces))
    for field in ("cost_usd", "latency_s", "input_tokens", "output_tokens", "thinking_tokens"):
        values = [t.get(field) for t in traces]
        result[field] = sum(values) if values and all(v is not None for v in values) else None
    result.update(changes)
    return result


@pytest.mark.parametrize("config,step", [("C0", "solve_zero_shot"), ("C1", "solve_cot")])
def test_direct(config, step):
    result = summarize([record(config, [trace(step)])])
    assert result["n_trace_calls"] == 1
    assert result["rows"][0]["step"] == step
    assert all(v["status"] == "match" for v in result["reconciliation"][0]["metrics"].values())


def test_retry_mix_verify_and_no_mutation():
    traces = [trace("analyze", "flash"), trace(), trace("verify", "flash", error="invalid_json"),
              trace(attempt=2), trace("verify", "flash", attempt=2)]
    data = [record("C2-mix", traces)]
    before = deepcopy(data)
    result = summarize(data)
    assert data == before
    assert result["n_records"] == 1 and result["n_trace_calls"] == 5
    assert sum(r["n_trace_calls"] for r in result["rows"]) == 5
    assert sum(r["cost_usd"]["strict_total"] for r in result["rows"]) == 5
    verify = next(r for r in result["rows"] if r["step"] == "verify")
    assert verify["n_records"] == 1 and verify["n_trace_calls"] == 2
    assert verify["n_error_calls"] == 1
    assert verify["cost_usd"]["share_of_scope"] == pytest.approx(.4)
    assert next(r for r in result["retry_rows"] if r["is_retry"])["n_trace_calls"] == 2
    assert result["scope_rows"][0]["output_tokens"]["strict_total"] == 20
    assert result["scope_rows"][0]["thinking_tokens"]["strict_total"] == 25
    assert "SECRET_SOLUTION" not in json.dumps(result)


def test_c2_retry_c3_modes_and_split():
    data = [record("C2", [trace("analyze"), trace(), trace("verify"),
                           trace(attempt=2), trace("verify", attempt=2)])]
    for mode in ("hint", "full"):
        data.append(record("C3", [trace("analyze"), trace(), trace("verify"), trace("tutor")], mode=mode))
    data.append(record("C3", [trace("tutor")], tutor_mode="hint", split="test"))
    result = summarize(data)
    assert len(result["scope_rows"]) == 4
    assert result["n_trace_calls"] == 14
    assert len([r for r in result["rows"] if r["step"] == "tutor"]) == 3


def test_failure_unknown_and_partial_traces():
    data = [record(traces=[trace("analyze"), trace(error="transport", cost_usd=None, latency_s=None)],
                   final_text=None, error="failed"),
            record(id="missing", traces=[], cost_usd=8),
            record(id="partial", total_calls=4),
            record(id="absent", traces=None)]
    data[-1].pop("traces")
    result = summarize(data)
    metric = result["scope_rows"][0]["cost_usd"]
    assert metric["known_subtotal"] == 2
    assert metric["coverage"] == pytest.approx(2/3)
    assert metric["strict_total"] is None
    assert all(r["metrics"]["cost_usd"]["status"] == "not_checkable" for r in result["reconciliation"])
    unknown = summarize([record(traces=[trace(cost_usd=None)])])["rows"][0]["cost_usd"]
    assert unknown["known_subtotal"] is None and unknown["coverage"] == 0


def test_mismatch_tolerance_zero_and_duplicate_trace_entries():
    result = summarize([record(traces=[trace(), trace()], cost_usd=7, latency_s=4 + 1e-8)])
    checks = result["reconciliation"][0]["metrics"]
    assert checks["cost_usd"]["status"] == "mismatch"
    assert checks["latency_s"]["status"] == "match"
    assert result["rows"][0]["n_trace_calls"] == 2
    zero = summarize([record(traces=[trace(cost_usd=0)])])["rows"][0]["cost_usd"]
    assert zero["strict_total"] == 0 and zero["share_of_scope"] is None


@pytest.mark.parametrize("changes", [{"cost_usd": -1}, {"latency_s": True},
    {"thinking_tokens": 1.5}, {"cost_usd": float("nan")}, {"attempt": 0},
    {"tier": ""}, {"step": "bad"}, {"input_tokens": 10**400}])
def test_invalid_trace(changes):
    row = record()
    row["traces"] = [trace(**changes)]
    with pytest.raises(ValueError):
        summarize([row])


def test_empty_missing_cli(tmp_path, capsys):
    assert summarize([])["rows"] == []
    row = record()
    row.pop("traces")
    assert summarize([row])["scope_rows"][0]["cost_usd"]["strict_total"] is None
    path = tmp_path / "synthetic.jsonl"
    path.write_text(json.dumps(record("C0", [trace("solve_zero_shot")])) + "\n")
    assert main([str(path)]) == 0
    assert json.loads(capsys.readouterr().out)["n_trace_calls"] == 1
    with pytest.raises(ValueError):
        summarize([row, row])
