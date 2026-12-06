"""Next-packet reconciliation/integration; synthetic files and no network."""
from hashlib import sha256
import json
from pathlib import Path
import socket

import pandas as pd
import pytest
import yaml

import src.response_budget_next as nxt
from src.response_budget import tier_budget


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("Offline packet tests must not contact a provider")
    monkeypatch.setattr(socket.socket, "connect", denied)


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    rows = [dict(id=f"{source}-{i}", group_id=f"{source}-{i}", source=source,
                 split="train", question="1+1", gold="2", answer_type="number")
            for source in ("alpha", "beta") for i in range(6)]
    rows += [dict(id=split, group_id=split, source="alpha", split=split,
                  question="2+2", gold="4", answer_type="number") for split in ("val", "test")]
    data = tmp_path / "dataset.jsonl"
    data.write_text(pd.DataFrame(rows).to_json(orient="records", lines=True))
    dataset_manifest = tmp_path / "manifest.json"
    dataset_manifest.write_text(json.dumps(dict(version="fixture", files=[dict(
        path=data.name, sha256=sha256(data.read_bytes()).hexdigest(), size_bytes=data.stat().st_size)])))
    identity = dict(dataset_version="fixture", dataset_sha256=sha256(data.read_bytes()).hexdigest(),
                    dataset_manifest_sha256=sha256(dataset_manifest.read_bytes()).hexdigest())
    root = tmp_path / "responses"
    root.mkdir()
    covered = ["alpha-0", "beta-0"]
    sources, prior_receipts = [], []
    for tier in nxt.TIERS:
        folder = root / tier
        folder.mkdir()
        raw = folder / (tier + ".jsonl")
        run_id = "fixture-" + tier
        records = [dict(id=x, run_id=run_id, error=None, extra={"attempts": 1}) for x in covered]
        raw.write_text("".join(json.dumps(x) + "\n" for x in records))
        ledger = folder / "review.json"
        decisions = folder / "decisions.json"
        decisions.write_text("{}\n")
        ledger.write_text(json.dumps(dict(source_review_ledger_path=decisions.name,
            source_review_ledger_sha256=sha256(decisions.read_bytes()).hexdigest())) + "\n")
        receipt = folder / (tier + ".run.json")
        n = len(covered)
        value = dict(**identity, run_id=run_id, tier=tier, selected_ids=covered,
            responses_written=n, status="COMPLETED", pending_ids=covered if tier == "local" else [],
            limits=dict(requests=n * (1 if tier == "local" else 2),
                        max_requests=n * (1 if tier == "local" else 2),
                        output_tokens_reserved=20, max_output_tokens=20,
                        cost_reserved_usd=0, max_cost_usd=0, known_cost_usd=0,
                        unknown_usage_attempts=0, elapsed_s=5, stop_reason=None))
        receipt.write_text(json.dumps(value))
        sources.append(dict(tier=tier, path=str(raw), ids=covered,
                            sha256=sha256(raw.read_bytes()).hexdigest(),
                            manual_review_ledger=str(ledger),
                            manual_review_sha256=sha256(ledger.read_bytes()).hexdigest()))
        prior_receipts.append(dict(path=str(receipt), sha256=sha256(receipt.read_bytes()).hexdigest()))
    effective = tmp_path / "effective.json"
    effective.write_text(json.dumps(dict(sources=sources)))
    previous = tmp_path / "previous.json"
    previous.write_text(json.dumps(dict(receipts=prior_receipts, auxiliary_http_spent=4,
        total_http_accounting=14, total_http_cap=13, budget_status="FAIL_AUXILIARY_HTTP_CAP_BY_1")))
    contract = tmp_path / "contract.json"
    contract.write_text("{}")
    profile = tmp_path / "profile.yaml"
    profile.write_text(yaml.safe_dump(dict(tiers={t:dict(price_in=0, price_out=0) for t in nxt.TIERS})))

    def base(*args, per_source, seed):
        selected = [f"{source}-{i}" for source in ("alpha", "beta") for i in range(1, per_source + 1)]
        budgets = [tier_budget(t, dict(model=t, provider="ollama" if t == "local" else "groq",
                    max_output_tokens={"local":1024, "flash":3072, "pro":6144}[t],
                    price_in=0, price_out=0), len(selected)) for t in nxt.TIERS]
        return dict(**identity, prior_pilot_ids=covered, summary=dict(batch_rows=len(selected)),
            scopes={t:dict(**identity, tier=t, split="train", selected_ids=selected) for t in nxt.TIERS},
            budgets=budgets, input_pins=[dict(role=role, path=str(path)) for role, path in
                (("dataset",data),("model_profile",profile),("prior_manifest",effective),("contract",contract))], live_gates=[],
            total_native_http_cap=sum(b["native_http_cap"] for b in budgets),
            total_generation_cap=sum(b["generation_cap"] for b in budgets),
            total_output_token_cap=sum(b["total_output_token_cap"] for b in budgets))
    monkeypatch.setattr(nxt, "prepare_packet", base)
    return dict(data=data, manifest=effective, contract=contract, profile=profile,
                responses_dir=root, previous_run=previous, output_dir=tmp_path / "packet",
                identity=identity, per_source=2)


def prepare(workspace):
    return nxt.prepare_next_packet(**{k:v for k,v in workspace.items() if k != "identity"})


@pytest.mark.parametrize("missing", ["grader_version", *nxt.EVALUATION_CODE])
def test_packet_missing_evaluation_binding_is_stale(workspace, missing):
    packet = prepare(workspace)
    nxt.write_next_packet(packet, workspace["output_dir"])
    if missing == "grader_version":
        packet.pop("grader_version")
    else:
        packet["input_pins"] = [p for p in packet["input_pins"]
                                if Path(p["path"]) != nxt.ROOT / missing]
    with pytest.raises(ValueError, match="evaluation protocol is stale"):
        nxt.validate_pins(packet)


def test_original_decision_drift_blocks_auxiliary_before_dispatch(workspace, monkeypatch):
    packet = prepare(workspace)
    nxt.write_next_packet(packet, workspace["output_dir"])
    decision = next(p for p in packet["input_pins"] if p["role"] == "original_review_decision")
    Path(decision["path"]).write_text('{"changed": true}\n')
    monkeypatch.setattr(nxt, "AuxiliaryHttpClient", lambda *a, **k: pytest.fail("Transport must not be created"))
    journal = workspace["output_dir"] / "must-not-exist.jsonl"
    with pytest.raises(ValueError, match="Original review decision hash drift"):
        nxt.make_packet_auxiliary(packet, journal=journal)
    assert not journal.exists()


@pytest.mark.parametrize("role", ["effective_raw", "review_ledger", "original_review_decision"])
def test_review_dependency_pins_cannot_be_omitted(workspace, role):
    packet = prepare(workspace)
    nxt.write_next_packet(packet, workspace["output_dir"])
    packet["input_pins"] = [p for p in packet["input_pins"] if p["role"] != role]
    with pytest.raises(ValueError, match="review dependency pins are incomplete"):
        nxt.validate_pins(packet)


def audit(workspace):
    return nxt.reconcile_receipts(workspace["responses_dir"], workspace["identity"],
                                  workspace["manifest"], workspace["previous_run"])


def test_physical_spend_separate_from_legacy_pending_and_account_quota(workspace):
    result = audit(workspace)
    assert result["receipt_count"] == 3 and result["generations"] == 6
    assert result["native_http"] == 10 and result["remaining_original_http"] == 0
    assert result["caveats"][0]["code"] == "legacy_pending_already_in_raw"
    assert len(result["caveats"][0]["ids"]) == 2
    assert result["remaining_account_quota"] is None and result["billed_usd"] is None
    assert result["prior_run_total_http"] == 14 and result["prior_run_total_cap"] == 13


@pytest.mark.parametrize("defect", ["unclosed", "unknown_usage", "request_overrun", "extra_http",
    "unknown_cost", "missing_raw", "missing_record", "unresolved_pending", "duplicate_run"])
def test_receipt_defects_block_new_packet(workspace, defect):
    paths = sorted(workspace["responses_dir"].rglob("*.run.json"))
    path = paths[0]
    value = json.loads(path.read_text())
    raw = path.with_name(value["tier"] + ".jsonl")
    if defect == "unclosed": value["status"] = "RUNNING"
    elif defect == "unknown_usage": value["limits"]["unknown_usage_attempts"] = 1
    elif defect == "request_overrun": value["limits"]["requests"] += 1
    elif defect == "extra_http": value["limits"]["max_requests"] += 1; value["limits"]["requests"] += 1
    elif defect == "unknown_cost": value["limits"]["cost_reserved_usd"] = None
    elif defect == "missing_raw": raw.unlink()
    elif defect == "missing_record": raw.write_text(raw.read_text().splitlines()[0] + "\n")
    elif defect == "unresolved_pending": value["pending_ids"] = ["not-recorded"]
    else: value["run_id"] = json.loads(paths[-1].read_text())["run_id"]
    path.write_text(json.dumps(value))
    with pytest.raises((ValueError, FileNotFoundError)):
        prepare(workspace)
    assert not workspace["output_dir"].exists()


def test_previous_receipt_hash_mismatch_not_silently_accepted(workspace):
    path = workspace["previous_run"]
    value = json.loads(path.read_text());value["receipts"][0]["sha256"] = "0" * 64
    path.write_text(json.dumps(value))
    with pytest.raises(ValueError, match="hash mismatch"):
        prepare(workspace)


def test_orphan_raw_blocks_reselection(workspace):
    (workspace["responses_dir"] / "orphan.jsonl").write_text("{}\n")
    with pytest.raises(ValueError, match="Unaccounted raw"):
        prepare(workspace)


@pytest.mark.parametrize("run_id", ["unknown", None])
def test_orphan_row_in_known_raw_blocks_reselection(workspace, run_id):
    path = sorted(workspace["responses_dir"].rglob("*.run.json"))[0]
    receipt = json.loads(path.read_text())
    raw = path.with_name(receipt["tier"] + ".jsonl")
    with raw.open("a") as stream:
        stream.write(json.dumps(dict(id="alpha-1", run_id=run_id, error=None, extra={"attempts":1})) + "\n")
    with pytest.raises(ValueError, match="Unaccounted raw record"):
        prepare(workspace)


def test_record_outside_reviewed_coverage_cannot_be_selected_again(workspace):
    path = sorted(workspace["responses_dir"].rglob("*.run.json"))[0]
    value = json.loads(path.read_text());value["selected_ids"] = ["alpha-1", "beta-0"]
    path.write_text(json.dumps(value));raw = path.with_name(value["tier"] + ".jsonl")
    records = [json.loads(line) for line in raw.read_text().splitlines()]
    records[0]["id"] = "alpha-1"
    raw.write_text("".join(json.dumps(r) + "\n" for r in records))
    with pytest.raises(ValueError, match="outside reviewed coverage"):
        prepare(workspace)


@pytest.mark.parametrize("count", [0, -1, True, 9, 1.5])
def test_unreviewed_batch_size_rejected(workspace, count):
    workspace["per_source"] = count
    with pytest.raises(ValueError, match="1..8"):
        prepare(workspace)


def test_materialization_has_no_response_roots_or_claims_and_preserves_heldout(workspace):
    packet = prepare(workspace)
    nxt.write_next_packet(packet, workspace["output_dir"])
    nxt.validate_pins(packet)
    assert packet["total_generation_cap"] == 12
    assert packet["total_native_http_cap"] == 20 and packet["total_http_cap"] == 24
    assert packet["remaining_ids_by_split"]["val"] == ["val"]
    assert packet["remaining_ids_by_split"]["test"] == ["test"]
    assert not Path(packet["responses_root"]).exists() and not Path(packet["runtime_root"]).exists()
    assert all(not Path(p).exists() for p in packet["required_claims"])
    before = (workspace["output_dir"] / "packet.json").read_bytes()
    with pytest.raises(FileExistsError):
        nxt.write_next_packet(packet, workspace["output_dir"])
    assert (workspace["output_dir"] / "packet.json").read_bytes() == before


def test_guard_factory_integration_counts_four_dispatches_then_blocks(workspace):
    packet = prepare(workspace)
    nxt.write_next_packet(packet, workspace["output_dir"])
    proof = nxt.probe_packet_auxiliary(packet)
    assert proof["mock_methods"] == ["GET", "GET", "HEAD", "GET"]
    assert proof["auxiliary_spent"] == 4 and proof["fifth_request_blocked"]
    assert proof["actual_network_requests"] == proof["model_generations"] == 0
    assert not Path(packet["runtime_root"]).exists()


@pytest.mark.parametrize("defect", ["total_cap", "native_cap", "retry", "routes", "admitted", "resume", "command"])
def test_tampered_allocations_rejected_before_guard(workspace, tmp_path, defect):
    packet = prepare(workspace)
    nxt.write_next_packet(packet, workspace["output_dir"])
    if defect == "total_cap": packet["total_http_cap"] -= 1
    elif defect == "native_cap": packet["budgets"][0]["native_http_cap"] += 1
    elif defect == "retry": packet["budgets"][0]["retry_cap"] = 1
    elif defect == "routes": packet["auxiliary_allocation"]["routes"] = ["ollama_ps"]
    elif defect == "admitted": packet["live_admitted"] = True
    elif defect == "resume": packet["automatic_resume"] = True
    else:
        argv = packet["commands"][0]["native_argv"]
        argv[argv.index("--max-requests") + 1] = "999"
    with pytest.raises(ValueError):
        nxt.make_packet_auxiliary(packet, journal=tmp_path / "must-not-exist.jsonl")
    assert not (tmp_path / "must-not-exist.jsonl").exists()


@pytest.mark.parametrize("flag", ["--scope-selection", "--responses-dir", "--tier", "--data", "--split"])
def test_duplicate_routing_flags_rejected_before_guard(workspace, tmp_path, flag):
    packet = prepare(workspace)
    nxt.write_next_packet(packet, workspace["output_dir"])
    command = packet["commands"][0]
    command["native_argv"] += [flag, "/UNPINNED"]
    command["dry_run_argv"] = command["native_argv"] + ["--dry-run"]
    with pytest.raises(ValueError, match="differs"):
        nxt.make_packet_auxiliary(packet, journal=tmp_path / "not-created")
    assert not (tmp_path / "not-created").exists()


@pytest.mark.parametrize("flag", ["--price-in", "--price-out"])
def test_native_price_cannot_silently_override_snapshot(workspace, tmp_path, flag):
    packet = prepare(workspace)
    nxt.write_next_packet(packet, workspace["output_dir"])
    command = next(c for c in packet["commands"] if c["tier"] == "flash")
    command["native_argv"][command["native_argv"].index(flag) + 1] = "9"
    command["dry_run_argv"] = command["native_argv"] + ["--dry-run"]
    with pytest.raises(ValueError, match="price differs"):
        nxt.make_packet_auxiliary(packet, journal=tmp_path / "not-created")
    assert not (tmp_path / "not-created").exists()


@pytest.mark.parametrize("change", ["scope", "input", "new_receipt", "new_raw"])
def test_freshness_drift_blocks_even_if_namespace_changes(workspace, change):
    packet = prepare(workspace)
    nxt.write_next_packet(packet, workspace["output_dir"])
    if change == "scope": Path(packet["commands"][0]["scope_path"]).write_text("{}")
    elif change == "input": workspace["profile"].write_text("drift")
    elif change == "new_receipt": (workspace["responses_dir"] / "unknown.run.json").write_text("{}")
    else: (workspace["responses_dir"] / "unknown.jsonl").write_text("{}")
    with pytest.raises(ValueError, match="drift|inventory changed"):
        nxt.validate_pins(packet)


def test_cli_refuses_overwrite_before_reconciliation(workspace, monkeypatch):
    import scripts.prepare_next_response_packet as cli
    workspace["output_dir"].mkdir()
    args = ["--data",str(workspace["data"]),"--prior-manifest",str(workspace["manifest"]),
            "--prior-contract",str(workspace["contract"]),"--profile",str(workspace["profile"]),
            "--responses-dir",str(workspace["responses_dir"]),"--previous-run",str(workspace["previous_run"]),
            "--output-dir",str(workspace["output_dir"])]
    with pytest.raises(ValueError, match="directory exists"):
        cli.main(args)
