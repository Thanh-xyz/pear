"""Offline adapter tests using a synthetic, AP10102-bound val packet."""
from hashlib import sha256
import json

import pytest

from scripts import plan_chain_val_calls
from scripts import reconcile_chain_val_steps as adapter
from scripts import summarize_chain_val_panel as panel


def write(path, records):
    path.write_text("".join(json.dumps(row) + "\n" for row in records), encoding="utf-8")
    return path


@pytest.fixture
def packet(tmp_path, monkeypatch):
    questions = [
        {"id": f"Q{i:02}", "split": "val", "label": 3 if i < 10 else 2,
         "question": f"fixture question {i}", "answer": "mock", "answer_type": "text"}
        for i in range(22)
    ]
    qpath = write(tmp_path / "questions.jsonl", questions)
    manifest = {"split": "val", "ids": 22, "by_label": {"2": 12, "3": 10},
                "output_sha256": {"questions.jsonl": sha256(qpath.read_bytes()).hexdigest()}}
    raw = json.dumps(manifest).encode()
    (tmp_path / "manifest.json").write_bytes(raw)
    monkeypatch.setattr(plan_chain_val_calls, "MANIFEST_SHA256", sha256(raw).hexdigest())
    return questions


def trace(step, tier="pro", attempt=1, *, error=None, cost=1.0):
    return {"step": step, "tier": tier, "attempt": attempt, "error": error,
            "cost_usd": cost, "latency_s": 2.0, "input_tokens": 3,
            "output_tokens": 4, "thinking_tokens": 5}


def records_for(config, q):
    if config == "C0":
        traces = [trace("solve_zero_shot")]
    elif config == "C1":
        traces = [trace("solve_cot")]
    elif config == "C2":
        traces = [trace("analyze"), trace("solve"), trace("verify"),
                  trace("solve", attempt=2), trace("verify", attempt=2)]
    else:
        traces = [trace("analyze", "flash"), trace("solve"),
                  trace("verify", "flash", error="invalid_json"),
                  trace("solve", attempt=2), trace("verify", "flash", attempt=2)]
    return {"id": q["id"], "split": "val", "label": q["label"], "config": config,
            "final_text": "synthetic answer",
            "manifest_sha256": ("a" if config == "C0" else "b" if config == "C1" else
                                "c" if config == "C2" else "d") * 64,
            "traces": traces, "total_calls": len(traces),
            "cost_usd": sum(t["cost_usd"] for t in traces),
            "latency_s": sum(t["latency_s"] for t in traces),
            "input_tokens": sum(t["input_tokens"] for t in traces),
            "output_tokens": sum(t["output_tokens"] for t in traces),
            "thinking_tokens": sum(t["thinking_tokens"] for t in traces)}


def test_four_configs_retries_and_manual_totals(packet, tmp_path, monkeypatch):
    rows = [records_for(cfg, q) for cfg in panel.CONFIGS for q in packet]
    checkpoint = write(tmp_path / "mock.jsonl", rows)
    monkeypatch.setattr(adapter.plan_chain_val_calls, "plan", lambda *a, **k: {
        "max_verify_retries": 2, "transport_retries_included": False,
        "transport_attempts": None, "scenarios": {"fixture": {"logical_calls": 999}}})
    result = adapter.reconcile([checkpoint], simulated=True, directory=tmp_path)
    assert result["simulated"] is True
    assert result["task_id"] == "AP10301b"
    assert result["panel"]["checkpoint_checker"] == "AP10102"
    assert len(result["observed"]["configs"]) == 4
    by_config = {row["config"]: row for row in result["observed"]["configs"]}
    for cfg, row in by_config.items():
        assert row["coverage"]["expected_ids"] == row["coverage"]["observed_ids"] == 22
        assert row["coverage"]["observed_trace_calls"] == (22 if cfg in ("C0", "C1") else 110)
    c2mix = by_config["C2-mix"]
    verify = next(row for row in c2mix["step_by_tier"] if row["step"] == "verify")
    assert verify["tier"] == "flash" and verify["n_trace_calls"] == 44
    assert next(row for row in c2mix["retry"] if row["is_retry"])["n_trace_calls"] == 44
    assert next(row for row in c2mix["scope_totals"])["output_tokens"]["strict_total"] == 440
    assert next(row for row in c2mix["scope_totals"])["thinking_tokens"]["strict_total"] == 550
    assert result["predicted"]["scenarios"]["fixture"]["logical_calls"] == 999
    output = tmp_path / "result.json"
    assert adapter.main(["--panel", str(tmp_path), "--checkpoint", str(checkpoint),
                         "--output", str(output), "--simulated"]) == 0
    exported = json.loads(output.read_text(encoding="utf-8"))
    assert exported["simulated"] is True and len(exported["observed"]["configs"]) == 4


def test_separates_missing_trace_call_mismatch_and_cost_mismatch(packet, tmp_path, monkeypatch):
    rows = [records_for("C0", q) for q in packet[:3]]
    rows[0]["cost_usd"] += 0.5
    rows[1].pop("traces")
    rows[2]["total_calls"] += 1
    checkpoint = write(tmp_path / "partial.jsonl", rows)
    monkeypatch.setattr(adapter.plan_chain_val_calls, "plan", lambda *a, **k: {
        "max_verify_retries": 2, "transport_retries_included": False,
        "transport_attempts": None, "scenarios": {}})
    result = adapter.reconcile([checkpoint], simulated=True, directory=tmp_path)
    c0 = result["observed"]["configs"][0]
    assert c0["coverage"]["records_with_missing_or_empty_trace"] == 1
    assert c0["coverage"]["total_calls_mismatch_records"] == 1
    assert c0["coverage"]["total_cost_mismatch_records"] == 1
    checks = c0["reconciliation"]
    assert checks[0]["metrics"]["cost_usd"]["status"] == "mismatch"
    assert checks[1]["metrics"]["cost_usd"]["status"] == "not_checkable"
    assert c0["scope_totals"][0]["cost_usd"]["strict_total"] is None


def test_unknown_trace_telemetry_is_not_zero_or_cost_mismatch(packet, tmp_path, monkeypatch):
    row = records_for("C0", packet[0])
    row["traces"][0]["cost_usd"] = None
    row["cost_usd"] = None
    row["traces"][0]["input_tokens"] = None
    row["input_tokens"] = None
    checkpoint = write(tmp_path / "unknown.jsonl", [row])
    monkeypatch.setattr(adapter.plan_chain_val_calls, "plan", lambda *a, **k: {
        "max_verify_retries": 2, "transport_retries_included": False,
        "transport_attempts": None, "scenarios": {}})
    result = adapter.reconcile([checkpoint], simulated=True, directory=tmp_path)
    c0 = result["observed"]["configs"][0]
    assert c0["reconciliation"][0]["metrics"]["cost_usd"]["status"] == "not_checkable"
    assert c0["reconciliation"][0]["metrics"]["input_tokens"]["status"] == "not_checkable"
    assert c0["scope_totals"][0]["cost_usd"]["known_subtotal"] is None
    assert c0["scope_totals"][0]["input_tokens"]["strict_total"] is None
    assert c0["scope_totals"][0]["thinking_tokens"]["strict_total"] == 5


def test_ap10102_rejects_duplicate_out_of_scope_and_bad_split(packet, tmp_path, monkeypatch):
    monkeypatch.setattr(adapter.plan_chain_val_calls, "plan", lambda *a, **k: {
        "max_verify_retries": 2, "transport_retries_included": False,
        "transport_attempts": None, "scenarios": {}})
    valid = records_for("C0", packet[0])
    for change, message in (({"id": "outside"}, "outside pinned"),
                            ({"split": "train"}, "expected val")):
        path = write(tmp_path / "invalid.jsonl", [{**valid, **change}])
        with pytest.raises(ValueError, match=message):
            adapter.reconcile([path], simulated=True, directory=tmp_path)
    path = write(tmp_path / "duplicate.jsonl", [valid, valid])
    with pytest.raises(ValueError, match="duplicate"):
        adapter.reconcile([path], simulated=True, directory=tmp_path)
