"""Unit tests for defer-only audited disposition of uncertain cloud generation POSTs."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

import pytest

from src.collection_cloud_defer import (
    DEFERRED_REASON,
    DEFERRED_STATUS,
    apply_defer,
    propose_defer,
)
from src.collection_ledger import Ledger, LedgerBlocked, initialize


def _make_uncertain_cloud_job(
    tmp_path: Path,
    *,
    tier: str = "flash",
    gen_status_code: int | None = None,
    with_transport_body: bool = False,
) -> tuple[Path, Path, str]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    job_dir = tmp_path / "job"
    reg_path = tmp_path / "registry.json"
    pin_file = tmp_path / "pin.txt"
    pin_file.write_text("pinned\n", encoding="utf-8")
    pin_hash = sha256(pin_file.read_bytes()).hexdigest()

    plan = {
        "job_key": "test-cloud-defer",
        "dataset_sha256": "a" * 64,
        "input_pins": [{"path": str(pin_file), "sha256": pin_hash}],
        "runtime_pins": [],
        "policy": {
            "max_http": 20,
            "max_generation_attempts": 10,
            "max_output_tokens": 50000,
            "max_aux_http": 5,
            "max_modeled_cost_usd": 5.0,
        },
    }
    slots = [
        {"id": "q1", "slot_key": f"q1/{tier}", "tier": tier},
        {"id": "q2", "slot_key": f"q2/{tier}", "tier": tier},
    ]
    initialize(job_dir, plan, slots, registry_path=reg_path)

    with Ledger(job_dir, registry_path=reg_path) as ledger:
        attempt_id = ledger.begin_attempt(f"q1/{tier}", "chunk-1")
        meta_http_id = ledger.reserve_http(attempt_id, "metadata", 0, 0)
        ledger.http_result(meta_http_id, 200, {})
        gen_http_id = ledger.reserve_http(attempt_id, "generation", 3072, 0.02338816)
        if gen_status_code is not None:
            ledger.http_result(gen_http_id, gen_status_code, {})
        if with_transport_body:
            (job_dir / "transport").mkdir(parents=True, exist_ok=True)
            (job_dir / "transport" / f"{gen_http_id}.json").write_text("{}", encoding="utf-8")
        ledger.finish_attempt(attempt_id, "uncertain", reason="client_or_transport_error")
    return job_dir, reg_path, attempt_id


def test_propose_and_apply_defer_preserves_counters_and_clears_manual_block(tmp_path):
    job_dir, reg_path, attempt_id = _make_uncertain_cloud_job(tmp_path, tier="flash", gen_status_code=None)
    proposal_path = tmp_path / "defer.json"

    prop = propose_defer(job_dir, attempt_id, proposal_path, registry_path=reg_path)
    assert prop["status"] == "PROPOSED_NOT_APPLIED"
    assert prop["slot_requeued"] is False
    assert prop["reservations_refunded"] is False

    with Ledger(job_dir, registry_path=reg_path) as ledger:
        before = ledger.snapshot()
        assert before["manual_blocked"] is True
        assert before["slot_counts"]["uncertain"] == 1

    res = apply_defer(job_dir, proposal_path, prop["sha256"], registry_path=reg_path)
    assert res["status"] == "APPLIED_DEFERRED_NO_REQUEUE"
    assert res["event"]["slot_requeued"] is False
    assert res["event"]["reservations_refunded"] is False

    # Idempotent repeat returns ALREADY_APPLIED
    repeat = apply_defer(job_dir, proposal_path, prop["sha256"], registry_path=reg_path)
    assert repeat["status"] == "ALREADY_APPLIED"

    with Ledger(job_dir, registry_path=reg_path) as ledger:
        after = ledger.snapshot()
        assert after["manual_blocked"] is False
        assert after["slot_counts"].get("uncertain", 0) == 0
        assert after["slot_counts"][DEFERRED_STATUS] == 1
        assert after["slot_counts"]["pending"] == 1  # q2 only — q1 was NEVER requeued!
        assert after["http"] == before["http"]
        assert after["generation_attempts"] == before["generation_attempts"]
        assert after["output_tokens_reserved"] == before["output_tokens_reserved"]
        assert after["modeled_cost_reserved_decimal"] == before["modeled_cost_reserved_decimal"]
        slot_row = ledger.db.execute("SELECT status, reason FROM slots WHERE slot_key='q1/flash'").fetchone()
        assert (slot_row["status"], slot_row["reason"]) == (DEFERRED_STATUS, DEFERRED_REASON)


def test_refuses_local_tier_and_answered_http_and_transport_body(tmp_path):
    job_local, reg_local, att_local = _make_uncertain_cloud_job(tmp_path / "local", tier="local")
    with pytest.raises(LedgerBlocked, match="cloud_defer_requires_uncertain_cloud_transport"):
        propose_defer(job_local, att_local, tmp_path / "p_local.json", registry_path=reg_local)

    job_answered, reg_ans, att_ans = _make_uncertain_cloud_job(tmp_path / "ans", tier="flash", gen_status_code=500)
    with pytest.raises(LedgerBlocked, match="cloud_defer_requires_unanswered_generation_post"):
        propose_defer(job_answered, att_ans, tmp_path / "p_ans.json", registry_path=reg_ans)

    job_body, reg_body, att_body = _make_uncertain_cloud_job(tmp_path / "body", tier="pro", with_transport_body=True)
    with pytest.raises(LedgerBlocked, match="cloud_defer_requires_unanswered_generation_post"):
        propose_defer(job_body, att_body, tmp_path / "p_body.json", registry_path=reg_body)


def test_refuses_hash_drift_on_apply(tmp_path):
    job_dir, reg_path, attempt_id = _make_uncertain_cloud_job(tmp_path)
    proposal_path = tmp_path / "defer.json"
    propose_defer(job_dir, attempt_id, proposal_path, registry_path=reg_path)
    with pytest.raises(LedgerBlocked, match="cloud_defer_proposal_hash_drift"):
        apply_defer(job_dir, proposal_path, "0" * 64, registry_path=reg_path)


def test_runtime_snapshot_isolation_and_fail_closed_pins(tmp_path):
    job_dir = tmp_path / "job"
    reg_path = tmp_path / "registry.json"
    pin_file = tmp_path / "pin.txt"
    pin_file.write_text("pinned\n", encoding="utf-8")
    live_runtime = tmp_path / "runtime_mod.py"
    live_runtime.write_bytes(b"v1-runtime")
    plan = {
        "job_key": "test-cloud-defer-rt",
        "dataset_sha256": "a" * 64,
        "input_pins": [{"path": str(pin_file), "sha256": sha256(pin_file.read_bytes()).hexdigest()}],
        "runtime_pins": [{"path": str(live_runtime), "sha256": sha256(b"v1-runtime").hexdigest()}],
        "policy": {
            "max_http": 20,
            "max_generation_attempts": 10,
            "max_output_tokens": 50000,
            "max_aux_http": 5,
            "max_modeled_cost_usd": 5.0,
        },
    }
    slots = [{"id": "q1", "slot_key": "q1/flash", "tier": "flash"}]
    initialize(job_dir, plan, slots, registry_path=reg_path)
    snap_runtime = job_dir / "runtime" / "runtime_mod.py"
    assert snap_runtime.is_file()

    with Ledger(job_dir, registry_path=reg_path) as ledger:
        attempt_id = ledger.begin_attempt("q1/flash", "chunk-1")
        meta_http_id = ledger.reserve_http(attempt_id, "metadata", 0, 0)
        ledger.http_result(meta_http_id, 200, {})
        ledger.reserve_http(attempt_id, "generation", 3072, 0.02338816)
        ledger.finish_attempt(attempt_id, "uncertain", reason="client_or_transport_error")

    # Live repo file changes, but job runtime snapshot still matches pin -> succeeds.
    live_runtime.write_bytes(b"v2-live-changed")
    proposal_path = tmp_path / "defer.json"
    prop = propose_defer(job_dir, attempt_id, proposal_path, registry_path=reg_path)
    res = apply_defer(job_dir, proposal_path, prop["sha256"], registry_path=reg_path)
    assert res["status"] == "APPLIED_DEFERRED_NO_REQUEUE"

    # Tampering with job runtime snapshot fails closed.
    snap_runtime.write_bytes(b"tampered-snapshot")
    with pytest.raises(ValueError, match="hash drift"):
        propose_defer(job_dir, attempt_id, tmp_path / "defer2.json", registry_path=reg_path)

    # Restoring snapshot but tampering with input_pins also fails closed.
    snap_runtime.write_bytes(b"v1-runtime")
    pin_file.write_text("tampered input\n", encoding="utf-8")
    with pytest.raises(ValueError, match="hash drift"):
        propose_defer(job_dir, attempt_id, tmp_path / "defer3.json", registry_path=reg_path)
