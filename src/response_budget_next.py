"""Offline next-packet preparation; prior spend is retained, never refunded.

Native and auxiliary allocations are disjoint, bounded partitions. Their sum
fits the packet cap; this is not an account-wide quota or resume service.
"""
from __future__ import annotations

from decimal import Decimal
from hashlib import sha256
import json
import math
from pathlib import Path
import tempfile
from unittest.mock import patch

import pandas as pd
import requests
import yaml

from src.auxiliary_http import AuxiliaryHttpClient
from src.labeling import load_dataset, read_jsonl_strict
from src.response_budget import TIERS, prepare_packet
from src.run_limits import RunLimitExceeded, RunLimits

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "bounded-next-packet-v1"
AUX_ROUTES = ["groq_models", "ollama_tags", "ollama_heartbeat", "ollama_ps"]


def _json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def _pin(path, role):
    path = Path(path).resolve()
    return dict(role=role, path=str(path), sha256=sha256(path.read_bytes()).hexdigest())


def _integer(value, name):
    if type(value) is not int or value < 0:
        raise ValueError(f"Invalid nonnegative integer: {name}")
    return value


def reconcile_receipts(responses_dir, identity, effective_manifest, previous_run):
    """Count all physical receipts, separately from current reviewed coverage."""
    effective = json.loads(Path(effective_manifest).read_text())
    effective_paths = {(Path(effective_manifest).parent / s["path"]).resolve()
                       for s in effective["sources"]}
    effective_ids = {question_id for s in effective["sources"] for question_id in s["ids"]}
    rows, pins, caveats, seen = [], [], [], set()
    for path in sorted(Path(responses_dir).rglob("*.run.json")):
        receipt = json.loads(path.read_text())
        if receipt.get("dataset_sha256") != identity["dataset_sha256"]:
            raise ValueError("Unaccounted receipt identity; reconcile other datasets explicitly")
        for key, value in identity.items():
            if receipt.get(key) != value:
                raise ValueError("Receipt dataset/manifest identity drift")
        run_id, tier = receipt["run_id"], receipt["tier"]
        if run_id in seen or tier not in TIERS:
            raise ValueError("Duplicate run ID or unknown tier")
        seen.add(run_id)
        if receipt.get("status") != "COMPLETED":
            raise ValueError("Unclosed/unknown receipt requires reconciliation before another packet")
        raw = path.with_name(tier + ".jsonl").resolve()
        records = list(read_jsonl_strict(raw))
        # A known filename is not proof that every record is accounted for.
        # This offline workflow does not resume into a shared multi-run raw.
        if any(r.get("run_id") != run_id for r in records):
            raise ValueError("Unaccounted raw record run_id; reconcile orphan/shared rows first")
        written = _integer(receipt["responses_written"], "responses_written")
        if (len(records) != written or len({r["id"] for r in records}) != written
                or {r["id"] for r in records} != set(receipt["selected_ids"])):
            raise ValueError("Receipt/raw ID or record count mismatch")
        if {r["id"] for r in records} - effective_ids:
            raise ValueError("Retained response IDs outside reviewed coverage; reconcile before reselecting")
        limits = receipt["limits"]
        requests_spent = _integer(limits["requests"], "HTTP spent")
        requests_cap = _integer(limits["max_requests"], "HTTP allocation")
        output = _integer(limits["output_tokens_reserved"], "output reservation")
        if (requests_spent > requests_cap or output > limits["max_output_tokens"]
                or limits.get("unknown_usage_attempts") != 0 or limits.get("stop_reason")):
            raise ValueError("Unresolved receipt limits/unknown usage")
        generations = sum(_integer(r.get("extra", {}).get("attempts"), "generation attempts")
                          for r in records)
        if generations != written or any(r.get("error") for r in records):
            raise ValueError("Retry/error attempts require explicit reconciliation")
        if requests_spent != generations * (1 if tier == "local" else 2):
            raise ValueError("Native HTTP does not match generation/metadata attempts")
        for key in ("cost_reserved_usd", "known_cost_usd", "elapsed_s"):
            if (type(limits[key]) not in (int, float) or not math.isfinite(limits[key])
                    or limits[key] < 0):
                raise ValueError("Unknown/invalid receipt reservation or elapsed time")
        if limits["cost_reserved_usd"] > limits["max_cost_usd"] + 1e-10:
            raise ValueError("Receipt exceeds modeled dollar allocation")
        pending = receipt.get("pending_ids", [])
        if pending:
            # Old local6 receipt predates the pending-list fix. Keep its warning;
            # corroborated records are not missing and must not be regenerated.
            if tier != "local" or set(pending) - {r["id"] for r in records}:
                raise ValueError("Unresolved pending receipt IDs")
            caveats.append(dict(code="legacy_pending_already_in_raw", receipt=str(path.resolve()),
                                ids=pending, disposition="retain receipt; no rerun"))
        pins.extend((_pin(path, "retained_receipt"), _pin(raw, "retained_raw")))
        rows.append(dict(path=str(path.resolve()), run_id=run_id, tier=tier,
                         generations=generations, native_http=requests_spent,
                         output_reserved=output, modeled_reserved_usd=limits["cost_reserved_usd"],
                         modeled_usage_usd=limits["known_cost_usd"], elapsed_s=limits["elapsed_s"],
                         remaining_original_http=requests_cap - requests_spent,
                         effective_source=raw in effective_paths))
    if not rows or not effective_paths.issubset({Path(p["path"]) for p in pins}):
        raise ValueError("Missing retained receipt/raw source coverage")
    previous = json.loads(Path(previous_run).read_text())
    receipt_hashes = {p["path"]: p["sha256"] for p in pins if p["role"] == "retained_receipt"}
    for prior in previous["receipts"]:
        path = Path(prior["path"])
        if not path.is_absolute():
            path = ROOT / path
        if receipt_hashes.get(str(path.resolve())) != prior["sha256"]:
            raise ValueError("Previous run receipt hash mismatch")
    frame = pd.DataFrame(rows)
    raw_inventory = sorted(str(p.resolve()) for p in Path(responses_dir).rglob("*.jsonl"))
    if set(raw_inventory) != {p["path"] for p in pins if p["role"] == "retained_raw"}:
        raise ValueError("Unaccounted raw files without receipts; reconcile before another packet")
    return dict(receipts=rows, receipt_count=len(rows),
                generations=int(frame.generations.sum()), native_http=int(frame.native_http.sum()),
                output_reserved=int(frame.output_reserved.sum()),
                modeled_reserved_usd=float(sum(Decimal(str(x)) for x in frame.modeled_reserved_usd)),
                modeled_usage_usd=float(sum(Decimal(str(x)) for x in frame.modeled_usage_usd)),
                remaining_original_http=int(frame.remaining_original_http.sum()),
                effective_source_generations=int(frame[frame.effective_source].generations.sum()),
                prior_auxiliary_http=previous["auxiliary_http_spent"],
                prior_run_total_http=previous["total_http_accounting"],
                prior_run_total_cap=previous["total_http_cap"],
                prior_run_budget_status=previous["budget_status"], caveats=caveats,
                raw_inventory=raw_inventory,
                input_pins=pins + [_pin(previous_run, "previous_reconciliation")],
                account_day_usage=None, remaining_account_quota=None, billed_usd=None,
                scope="retained dataset receipts; excludes setup, preflight and other account usage")


def validate_allocations(packet):
    if packet.get("schema_version") != SCHEMA or packet.get("status") != "PREPARED_NEXT_NOT_LIVE_ADMITTED":
        raise ValueError("Unreviewed packet schema/status")
    budgets = packet["budgets"]
    if len(budgets) != 3 or {b["tier"] for b in budgets} != set(TIERS):
        raise ValueError("Exactly three disjoint native partitions required")
    for b in budgets:
        n = _integer(b["generation_cap"], "generation cap")
        if (not n or b["native_http_cap"] != n * (1 if b["tier"] == "local" else 2)
                or b["total_output_token_cap"] != n * b["output_cap_per_call"]
                or b["retry_cap"] != 0 or b["workers"] != 1):
            raise ValueError("Invalid native partition allocation")
        for key in ("deadline_seconds", "request_timeout_seconds", "modeled_reserve_ceiling_usd"):
            if (type(b[key]) not in (int, float) or not math.isfinite(b[key])
                    or b[key] < 0 or (key != "modeled_reserve_ceiling_usd" and b[key] == 0)):
                raise ValueError("Invalid native deadline/timeout/USD allocation")
    aux = packet["auxiliary_allocation"]
    if aux["routes"] != AUX_ROUTES or aux["max_requests"] != len(AUX_ROUTES):
        raise ValueError("Auxiliary allocation must include preflight and HEAD+GET")
    native = sum(b["native_http_cap"] for b in budgets)
    if (native != packet["total_native_http_cap"]
            or native + aux["max_requests"] != packet["total_http_cap"]
            or sum(b["generation_cap"] for b in budgets) != packet["total_generation_cap"]
            or sum(b["total_output_token_cap"] for b in budgets) != packet["total_output_token_cap"]):
        raise ValueError("Partition sum differs from packet allocation")
    if packet.get("automatic_resume") is not False or packet.get("live_admitted") is not False:
        raise ValueError("Offline packet must not grant live/resume admission")
    if aux["deadline_seconds"] != packet["global_admission_seconds"]:
        raise ValueError("Auxiliary deadline must use the original packet window")
    if packet.get("commands"):
        if {c["tier"] for c in packet["commands"]} != set(TIERS) or len(packet["commands"]) != 3:
            raise ValueError("Exactly three pinned native commands required")
        for command in packet["commands"]:
            b = next(b for b in budgets if b["tier"] == command["tier"])
            argv = command["native_argv"]
            if (not isinstance(argv, list) or not all(isinstance(x, str) for x in argv)
                    or argv[:3] != [str(ROOT / ".venv/bin/python"), "-m", "scripts.run_models"]
                    or (len(argv) - 3) % 2):
                raise ValueError("Unexpected native command entrypoint/argument shape")
            dataset = next(p["path"] for p in packet["input_pins"] if p["role"] == "dataset")
            profile = next(p["path"] for p in packet["input_pins"] if p["role"] == "model_profile")
            expected = {"--max-requests": b["native_http_cap"],
                        "--max-total-output-tokens": b["total_output_token_cap"],
                        "--max-output-tokens": b["output_cap_per_call"],
                        "--max-cost-usd": b["modeled_reserve_ceiling_usd"],
                        "--deadline-seconds": b["deadline_seconds"],
                        "--request-timeout-seconds": b["request_timeout_seconds"],
                        "--workers": 1, "--max-retries": 0,
                        "--tier": b["tier"], "--data": dataset, "--split": "train",
                        "--scope-selection": command["scope_path"],
                        "--responses-dir": packet["responses_root"]}
            option_names = argv[3::2]
            allowed = set(expected) | ({"--price-in", "--price-out", "--price-source"}
                                       if b["tier"] != "local" else set())
            if (len(option_names) != len(set(option_names)) or set(option_names) != allowed
                    or any(argv.count(flag) != 1 or argv[argv.index(flag) + 1] != str(value)
                    for flag, value in expected.items())
                    or command["dry_run_argv"] != argv + ["--dry-run"]
                    or command["environment"] != {"NLP_MODELS_CONFIG": profile}):
                raise ValueError("Native command differs from its pinned allocation")


EVALUATION_CODE = ("src/answer_extract.py", "src/labeling.py",
                   "src/manual_adjudication.py", "src/multisource_labels.py")


def _review_dependency_pins(manifest_path):
    """Bind direct sources and every original decision used by reviewed coverage."""
    manifest_path = Path(manifest_path).resolve()
    dependencies = {}
    for source in json.loads(manifest_path.read_text())["sources"]:
        for key, hash_key, role in (("path", "sha256", "effective_raw"),
                ("manual_review_ledger", "manual_review_sha256", "review_ledger")):
            pin = _pin(manifest_path.parent / source[key], role)
            if pin["sha256"] != source[hash_key]:
                raise ValueError("Review dependency hash drift: " + role)
            dependencies[(role, pin["path"])] = pin
        ledger = manifest_path.parent / source["manual_review_ledger"]
        for review in read_jsonl_strict(ledger):
            pin = _pin(ledger.parent / review["source_review_ledger_path"], "original_review_decision")
            if pin["sha256"] != review["source_review_ledger_sha256"]:
                raise ValueError("Original review decision hash drift")
            dependencies[(pin["role"], pin["path"])] = pin
    return list(dependencies.values())


def validate_pins(packet):
    validate_allocations(packet)
    from src.answer_extract import GRADER_VERSION
    pinned_code = {Path(p["path"]).resolve() for p in packet["input_pins"]
                   if p["role"] == "runtime_code"}
    if (packet.get("grader_version") != GRADER_VERSION
            or not {ROOT / name for name in EVALUATION_CODE}.issubset(pinned_code)):
        raise ValueError("Packet evaluation protocol is stale or missing grader pins; prepare a new packet")
    manifest = next(p["path"] for p in packet["input_pins"] if p["role"] == "prior_manifest")
    declared = {(p["role"], str(Path(p["path"]).resolve()), p["sha256"]) for p in packet["input_pins"]}
    required = {(p["role"], p["path"], p["sha256"]) for p in _review_dependency_pins(manifest)}
    if not required.issubset(declared):
        raise ValueError("Packet review dependency pins are incomplete; prepare a new packet")
    for pin in packet["input_pins"]:
        path = Path(pin["path"])
        if not path.is_file() or sha256(path.read_bytes()).hexdigest() != pin["sha256"]:
            raise ValueError("Packet input hash drift: " + pin["role"])
    for command in packet["commands"]:
        path = Path(command["scope_path"])
        if sha256(path.read_bytes()).hexdigest() != command["scope_sha256"]:
            raise ValueError("Pinned scope hash drift")
        if command["tier"] != "local":
            profile = next(p["path"] for p in packet["input_pins"] if p["role"] == "model_profile")
            cfg = yaml.safe_load(Path(profile).read_text())["tiers"][command["tier"]]
            argv = command["native_argv"]
            if any(Decimal(argv[argv.index("--price-" + name) + 1]) != Decimal(str(cfg["price_" + name]))
                   for name in ("in", "out")):
                raise ValueError("Native price differs from pinned profile")
    receipts = sorted(str(p.resolve()) for p in Path(packet["receipt_root"]).rglob("*.run.json"))
    raws = sorted(str(p.resolve()) for p in Path(packet["receipt_root"]).rglob("*.jsonl"))
    if (receipts != sorted(r["path"] for r in packet["receipt_audit"]["receipts"])
            or raws != packet["receipt_audit"]["raw_inventory"]):
        raise ValueError("Receipt/raw inventory changed; reconcile instead of resetting namespace")


def prepare_next_packet(data, manifest, contract, profile, responses_dir, previous_run,
                        output_dir, *, per_source=8, seed=42):
    if type(per_source) is not int or not 1 <= per_source <= 8:
        raise ValueError("Next development proposal allows 1..8 IDs per source")
    output_dir = Path(output_dir).resolve()
    if output_dir.exists():
        raise ValueError("Packet directory exists; do not overwrite or reset it")
    packet = prepare_packet(data, manifest, contract, profile, per_source=per_source, seed=seed)
    frame, identity = load_dataset(data)
    receipt_audit = reconcile_receipts(responses_dir, identity, manifest, previous_run)
    if receipt_audit["remaining_original_http"]:
        raise ValueError("Unused prior allocation requires explicit continuation reconciliation")
    covered = packet.pop("prior_pilot_ids")
    response_root = Path(responses_dir).resolve() / ("next-" + output_dir.parent.name)
    runtime_root = output_dir / "runtime"
    if response_root.exists() or runtime_root.exists():
        raise ValueError("New packet response/runtime namespace is already claimed")
    inventory = pd.DataFrame(frame)
    remaining = inventory[~inventory.id.isin(covered)]
    packet.update(schema_version=SCHEMA, status="PREPARED_NEXT_NOT_LIVE_ADMITTED",
                  covered_train_ids=covered, receipt_audit=receipt_audit,
                  remaining_ids_by_split={split: remaining[remaining.split.eq(split)].id.tolist()
                                          for split in ("train", "val", "test")},
                  responses_root=str(response_root), runtime_root=str(runtime_root),
                  receipt_root=str(Path(responses_dir).resolve()),
                  live_admitted=False, automatic_resume=False, memory_min_available_mib=3072,
                  total_http_cap=packet["total_native_http_cap"] + 4,
                  preflight_deadline_seconds=120,
                  global_admission_seconds=sum(b["deadline_seconds"] for b in packet["budgets"]) + 185,
                  allocation_mode="disjoint native tiers plus one shared auxiliary partition",
                  auxiliary_factory="src.response_budget_next.make_packet_auxiliary",
                  auxiliary_allocation=dict(max_requests=4, routes=list(AUX_ROUTES),
                      per_request_timeout_seconds=15, deadline_seconds=9785,
                      journal=str(runtime_root / "auxiliary-http.jsonl")),
                  required_claims=[str(runtime_root / (x + ".claim.json")) for x in (*TIERS, "packet")])
    # Pin every raw/review input, including superseded physical receipts.
    pins = [_pin(p["path"], p["role"]) for p in packet["input_pins"]]
    pins.append(_pin(Path(data).with_name("manifest.json"), "dataset_manifest"))
    pins.extend(_review_dependency_pins(manifest))
    from src.answer_extract import GRADER_VERSION
    packet["grader_version"] = GRADER_VERSION
    for name in ("src/response_budget_next.py", "src/response_budget.py", "src/auxiliary_http.py",
                 "src/run_limits.py", "src/llm_client.py", "src/prompts.py", "scripts/run_models.py",
                 *EVALUATION_CODE):
        pins.append(_pin(ROOT / name, "runtime_code"))
    packet["input_pins"] = pins + receipt_audit["input_pins"]
    packet["commands"] = []
    for b in packet["budgets"]:
        tier = b["tier"]
        scope_path = output_dir / ("scope-" + tier + ".json")
        argv = [str(ROOT / ".venv/bin/python"), "-m", "scripts.run_models", "--tier", tier,
                "--data", str(Path(data).resolve()), "--split", "train",
                "--scope-selection", str(scope_path), "--responses-dir", str(response_root),
                "--workers", "1", "--max-requests", str(b["native_http_cap"]),
                "--deadline-seconds", str(b["deadline_seconds"]),
                "--max-total-output-tokens", str(b["total_output_token_cap"]),
                "--max-output-tokens", str(b["output_cap_per_call"]),
                "--max-cost-usd", str(b["modeled_reserve_ceiling_usd"]), "--max-retries", "0",
                "--request-timeout-seconds", str(b["request_timeout_seconds"])]
        if tier != "local":
            cfg = yaml.safe_load(Path(profile).read_text())["tiers"][tier]
            argv += ["--price-in", str(cfg["price_in"]), "--price-out", str(cfg["price_out"]),
                     "--price-source", "Pinned profile snapshot; modeled only; billed unknown"]
        packet["commands"].append(dict(tier=tier, native_argv=argv,
            dry_run_argv=argv + ["--dry-run"], scope_path=str(scope_path),
            scope_sha256=sha256(_json_bytes(packet["scopes"][tier])).hexdigest(),
            required_claim=str(runtime_root / (tier + ".claim.json")),
            environment={"NLP_MODELS_CONFIG": str(Path(profile).resolve())}))
    packet["live_gates"] += [
        "Prior train40 allocation exhausted; this is a new proposal, not a namespace reset",
        "Acquire packet/tier exclusive claims before any live command; no automatic restart",
        "Use make_packet_auxiliary for ALL preflight/diagnostics, retain one instance/journal",
        "Check current quota incl input+output; old 200000 TPD is not remaining quota",
        "Enforce global/per-tier original deadlines and RAM gate 3072 MiB before dispatch"]
    validate_allocations(packet)
    return packet


def write_next_packet(packet, output_dir):
    """Materialize only preparation files, never response roots/runtime claims."""
    validate_allocations(packet)
    target = Path(output_dir).resolve()
    if any(Path(c["scope_path"]).parent != target for c in packet["commands"]):
        raise ValueError("Output directory differs from pinned scope paths")
    target.mkdir(parents=True, exist_ok=False)
    for tier, scope in packet["scopes"].items():
        with (target / ("scope-" + tier + ".json")).open("xb") as stream:
            stream.write(_json_bytes(scope))
    with (target / "packet.json").open("xb") as stream:
        stream.write(_json_bytes(packet))
    validate_pins(packet)


def make_packet_auxiliary(packet, *, journal):
    """Wire the actual guarded transport to this packet's disjoint allocation.

    Future live orchestration must first validate fresh quota/admission/claims;
    creating this client alone does not supply those approvals or quota proofs.
    """
    validate_pins(packet)
    aux = packet["auxiliary_allocation"]
    limits = RunLimits(max_requests=aux["max_requests"], max_seconds=aux["deadline_seconds"],
                       max_output_tokens=1, max_cost_usd=0)
    return AuxiliaryHttpClient(limits, max_requests=aux["max_requests"], journal=journal,
                               timeout=aux["per_request_timeout_seconds"])


def probe_packet_auxiliary(packet):
    """Offline integration proof: real factory/guard, synthetic transport only."""
    with tempfile.TemporaryDirectory(prefix="packet-aux-probe-") as tmp:
        journal = Path(tmp) / "journal.jsonl"
        sent = []
        def send(session, method, url, **kwargs):
            assert json.loads(journal.read_text().splitlines()[-1])["event"] == "DISPATCH"
            sent.append(method)
            response = requests.Response()
            response.status_code, response._content, response._content_consumed = 200, b"{}", True
            return response
        with patch.object(requests.Session, "request", send):
            with make_packet_auxiliary(packet, journal=journal) as http:
                for route in packet["auxiliary_allocation"]["routes"]:
                    http.request(route).close()
                try:
                    http.request("ollama_ps")
                except RunLimitExceeded:
                    pass
                else:
                    raise AssertionError("Fifth auxiliary request escaped its allocation")
                snapshot = http.snapshot()
        assert sent == ["GET", "GET", "HEAD", "GET"]
        return dict(status="PASS_GUARDED_PACKET_PARTITION", mock_methods=sent,
                    auxiliary_spent=snapshot["auxiliary_attempts"],
                    native_allocation=packet["total_native_http_cap"],
                    packet_http_upper_bound=packet["total_http_cap"], fifth_request_blocked=True,
                    actual_network_requests=0, model_generations=0, runtime_claims_created=False)
