from datetime import datetime, timedelta, timezone
import json
import sqlite3

import pytest

import src.collection_ledger as module
from src.collection_ledger import Ledger, LedgerBlocked, active_collection, initialize, registry_gate


NOW = datetime(2026, 12, 7, 8, tzinfo=timezone.utc)


def setup_job(tmp_path, **caps):
    job, registry = tmp_path / "job", tmp_path / "registry.json"
    plan = {
        "job_key": "dataset-and-contract-all-missing-slots",
        "dataset_sha256": "a" * 64,
        "policy": {
            "max_http": 12, "max_generation_attempts": 4,
            "max_output_tokens": 400, "max_modeled_cost_usd": 1.0,
            "max_aux_http": 2, **caps,
        },
    }
    slots = [{"slot_key": f"question-{index}:local", "id": f"question-{index}",
              "tier": "local", "model": "test-model", "generation_config_sha256": "b" * 64}
             for index in range(3)]
    initialize(job, plan, slots, registry_path=registry)
    return job, registry, plan, slots


def opened(case, now=NOW):
    return Ledger(case[0], registry_path=case[1], clock=lambda: now)


def post(ledger, slot, chunk="chunk-1", *, code=200, output=100, cost=.25):
    attempt = ledger.begin_attempt(slot["slot_key"], chunk)
    http = ledger.reserve_http(attempt, "generation", output_tokens=output, cost_usd=cost)
    ledger.http_result(http, code)
    return attempt


def response(slot):
    return {"id": slot["id"], "tier": slot["tier"], "model": slot["model"],
            "generation_config_sha256": slot["generation_config_sha256"],
            "text": "Đáp án: 2", "error": None, "correct": True}


def test_completed_response_and_reservations_survive_reopen_without_redispatch(tmp_path):
    case = setup_job(tmp_path)
    slot = case[3][0]
    with opened(case) as ledger:
        attempt = post(ledger, slot)
        ledger.finish_attempt(attempt, "complete", response(slot))
        ledger.finish_attempt(attempt, "complete", response(slot))  # exact idempotent commit only
        assert ledger.responses("chunk-1") == [response(slot)]
    with opened(case, NOW + timedelta(days=2)) as ledger:
        assert len(ledger.pending()) == 2
        assert ledger.responses() == [response(slot)]
        snap = ledger.snapshot()
        assert snap["http"] == snap["generation_attempts"] == 1
        assert snap["output_tokens_reserved"] == 100
        assert snap["modeled_cost_reserved_usd"] == .25
        assert snap["last_generation_at"] == {"local": NOW.timestamp()}
        with pytest.raises(LedgerBlocked, match="slot_not_pending"):
            ledger.begin_attempt(slot["slot_key"], "new-chunk")


def test_atomic_finish_rolls_back_response_when_slot_update_fails(tmp_path):
    case = setup_job(tmp_path)
    with opened(case) as ledger:
        slot = case[3][0]
        attempt = post(ledger, slot)
        ledger.db.execute("""CREATE TRIGGER injected_failure BEFORE UPDATE ON slots
            WHEN NEW.status='complete' BEGIN SELECT RAISE(FAIL, 'simulated disk/commit failure'); END""")
        with pytest.raises(sqlite3.IntegrityError):
            ledger.finish_attempt(attempt, "complete", response(slot))
        assert ledger.responses() == []
        assert ledger.attempt_records()[0]["state"] == "started"
    with opened(case) as ledger:
        assert ledger.snapshot()["slot_counts"]["uncertain"] == 1
        assert ledger.responses() == []
        with pytest.raises(LedgerBlocked, match="unresolved_attempts"):
            ledger.begin_attempt(case[3][1]["slot_key"], "new-chunk")


@pytest.mark.parametrize("responded", [False, True])
def test_crash_after_generation_intent_is_uncertain_even_when_http_returned(tmp_path, responded):
    case = setup_job(tmp_path)
    with opened(case) as ledger:
        attempt = ledger.begin_attempt(case[3][0]["slot_key"], "crashed")
        http = ledger.reserve_http(attempt, "generation", output_tokens=100, cost_usd=.2)
        if responded:
            ledger.http_result(http, 200)
    with opened(case) as ledger:
        assert ledger.snapshot()["manual_blocked"]
        assert ledger.snapshot()["http"] == 1
        assert ledger.snapshot()["output_tokens_reserved"] == 100
        assert ledger.attempt_records()[0]["reason"] == "crash_after_generation_intent"
        with pytest.raises(LedgerBlocked, match="unresolved_attempts"):
            ledger.reserve_http(None, "local_tags")


def test_crash_before_post_requeues_without_refunding_metadata(tmp_path):
    case = setup_job(tmp_path)
    with opened(case) as ledger:
        attempt = ledger.begin_attempt(case[3][0]["slot_key"], "crashed")
        ledger.reserve_http(attempt, "metadata")
    with opened(case) as ledger:
        assert len(ledger.pending()) == 3
        assert ledger.snapshot()["http"] == 1
        assert ledger.snapshot()["generation_attempts"] == 0
        assert not ledger.snapshot()["manual_blocked"]
        with pytest.raises(LedgerBlocked, match="chunk_already_stopped"):
            ledger.begin_attempt(case[3][0]["slot_key"], "crashed")
        assert ledger.begin_attempt(case[3][0]["slot_key"], "next")


def test_429_cooldown_persists_across_resume_and_never_refunds_or_retries_same_chunk(tmp_path):
    case = setup_job(tmp_path)
    with opened(case) as ledger:
        attempt = post(ledger, case[3][0], code=429)
        ledger.finish_attempt(attempt, "rate_limited", not_before=NOW + timedelta(seconds=120))
        assert ledger.snapshot()["not_before_epoch"] == NOW.timestamp() + 120
        with pytest.raises(LedgerBlocked, match="cooldown"):
            ledger.begin_attempt(case[3][0]["slot_key"], "next")
    with opened(case, NOW + timedelta(seconds=121)) as ledger:
        with pytest.raises(LedgerBlocked, match="chunk_already_stopped"):
            ledger.begin_attempt(case[3][0]["slot_key"], "chunk-1")
        attempt = post(ledger, case[3][0], chunk="next")
        ledger.finish_attempt(attempt, "complete", response(case[3][0]))
        snap = ledger.snapshot()
        assert (snap["http"], snap["generation_attempts"], snap["output_tokens_reserved"]) == (2, 2, 200)
        assert snap["modeled_cost_reserved_usd"] == .5
        assert snap["last_generation_at"]["local"] == NOW.timestamp() + 121


@pytest.mark.parametrize("not_before", [None, NOW, NOW - timedelta(seconds=1)])
def test_429_without_future_reset_requires_reconciliation(tmp_path, not_before):
    case = setup_job(tmp_path)
    with opened(case) as ledger:
        attempt = post(ledger, case[3][0], code=429)
        ledger.finish_attempt(attempt, "rate_limited", not_before=not_before)
        assert ledger.snapshot()["manual_blocked"]
        assert ledger.attempt_records()[0]["reason"] == "rate_limit_reset_unknown"
    with opened(case, NOW + timedelta(days=2)) as ledger:
        with pytest.raises(LedgerBlocked, match="unresolved_attempts"):
            ledger.begin_attempt(case[3][1]["slot_key"], "later")


@pytest.mark.parametrize("caps,reason", [
    ({"max_http": 1}, "global_http_cap"),
    ({"max_generation_attempts": 1}, "global_generation_cap"),
    ({"max_output_tokens": 100}, "global_output_cap"),
    ({"max_modeled_cost_usd": .25}, "global_modeled_cost_cap"),
])
def test_each_global_cap_persists_on_resume(tmp_path, caps, reason):
    case = setup_job(tmp_path, **caps)
    with opened(case) as ledger:
        attempt = post(ledger, case[3][0])
        ledger.finish_attempt(attempt, "complete", response(case[3][0]))
    with opened(case) as ledger:
        attempt = ledger.begin_attempt(case[3][1]["slot_key"], "later")
        with pytest.raises(LedgerBlocked, match=reason):
            ledger.reserve_http(attempt, "generation", output_tokens=100, cost_usd=.25)
        assert ledger.snapshot()["http"] == 1
        ledger.finish_attempt(attempt, "not_sent")


def test_auxiliary_cap_and_shared_http_counter(tmp_path):
    case = setup_job(tmp_path, max_aux_http=1)
    with opened(case) as ledger:
        first = ledger.reserve_http(None, "local_tags")
        ledger.http_result(first, 200)
    with opened(case) as ledger:
        with pytest.raises(LedgerBlocked, match="global_aux_http_cap"):
            ledger.reserve_http(None, "local_tags")
        assert ledger.snapshot()["http"] == ledger.snapshot()["aux_http"] == 1


def test_registry_prevents_new_root_and_missing_database_reset(tmp_path):
    case = setup_job(tmp_path)
    with pytest.raises(LedgerBlocked, match="already_registered"):
        initialize(tmp_path / "new-root", case[2], case[3], registry_path=case[1])
    assert not (tmp_path / "new-root").exists()
    (case[0] / "ledger.sqlite").unlink()
    with pytest.raises(LedgerBlocked, match="missing_no_reset"):
        with opened(case):
            pass
    with pytest.raises(LedgerBlocked, match="already_registered"):
        initialize(tmp_path / "new-root", case[2], case[3], registry_path=case[1])


def test_different_job_key_cannot_reset_same_dataset_allocation(tmp_path):
    case = setup_job(tmp_path)
    with pytest.raises(LedgerBlocked, match="dataset_allocation_already_registered"):
        initialize(tmp_path / "renamed-job", dict(case[2], job_key="another-key"), case[3], registry_path=case[1])


@pytest.mark.parametrize("code", [302, 401, 429, 500])
def test_crash_after_metadata_rejection_does_not_bypass_stop(tmp_path, code):
    case = setup_job(tmp_path)
    with opened(case) as ledger:
        attempt = ledger.begin_attempt(case[3][0]["slot_key"], "crashed")
        http = ledger.reserve_http(attempt, "metadata")
        ledger.http_result(http, code)
    with opened(case) as ledger:
        assert ledger.snapshot()["manual_blocked"]
        assert ledger.snapshot()["generation_attempts"] == 0
        with pytest.raises(LedgerBlocked, match="unresolved_attempts"):
            ledger.begin_attempt(case[3][1]["slot_key"], "next")


def test_initialization_failure_leaves_registry_tombstone(tmp_path, monkeypatch):
    original = module._write_new
    def fail_plan(path, value):
        if Path(path).name == "plan.json":
            raise OSError("injected write failure")
        return original(path, value)
    from pathlib import Path
    monkeypatch.setattr(module, "_write_new", fail_plan)
    with pytest.raises(OSError, match="injected"):
        setup_job(tmp_path)
    entry = active_collection("a" * 64, registry_path=tmp_path / "registry.json")
    assert len(entry) == 1 and entry[0]["state"] == "INITIALIZING"


def test_exclusive_locks_cover_legacy_gate_and_different_job_roots(tmp_path):
    case = setup_job(tmp_path)
    with opened(case):
        with pytest.raises(LedgerBlocked, match="locked"):
            with opened(case):
                pass
        with pytest.raises(LedgerBlocked, match="locked"):
            with registry_gate(case[1]):
                pass
    with registry_gate(case[1]):
        with pytest.raises(LedgerBlocked, match="locked"):
            with opened(case):
                pass


@pytest.mark.parametrize("target", ["file", "memory"])
def test_changed_plan_cannot_raise_caps(tmp_path, target):
    case = setup_job(tmp_path)
    if target == "file":
        plan = dict(case[2], policy=dict(case[2]["policy"], max_http=999))
        (case[0] / "plan.json").write_text(json.dumps(plan))
        with pytest.raises(LedgerBlocked, match="registry_identity_drift"):
            with opened(case):
                pass
    else:
        with opened(case) as ledger:
            ledger.plan["policy"]["max_http"] = 999
            with pytest.raises(LedgerBlocked, match="immutable_plan_drift"):
                ledger.reserve_http(None, "local_tags")


def test_slots_file_mutation_and_database_payload_drift_rejected(tmp_path):
    case = setup_job(tmp_path)
    data = json.loads((case[0] / "slots.json").read_text())
    data[0]["id"] = "substituted"
    (case[0] / "slots.json").write_text(json.dumps(data))
    with pytest.raises(LedgerBlocked, match="immutable_job_drift"):
        with opened(case):
            pass


def test_response_identity_http_and_state_must_match(tmp_path):
    case = setup_job(tmp_path)
    with opened(case) as ledger:
        attempt = ledger.begin_attempt(case[3][0]["slot_key"], "one")
        with pytest.raises(LedgerBlocked, match="response_identity_or_http"):
            ledger.finish_attempt(attempt, "complete", response(case[3][0]))
        http = ledger.reserve_http(attempt, "generation", output_tokens=100)
        ledger.http_result(http, 200)
        wrong = dict(response(case[3][0]), id="another")
        with pytest.raises(LedgerBlocked, match="response_identity_or_http"):
            ledger.finish_attempt(attempt, "complete", wrong)
        with pytest.raises(LedgerBlocked, match="cannot_be_not_sent"):
            ledger.finish_attempt(attempt, "not_sent")
        with pytest.raises(ValueError, match="Only complete"):
            ledger.finish_attempt(attempt, "uncertain", response(case[3][0]))
        ledger.finish_attempt(attempt, "blocked", reason="http_status_401")
        with pytest.raises(LedgerBlocked, match="unresolved_attempts"):
            ledger.begin_attempt(case[3][1]["slot_key"], "two")


def test_header_allowlist_never_keeps_credentials_or_error_text(tmp_path):
    case = setup_job(tmp_path)
    with opened(case) as ledger:
        http = ledger.reserve_http(None, "local_tags")
        ledger.http_result(http, 200, {"Authorization": "Bearer fake-only",
            "Set-Cookie": "fake-only", "X-RateLimit-Remaining-Tokens": "123",
            "X-RateLimit-Remaining-Requests": "credential-like-invalid",
            "X-RateLimit-Reset-Tokens": "1m2.5s", "retry-after": "120"})
        headers = json.loads(ledger.db.execute("SELECT headers FROM http").fetchone()[0])
        assert headers == {"x-ratelimit-remaining-tokens": "123",
                           "x-ratelimit-reset-tokens": "1m2.5s", "retry-after": "120"}


def test_duplicate_generation_and_invalid_reservations_never_send(tmp_path):
    case = setup_job(tmp_path)
    with opened(case) as ledger:
        attempt = ledger.begin_attempt(case[3][0]["slot_key"], "one")
        for value in [-1, True, 1.5]:
            with pytest.raises(ValueError):
                ledger.reserve_http(attempt, "generation", output_tokens=value)
        with pytest.raises(ValueError):
            ledger.reserve_http(attempt, "metadata", output_tokens=1)
        with pytest.raises(ValueError):
            ledger.reserve_http(attempt, "generation", output_tokens=100, cost_usd=float("nan"))
        ledger.reserve_http(attempt, "generation", output_tokens=100)
        with pytest.raises(LedgerBlocked, match="duplicate_http"):
            ledger.reserve_http(attempt, "generation", output_tokens=100)
        assert ledger.snapshot()["http"] == 1


def test_decimal_cost_accounting_keeps_exact_sum(tmp_path):
    case = setup_job(tmp_path, max_modeled_cost_usd=.3)
    with opened(case) as ledger:
        first = post(ledger, case[3][0], output=1, cost=.1)
        ledger.finish_attempt(first, "complete", response(case[3][0]))
        second = post(ledger, case[3][1], output=1, cost=.2)
        ledger.finish_attempt(second, "complete", response(case[3][1]))
        assert ledger.snapshot()["modeled_cost_reserved_decimal"] == "0.3"


@pytest.mark.parametrize("caps", [{"max_http": True}, {"max_aux_http": -1},
    {"max_generation_attempts": 0}, {"max_output_tokens": 0}, {"max_modeled_cost_usd": float("inf")}])
def test_invalid_plan_never_registers(tmp_path, caps):
    with pytest.raises(ValueError):
        setup_job(tmp_path, **caps)
    assert not (tmp_path / "registry.json").exists()


@pytest.mark.parametrize("reason,expected_reason", [
    ("proof_expired", "proof_expired"),
    ("cascade_low_ram", "cascade_low_ram"),
    ("cascade_local_digest_drift", "cascade_local_digest_drift"),
    (None, "not_sent"),
])
@pytest.mark.parametrize("with_metadata", [False, True])
def test_pre_dispatch_uncertain_records_not_sent_without_manual_block(tmp_path, reason, expected_reason, with_metadata):
    case = setup_job(tmp_path)
    slot = case[3][0]
    with opened(case) as ledger:
        attempt = ledger.begin_attempt(slot["slot_key"], "chunk-1")
        if with_metadata:
            meta = ledger.reserve_http(attempt, "metadata")
            ledger.http_result(meta, 200)
        ledger.finish_attempt(attempt, "uncertain", reason=reason)
        snap = ledger.snapshot()
        assert not snap["manual_blocked"]
        assert snap["slot_counts"] == {"pending": 3}
        assert snap["generation_attempts"] == 0
        assert ledger.attempt_records()[0]["state"] == "not_sent"
        assert ledger.attempt_records()[0]["reason"] == expected_reason
        with pytest.raises(LedgerBlocked, match="chunk_already_stopped"):
            ledger.begin_attempt(slot["slot_key"], "chunk-1")
    with opened(case) as ledger:
        assert not ledger.snapshot()["manual_blocked"]
        assert len(ledger.pending()) == 3
        resumed = post(ledger, slot, chunk="chunk-2")
        ledger.finish_attempt(resumed, "complete", response(slot))
        assert len(ledger.responses()) == 1


def test_pre_dispatch_uncertain_after_rejected_metadata_still_blocks(tmp_path):
    case = setup_job(tmp_path)
    with opened(case) as ledger:
        attempt = ledger.begin_attempt(case[3][0]["slot_key"], "chunk-1")
        meta = ledger.reserve_http(attempt, "metadata")
        ledger.http_result(meta, 401)
        ledger.finish_attempt(attempt, "uncertain", reason="cascade_error")
        assert ledger.snapshot()["manual_blocked"]
        assert ledger.attempt_records()[0]["state"] == "blocked"
        with pytest.raises(LedgerBlocked, match="unresolved_attempts"):
            ledger.begin_attempt(case[3][1]["slot_key"], "chunk-2")


@pytest.mark.parametrize("status_code", [None, 500, 200])
def test_post_dispatch_uncertain_remains_manual_blocked(tmp_path, status_code):
    case = setup_job(tmp_path)
    with opened(case) as ledger:
        attempt = ledger.begin_attempt(case[3][0]["slot_key"], "chunk-1")
        http = ledger.reserve_http(attempt, "generation", output_tokens=100, cost_usd=.25)
        if status_code is not None:
            ledger.http_result(http, status_code)
        ledger.finish_attempt(attempt, "uncertain", reason="client_or_transport_error")
        snap = ledger.snapshot()
        assert snap["manual_blocked"]
        assert snap["slot_counts"] == {"uncertain": 1, "pending": 2}
        assert snap["generation_attempts"] == 1
        assert ledger.attempt_records()[0]["state"] == "uncertain"
        assert ledger.attempt_records()[0]["reason"] == "client_or_transport_error"
    with opened(case) as ledger:
        assert ledger.snapshot()["manual_blocked"]
        with pytest.raises(LedgerBlocked, match="unresolved_attempts"):
            ledger.begin_attempt(case[3][1]["slot_key"], "chunk-2")
