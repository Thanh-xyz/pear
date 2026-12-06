"""Read-only quota proof validation for a pinned, one-shot next packet.

This validates a reviewable proof, not the truth of a provider assertion. Evidence
must be obtained and reviewed separately; this module never contacts a provider,
counts native tokens, assumes zero concurrent usage, or creates runtime claims.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
import re

from src.prompts import SYSTEM_SOLVER, solver_prompt

SCHEMA = "quota-admission-v1"
MAX_SNAPSHOT_AGE_SECONDS = 300
# Actual generation POSTs must be spaced by this amount, not merely starts of
# generate() before a variable-latency metadata GET. The launcher enforces it.
GENERATION_MIN_INTERVAL_SECONDS = 60.001
_HASH = re.compile(r"[0-9a-f]{64}\Z")
_COUNTERS = ("rpm", "rpd", "tpm", "tpd")


class AdmissionBlocked(ValueError):
    """A proof failed closed. The compact report is safe to save in artifacts."""

    def __init__(self, report):
        self.report = report
        super().__init__("Quota admission blocked: " + ", ".join(
            item["code"] for item in report["findings"]))


class _Invalid(ValueError):
    def __init__(self, code):
        self.code = code


def _check(condition, code):
    if not condition:
        raise _Invalid(code)


def _integer(value, code, *, positive=False):
    _check(type(value) is int and value >= (1 if positive else 0), code)
    return value


def _number(value, code, *, positive=False):
    _check(type(value) in (int, float) and math.isfinite(value)
           and value >= 0 and (not positive or value > 0), code)
    return value


def _digest(value, code):
    _check(isinstance(value, str) and _HASH.fullmatch(value), code)
    return value


def _time(value, code):
    if isinstance(value, datetime):
        result = value
    else:
        _check(isinstance(value, str), code)
        try:
            result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            raise _Invalid(code) from None
    _check(result.tzinfo is not None and result.utcoffset() is not None, code)
    return result.astimezone(timezone.utc)


def _json_digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _read_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON key")
            result[key] = value
        return result
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Nonfinite JSON")))


def build_prompt_inventory(packet):
    """Rebuild sent message hashes; byte counts are descriptive, never tokens."""
    pins = [p for p in packet["input_pins"] if p["role"] == "dataset"]
    _check(len(pins) == 1, "dataset_pin_missing_or_ambiguous")
    path = Path(pins[0]["path"])
    raw = path.read_bytes()
    _check(sha256(raw).hexdigest() == pins[0]["sha256"] == packet["dataset_sha256"],
           "dataset_hash_drift")
    records = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    by_id = {r["id"]: r for r in records}
    _check(len(by_id) == len(records), "duplicate_dataset_ids")
    inventories = {}
    for tier in ("flash", "pro"):
        scope = packet["scopes"][tier]
        ids = scope["selected_ids"]
        _check(isinstance(ids, list) and ids and len(ids) == len(set(ids))
               and all(isinstance(i, str) for i in ids), "invalid_selected_ids")
        rows = []
        for question_id in ids:
            item = by_id[question_id]
            _check(item["split"] == "train", "heldout_scope_not_admitted")
            messages = [{"role": "system", "content": SYSTEM_SOLVER},
                        {"role": "user", "content": solver_prompt(item["question"], item["answer_type"])}]
            rows.append({"id": question_id, "messages_sha256": _json_digest(messages),
                         "content_utf8_bytes": sum(len(m["content"].encode()) for m in messages)})
        inventories[tier] = rows
    return inventories


def _evidence(proof):
    pins = proof["evidence"]
    _check(isinstance(pins, list) and pins, "evidence_missing")
    by_id = {}
    for pin in pins:
        name = pin["id"]
        _check(isinstance(name, str) and name and name not in by_id, "evidence_id_invalid")
        digest = _digest(pin["sha256"], "evidence_sha256_invalid")
        _check(sha256(Path(pin["path"]).read_bytes()).hexdigest() == digest,
               "evidence_hash_drift")
        by_id[name] = pin
    return by_id


def _refs(value, evidence, code):
    _check(isinstance(value, list) and value and len(set(value)) == len(value)
           and all(isinstance(v, str) and v in evidence for v in value), code)


def build_missing_evidence_proof(packet, packet_sha256, *, evidence=(), observed_at=None):
    """An actionable, explicitly non-admitting scaffold; unknowns stay null.

    Existing historical snapshots can be retained as evidence pins. Their
    presence does not establish a current quota snapshot, framing or exclusivity.
    """
    inventories = build_prompt_inventory(packet)
    commands = {c["tier"]: c for c in packet["commands"]}
    budgets = {b["tier"]: b for b in packet["budgets"]}
    return {"schema_version": SCHEMA, "status": "MISSING_EVIDENCE_NOT_ADMITTED",
            "packet_sha256": packet_sha256, "dataset_sha256": packet["dataset_sha256"],
            "profile_sha256": packet["profile_sha256"], "account_plan": "free",
            "quota_scope": "organization", "observed_at": observed_at,
            "valid_until": None, "local_model_digest": None,
            "evidence": list(evidence), "account_evidence_refs": [],
            "missing_requirements": ["current remaining RPM/RPD/TPM/TPD and reset",
                                     "native input count or verified bound including chat framing",
                                     "quota pool assignment and bounded concurrent organization usage",
                                     "account exclusivity evidence through global deadline",
                                     "fresh local model digest and Free plan evidence"],
            "token_evidence": {tier: {
                "model": budgets[tier]["model"],
                "generation_config_sha256": packet["scopes"][tier]["generation_config_sha256"],
                "scope_sha256": commands[tier]["scope_sha256"], "method": None,
                "includes_chat_template_and_framing": None, "evidence_refs": [],
                "rows": [{"id": r["id"], "messages_sha256": r["messages_sha256"],
                          "input_tokens": None} for r in rows]}
                for tier, rows in inventories.items()},
            "quota_pools": [{"id": "pool-assignment-unverified", "tiers": ["flash", "pro"],
                             "evidence_refs": [], "exclusivity_evidence_refs": [],
                             "daily_token_basis": None, "remaining_source": None,
                             "observed_at": None, "daily_reset_at": None,
                             "minute_reset_at": None, "exclusive_until": None,
                             "limits": {k: None for k in _COUNTERS},
                             "remaining": {k: None for k in _COUNTERS},
                             "concurrent_reserved": {k: None for k in _COUNTERS}}]}


def _validate(packet, packet_sha256, proof, now):
    _check(isinstance(packet, dict) and isinstance(proof, dict), "invalid_document_type")
    _check(proof["schema_version"] == SCHEMA, "unrecognized_proof_schema")
    _digest(packet_sha256, "packet_sha256_invalid")
    for key, expected in (("packet_sha256", packet_sha256),
                          ("dataset_sha256", packet["dataset_sha256"]),
                          ("profile_sha256", packet["profile_sha256"])):
        _check(_digest(proof[key], "proof_hash_invalid") == expected, key + "_mismatch")
    _check(proof["account_plan"] == "free" and proof["quota_scope"] == "organization",
           "account_or_quota_scope_unverified")
    _digest(proof["local_model_digest"], "local_model_digest_missing")
    observed = _time(proof["observed_at"], "observed_at_invalid")
    valid_until = _time(proof["valid_until"], "valid_until_invalid")
    _check(timedelta(0) <= now - observed <= timedelta(seconds=MAX_SNAPSHOT_AGE_SECONDS),
           "snapshot_stale_or_future")
    seconds = _number(packet["global_admission_seconds"], "global_deadline_invalid", positive=True)
    finish = now + timedelta(seconds=seconds)
    _check(finish <= valid_until, "proof_expires_before_global_deadline")
    evidence = _evidence(proof)
    _refs(proof["account_evidence_refs"], evidence, "account_evidence_missing")
    inventories = build_prompt_inventory(packet)
    budgets = {b["tier"]: b for b in packet["budgets"]}
    _check(set(budgets) == {"local", "flash", "pro"} and len(packet["budgets"]) == 3,
           "budget_tiers_invalid")
    commands = {c["tier"]: c for c in packet["commands"]}
    token_evidence = proof["token_evidence"]
    _check(isinstance(token_evidence, dict) and set(token_evidence) == {"flash", "pro"},
           "token_evidence_tiers_missing")
    reserves = {}
    for tier, expected_rows in inventories.items():
        budget, scope, item = budgets[tier], packet["scopes"][tier], token_evidence[tier]
        _check(item["model"] == budget["model"] == scope["model"], "token_model_mismatch")
        _check(item["generation_config_sha256"] == scope["generation_config_sha256"],
               "generation_config_mismatch")
        scope_path = Path(commands[tier]["scope_path"])
        _check(sha256(scope_path.read_bytes()).hexdigest() == commands[tier]["scope_sha256"]
               == item["scope_sha256"], "token_scope_mismatch")
        _check(_read_json(scope_path) == scope, "scope_contents_drift")
        # Counts must include the complete native request's chat template and
        # framing. UTF8 bytes alone, context reservation, old usage and guesses
        # do not establish this fact.
        _check(item["method"] in {"provider_full_request_count", "verified_full_request_upper_bound"},
               "input_count_method_unsupported")
        _check(item["includes_chat_template_and_framing"] is True,
               "native_framing_unverified")
        _refs(item["evidence_refs"], evidence, "token_method_evidence_missing")
        rows = item["rows"]
        _check(isinstance(rows, list) and len(rows) == len(expected_rows), "token_row_count_mismatch")
        counts = []
        for row, expected in zip(rows, expected_rows):
            _check(row["id"] == expected["id"] and row["messages_sha256"] == expected["messages_sha256"],
                   "prompt_hash_or_order_mismatch")
            counts.append(_integer(row["input_tokens"], "input_tokens_unknown_or_invalid", positive=True))
        n = _integer(budget["generation_cap"], "generation_cap_invalid", positive=True)
        cap = _integer(budget["output_cap_per_call"], "output_cap_invalid", positive=True)
        _check(n == len(rows) and budget["total_output_token_cap"] == n * cap,
               "output_reserve_mismatch")
        _check(budget["native_http_cap"] == n * 2, "cloud_native_http_reserve_mismatch")
        _check(budget["retry_cap"] == 0 and budget["workers"] == 1,
               "unsupported_retry_or_parallel_admission")
        rpm = _number(budget["rpm"], "rpm_unknown_or_invalid", positive=True)
        _check(rpm <= 1, "launcher_rate_proof_only_supports_at_most_one_rpm")
        reserves[tier] = {"model": budget["model"], "input_tokens": sum(counts),
                          "output_tokens": n * cap, "tokens_daily": sum(counts) + n * cap,
                          "tokens_minute": max(counts) + cap,
                          # Include metadata GETs and the sole Groq auxiliary GET
                          # conservatively even if provider excludes those GETs.
                          "requests_daily": _integer(budget["native_http_cap"], "native_http_invalid") + 1,
                          # Native metadata for the *next* call occurs before
                          # the runner's generation limiter. A rolling minute
                          # can contain preflight GET + GET/POST + next GET.
                          "requests_minute": 4,
                          "generation_min_interval_seconds": GENERATION_MIN_INTERVAL_SECONDS}
    pools = proof["quota_pools"]
    _check(isinstance(pools, list) and pools, "quota_pools_missing")
    covered, pool_reports, names = set(), [], set()
    effective_valid_until = valid_until
    for pool in pools:
        name = pool["id"]
        _check(isinstance(name, str) and name and name not in names, "quota_pool_id_invalid")
        names.add(name)
        tiers = pool["tiers"]
        _check(isinstance(tiers, list) and tiers and len(tiers) == len(set(tiers))
               and set(tiers) <= set(reserves) and not covered.intersection(tiers),
               "quota_pool_assignment_invalid")
        covered.update(tiers)
        _refs(pool["evidence_refs"], evidence, "quota_evidence_missing")
        _refs(pool["exclusivity_evidence_refs"], evidence, "concurrent_usage_evidence_missing")
        _check(pool["daily_token_basis"] == "combined_input_output_current_window",
               "remaining_tpd_not_proven_by_tpm_header")
        _check(pool["remaining_source"] in {"provider_current_window_snapshot", "complete_organization_ledger"},
               "remaining_quota_source_unsupported")
        pool_observed = _time(pool["observed_at"], "quota_observed_at_invalid")
        _check(timedelta(0) <= now - pool_observed <= timedelta(seconds=MAX_SNAPSHOT_AGE_SECONDS),
               "quota_snapshot_stale_or_future")
        daily_reset = _time(pool["daily_reset_at"], "daily_reset_unknown_or_invalid")
        minute_reset = _time(pool["minute_reset_at"], "minute_reset_unknown_or_invalid")
        _check(pool_observed < minute_reset <= pool_observed + timedelta(seconds=120),
               "minute_reset_outside_observed_window")
        _check(pool_observed < daily_reset <= pool_observed + timedelta(days=1),
               "daily_reset_outside_observed_window")
        _check(finish < daily_reset, "global_deadline_crosses_quota_reset")
        exclusive_until = _time(pool["exclusive_until"], "exclusive_until_unknown_or_invalid")
        _check(exclusive_until >= finish,
               "concurrent_usage_lease_too_short")
        effective_valid_until = min(effective_valid_until, daily_reset, exclusive_until)
        requirements = {"rpd": sum(reserves[t]["requests_daily"] for t in tiers),
                        "tpd": sum(reserves[t]["tokens_daily"] for t in tiers),
                        "rpm": sum(reserves[t]["requests_minute"] for t in tiers),
                        "tpm": sum(reserves[t]["tokens_minute"] for t in tiers)}
        limits, remaining, concurrent = pool["limits"], pool["remaining"], pool["concurrent_reserved"]
        for key in _COUNTERS:
            limit = _integer(limits[key], "quota_limit_unknown_or_invalid", positive=True)
            available = _integer(remaining[key], "remaining_quota_unknown_or_invalid")
            reserved = _integer(concurrent[key], "concurrent_reservation_unknown_or_invalid")
            _check(available <= limit, "remaining_exceeds_quota_limit")
            _check(requirements[key] + reserved <= available, "insufficient_" + key + "_proof")
        pool_reports.append({"id": name, "tiers": tiers, "requirements": requirements,
                             "remaining": remaining, "concurrent_reserved": concurrent,
                             "daily_reset_at": daily_reset.isoformat()})
    _check(covered == {"flash", "pro"}, "cloud_quota_pool_coverage_incomplete")
    return {"reserves": reserves, "quota_pools": pool_reports,
            "valid_until": effective_valid_until.isoformat(), "checked_at": now.isoformat(),
            "latest_start_at": (observed + timedelta(seconds=MAX_SNAPSHOT_AGE_SECONDS)).isoformat(),
            "global_admission_seconds": seconds,
            "generation_min_interval_seconds": GENERATION_MIN_INTERVAL_SECONDS,
            "local_model_digest": proof["local_model_digest"]}


def evaluate_admission(packet, packet_sha256, proof, *, now=None):
    """Return a JSON-serializable result; malformed or incomplete proof blocks."""
    report = {"schema_version": SCHEMA, "admitted": False, "status": "BLOCKED_BEFORE_DISPATCH",
              "packet_sha256": packet_sha256, "proof_sha256": None,
              "findings": [], "reserves": {},
              "scope": "offline evidence validation; no provider request or runtime claim"}
    if isinstance(proof, dict) and proof.get("status") == "MISSING_EVIDENCE_NOT_ADMITTED":
        report["missing_requirements"] = proof.get("missing_requirements", [])
    try:
        timestamp = _time(datetime.now(timezone.utc) if now is None else now, "now_invalid")
        report["proof_sha256"] = _json_digest(proof)
        report.update(_validate(packet, packet_sha256, proof, timestamp))
    except _Invalid as error:
        report["findings"].append({"code": error.code})
    except (KeyError, TypeError, ValueError, OSError, OverflowError, AttributeError):
        # Do not echo arbitrary evidence content, file paths, or exception text.
        report["findings"].append({"code": "proof_or_packet_missing_malformed_or_unreadable"})
    if not report["findings"]:
        report.update(admitted=True, status="ADMITTED_BY_REVIEWED_EVIDENCE")
    return report


def require_admission(packet, packet_sha256, proof, now=None):
    """Launcher callback. Validate once at launch; retain the original deadline."""
    report = evaluate_admission(packet, packet_sha256, proof, now=now)
    if not report["admitted"]:
        raise AdmissionBlocked(report)
    return report


def validate_admission(packet_path, proof_path, *, now=None):
    """Read files without mutation, hash exact bytes, and evaluate proof offline."""
    packet_sha = None
    proof_sha = None
    try:
        packet_sha = sha256(Path(packet_path).read_bytes()).hexdigest()
        proof_sha = sha256(Path(proof_path).read_bytes()).hexdigest()
        report = evaluate_admission(_read_json(packet_path), packet_sha, _read_json(proof_path), now=now)
    except (KeyError, TypeError, ValueError, OSError, OverflowError):
        report = {"schema_version": SCHEMA, "admitted": False,
                  "status": "BLOCKED_BEFORE_DISPATCH", "packet_sha256": packet_sha,
                  "findings": [{"code": "proof_or_packet_missing_malformed_or_unreadable"}],
                  "reserves": {}}
    report["proof_file_sha256"] = proof_sha
    return report
