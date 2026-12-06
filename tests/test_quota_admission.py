"""Synthetic-only proofs exercise admission arithmetic; no provider access."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json

import pytest

from src.quota_admission import (AdmissionBlocked, GENERATION_MIN_INTERVAL_SECONDS,
                                 build_missing_evidence_proof, build_prompt_inventory,
                                 evaluate_admission, require_admission, validate_admission)

NOW = datetime(2026, 12, 6, 9, tzinfo=timezone.utc)
HASH = "a" * 64


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    return sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def sample(tmp_path):
    """Every provider statement here is synthetic test input, not live proof."""
    data = tmp_path / "data.jsonl"
    data.write_text(json.dumps({"id": "q1", "split": "train", "question": "2 + 2?",
                                "answer_type": "number", "gold": "4"}) + "\n", encoding="utf-8")
    dataset_sha = sha256(data.read_bytes()).hexdigest()
    packet = {"dataset_sha256": dataset_sha, "profile_sha256": HASH,
              "global_admission_seconds": 100, "input_pins": [
                  {"role": "dataset", "path": str(data), "sha256": dataset_sha}],
              "scopes": {}, "commands": [], "budgets": [{"tier": "local"}]}
    for tier, cap in (("flash", 3072), ("pro", 6144)):
        scope = {"selected_ids": ["q1"], "model": "synthetic-" + tier,
                 "generation_config_sha256": HASH}
        path = tmp_path / (tier + ".json")
        scope_sha = write_json(path, scope)
        packet["scopes"][tier] = scope
        packet["commands"].append({"tier": tier, "scope_path": str(path), "scope_sha256": scope_sha})
        packet["budgets"].append({"tier": tier, "model": scope["model"], "generation_cap": 1,
                                  "output_cap_per_call": cap, "total_output_token_cap": cap,
                                  "native_http_cap": 2, "retry_cap": 0, "workers": 1, "rpm": 1})
    packet_path = tmp_path / "packet.json"
    packet_sha = write_json(packet_path, packet)
    source = tmp_path / "synthetic-provider-evidence.json"
    evidence_sha = write_json(source, {"notice": "SYNTHETIC UNIT TEST EVIDENCE ONLY"})
    proof = build_missing_evidence_proof(packet, packet_sha)
    proof.pop("status")
    proof.pop("missing_requirements")
    proof.update(observed_at=NOW.isoformat(), valid_until=(NOW + timedelta(hours=1)).isoformat(),
                 local_model_digest=HASH, evidence=[{"id": "synthetic", "path": str(source),
                                                     "sha256": evidence_sha}],
                 account_evidence_refs=["synthetic"])
    for item in proof["token_evidence"].values():
        item.update(method="provider_full_request_count", includes_chat_template_and_framing=True,
                    evidence_refs=["synthetic"])
        item["rows"][0]["input_tokens"] = 100
    proof["quota_pools"] = [{"id": tier, "tiers": [tier], "evidence_refs": ["synthetic"],
                             "exclusivity_evidence_refs": ["synthetic"],
                             "daily_token_basis": "combined_input_output_current_window",
                             "remaining_source": "provider_current_window_snapshot",
                             "observed_at": NOW.isoformat(),
                             "daily_reset_at": (NOW + timedelta(hours=12)).isoformat(),
                             "minute_reset_at": (NOW + timedelta(seconds=45)).isoformat(),
                             "exclusive_until": (NOW + timedelta(hours=1)).isoformat(),
                             "limits": {"rpm": 30, "rpd": 1000, "tpm": 8000, "tpd": 200000},
                             "remaining": {"rpm": 30, "rpd": 1000, "tpm": 8000, "tpd": 200000},
                             "concurrent_reserved": {k: 0 for k in ("rpm", "rpd", "tpm", "tpd")}}
                            for tier in ("flash", "pro")]
    return packet, packet_sha, proof, packet_path


def result(sample):
    packet, digest, proof, _ = sample
    return evaluate_admission(packet, digest, proof, now=NOW)


def test_synthetic_valid_proof_reserves_input_plus_max_output_and_http(sample):
    report = result(sample)
    assert report["admitted"]
    assert report["reserves"]["pro"]["tokens_daily"] == 6244
    assert report["reserves"]["pro"]["requests_daily"] == 3
    assert report["reserves"]["pro"]["requests_minute"] == 4
    assert report["generation_min_interval_seconds"] == GENERATION_MIN_INTERVAL_SECONDS
    assert report["proof_sha256"] and report["latest_start_at"]
    json.dumps(report, allow_nan=False)


def test_require_callback_returns_report_or_raises(sample):
    packet, digest, proof, _ = sample
    assert require_admission(packet, digest, proof, NOW)["admitted"]
    proof["local_model_digest"] = None
    with pytest.raises(AdmissionBlocked, match="local_model_digest_missing") as failure:
        require_admission(packet, digest, proof, NOW)
    assert not failure.value.report["admitted"]


@pytest.mark.parametrize("field", ["packet_sha256", "dataset_sha256", "profile_sha256"])
def test_hash_identity_drift_blocks(sample, field):
    sample[2][field] = "b" * 64
    assert result(sample)["findings"] == [{"code": field + "_mismatch"}]


@pytest.mark.parametrize("field,value", [
    ("method", "content_utf8_bytes"), ("method", "prior_usage"),
    ("includes_chat_template_and_framing", False), ("includes_chat_template_and_framing", None),
    ("model", "different-model"), ("scope_sha256", "c" * 64),
    ("generation_config_sha256", "c" * 64), ("evidence_refs", [])])
def test_input_evidence_binding_blocks(sample, field, value):
    sample[2]["token_evidence"]["pro"][field] = value
    assert not result(sample)["admitted"]


@pytest.mark.parametrize("field,value", [("input_tokens", None), ("input_tokens", 0),
                                       ("input_tokens", True), ("input_tokens", 1.5),
                                       ("input_tokens", -1), ("input_tokens", float("inf")),
                                       ("messages_sha256", "c" * 64), ("id", "q2")])
def test_token_rows_unknown_and_drift_block(sample, field, value):
    sample[2]["token_evidence"]["pro"]["rows"][0][field] = value
    assert not result(sample)["admitted"]


def test_unknown_counts_scaffold_preserves_unknown_and_blocks(sample):
    packet, digest, _, _ = sample
    proof = build_missing_evidence_proof(packet, digest)
    assert proof["local_model_digest"] is None and proof["observed_at"] is None
    assert proof["token_evidence"]["pro"]["rows"][0]["input_tokens"] is None
    assert proof["quota_pools"][0]["concurrent_reserved"]["tpd"] is None
    report = evaluate_admission(packet, digest, proof, now=NOW)
    assert not report["admitted"] and len(report["missing_requirements"]) == 5


@pytest.mark.parametrize("section", ["limits", "remaining", "concurrent_reserved"])
@pytest.mark.parametrize("counter", ["rpm", "rpd", "tpm", "tpd"])
def test_unknown_quota_never_defaults_zero(sample, section, counter):
    sample[2]["quota_pools"][0][section][counter] = None
    assert not result(sample)["admitted"]


@pytest.mark.parametrize("counter,required", [("rpm", 4), ("rpd", 3), ("tpm", 3172), ("tpd", 3172)])
def test_insufficient_remaining_blocks_without_claiming_actual_exceedance(sample, counter, required):
    sample[2]["quota_pools"][0]["remaining"][counter] = required - 1
    assert result(sample)["findings"] == [{"code": "insufficient_" + counter + "_proof"}]


def test_concurrent_usage_reservation_is_added(sample):
    pool = sample[2]["quota_pools"][1]
    pool["concurrent_reserved"]["tpd"] = 199000
    assert result(sample)["findings"] == [{"code": "insufficient_tpd_proof"}]


def test_shared_pool_aggregates_both_models(sample):
    pools = sample[2]["quota_pools"]
    pools[0].update(id="shared", tiers=["flash", "pro"])
    sample[2]["quota_pools"] = pools[:1]
    assert result(sample)["findings"] == [{"code": "insufficient_tpm_proof"}]
    pools[0]["limits"]["tpm"] = pools[0]["remaining"]["tpm"] = 16000
    report = result(sample)
    assert report["admitted"]
    assert report["quota_pools"][0]["requirements"]["tpd"] == 9416


@pytest.mark.parametrize("replacement", ["x-ratelimit-remaining-tokens", "monthly_cost_chart", None])
def test_tpm_header_or_cost_chart_not_daily_token_remaining(sample, replacement):
    sample[2]["quota_pools"][1]["daily_token_basis"] = replacement
    assert result(sample)["findings"] == [{"code": "remaining_tpd_not_proven_by_tpm_header"}]


@pytest.mark.parametrize("offset", [-301, 1])
def test_stale_or_future_snapshot_blocks(sample, offset):
    sample[2]["observed_at"] = (NOW + timedelta(seconds=offset)).isoformat()
    assert result(sample)["findings"] == [{"code": "snapshot_stale_or_future"}]


@pytest.mark.parametrize("field", ["daily_reset_at", "exclusive_until", "minute_reset_at", "observed_at"])
def test_pool_missing_timing_blocks(sample, field):
    sample[2]["quota_pools"][1][field] = None
    assert not result(sample)["admitted"]


def test_pool_stale_even_if_top_snapshot_fresh(sample):
    sample[2]["quota_pools"][0]["observed_at"] = (NOW - timedelta(seconds=301)).isoformat()
    assert result(sample)["findings"] == [{"code": "quota_snapshot_stale_or_future"}]


@pytest.mark.parametrize("field", ["daily_reset_at", "exclusive_until"])
def test_deadline_and_exclusivity_must_cover_global_window(sample, field):
    sample[2]["quota_pools"][0][field] = (NOW + timedelta(seconds=99)).isoformat()
    assert not result(sample)["admitted"]


def test_global_window_must_fit_proof_lifetime(sample):
    sample[2]["valid_until"] = (NOW + timedelta(seconds=99)).isoformat()
    assert result(sample)["findings"] == [{"code": "proof_expires_before_global_deadline"}]


@pytest.mark.parametrize("field", ["daily_reset_at", "exclusive_until"])
def test_effective_valid_until_respects_shortest_lease_or_reset(sample, field):
    deadline = (NOW + timedelta(seconds=101)).isoformat()
    sample[2]["quota_pools"][1][field] = deadline
    assert result(sample)["valid_until"] == deadline


def test_daily_reset_cannot_be_arbitrarily_far_away(sample):
    sample[2]["quota_pools"][0]["daily_reset_at"] = (NOW + timedelta(days=2)).isoformat()
    assert result(sample)["findings"] == [{"code": "daily_reset_outside_observed_window"}]


@pytest.mark.parametrize("replacement", [None, 2, True, float("nan")])
def test_rate_unknown_or_unsupported_blocks(sample, replacement):
    sample[0]["budgets"][1]["rpm"] = replacement
    assert not result(sample)["admitted"]


def test_prompt_change_reconstructed_from_current_sent_messages(sample, monkeypatch):
    monkeypatch.setattr("src.quota_admission.SYSTEM_SOLVER", "changed system")
    assert result(sample)["findings"] == [{"code": "prompt_hash_or_order_mismatch"}]


def test_dataset_and_scope_file_drift_block(sample):
    packet = sample[0]
    scope_path = packet["commands"][0]["scope_path"]
    from pathlib import Path
    Path(scope_path).write_text("{}")
    assert result(sample)["findings"] == [{"code": "token_scope_mismatch"}]


def test_evidence_file_drift_blocks(sample):
    from pathlib import Path
    Path(sample[2]["evidence"][0]["path"]).write_text("changed")
    assert result(sample)["findings"] == [{"code": "evidence_hash_drift"}]


def test_file_api_hashes_exact_bytes_and_rejects_duplicate_keys(sample, tmp_path):
    _, _, proof, packet_path = sample
    proof_path = tmp_path / "proof.json"
    digest = write_json(proof_path, proof)
    report = validate_admission(packet_path, proof_path, now=NOW)
    assert report["admitted"] and report["proof_file_sha256"] == digest
    proof_path.write_text('{"schema_version":"x","schema_version":"quota-admission-v1"}')
    assert not validate_admission(packet_path, proof_path, now=NOW)["admitted"]


def test_file_api_missing_files_fail_closed(tmp_path):
    report = validate_admission(tmp_path / "missing", tmp_path / "absent", now=NOW)
    assert not report["admitted"] and report["proof_file_sha256"] is None


def test_naive_clock_rejected(sample):
    packet, digest, proof, _ = sample
    assert not evaluate_admission(packet, digest, proof, now=NOW.replace(tzinfo=None))["admitted"]


def test_false_clock_is_invalid_not_default_current_time(sample):
    packet, digest, proof, _ = sample
    assert evaluate_admission(packet, digest, proof, now=False)["findings"] == [{"code": "now_invalid"}]


def test_no_dataset_or_prompt_mutation_by_inventory(sample):
    packet = sample[0]
    original = deepcopy(packet)
    inventories = build_prompt_inventory(packet)
    assert packet == original
    assert inventories["flash"] == inventories["pro"]
    assert inventories["flash"][0]["content_utf8_bytes"] > 0
    assert "input_tokens" not in inventories["flash"][0]
