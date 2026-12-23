"""Offline launcher regressions: no provider connection and no shared tracking."""
from contextlib import contextmanager
from copy import deepcopy
from datetime import timedelta
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
import socket
import subprocess

import pytest
import requests
import yaml

import src.next_run_launcher as launcher
import src.response_budget as budget
import src.response_budget_next as next_budget
from scripts.run_models import generation_fingerprint
from src.run_limits import RunLimitExceeded

PACKET = launcher.ROOT / "data/processed/audits/2026-12-06/133014-213053-next32-grader-v3-refresh/packet-v4/packet.json"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def denied(*a, **kw):
        pytest.fail("Offline launcher test attempted a real connection")
    monkeypatch.setattr(socket.socket, "connect", denied)


@pytest.fixture
def prepared_packet(tmp_path, monkeypatch):
    """Build local synthetic evidence; never depend on ignored run artifacts.

    Prior semantic review is outside these launcher unit tests. Its readiness
    callback is mocked while packet selection, allocations, pins, receipts and
    materialization use the production preparation builders and validators.
    """
    rows = [dict(id=i, group_id=i, source="synthetic", split="train",
                 question=f"{n}+1", gold=str(n+1), answer_type="number")
            for n, i in enumerate(("prior", "q0", "q1"))]
    data = tmp_path / "data.jsonl"
    data.write_text("".join(json.dumps(row) + "\n" for row in rows))
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(dict(version="launcher-fixture", files=[dict(
        path=data.name, sha256=launcher.digest(data), size_bytes=data.stat().st_size)])))
    identity = dict(dataset_version="launcher-fixture", dataset_sha256=launcher.digest(data),
                    dataset_manifest_sha256=launcher.digest(manifest))
    profile = dict(generation=dict(temperature=0), tiers={})
    contract = dict(**identity, tier_order=list(launcher.TIERS), tiers={})
    for tier, model, cap, price_in, price_out in (
            ("local", "qwen2.5:3b", 1024, 0, 0),
            ("flash", "openai/gpt-oss-20b", 3072, .17, .36),
            ("pro", "openai/gpt-oss-120b", 6144, .33, .71)):
        cfg = dict(provider="ollama" if tier == "local" else "groq", model=model,
                   max_output_tokens=cap, price_in=price_in, price_out=price_out,
                   rpm=None if tier == "local" else 1, max_workers=1)
        profile["tiers"][tier] = cfg
        client = SimpleNamespace(provider=cfg["provider"], model=model, cfg=cfg,
                                 temperature=0, max_output_tokens=cap)
        contract["tiers"][tier] = dict(model=model,
            generation_config_sha256=generation_fingerprint(client, {}))
    profile_path, contract_path = tmp_path / "profile.yaml", tmp_path / "contract.json"
    profile_path.write_text(yaml.safe_dump(profile))
    contract_path.write_text(json.dumps(contract))
    receipt_root = tmp_path / "retained-responses"
    sources, receipts = [], []
    for tier in launcher.TIERS:
        folder = receipt_root / tier
        folder.mkdir(parents=True)
        raw = folder / (tier + ".jsonl")
        raw.write_text(json.dumps(dict(id="prior", run_id="fixture-"+tier,
                                       error=None, extra={"attempts": 1})) + "\n")
        decision, ledger = folder / "decisions.json", folder / "review.json"
        decision.write_text('{"notice":"synthetic prior decision only"}\n')
        ledger.write_text(json.dumps(dict(source_review_ledger_path=decision.name,
            source_review_ledger_sha256=launcher.digest(decision))) + "\n")
        receipt = folder / (tier + ".run.json")
        http = 1 if tier == "local" else 2
        receipt.write_text(json.dumps(dict(**identity, run_id="fixture-"+tier, tier=tier,
            selected_ids=["prior"], responses_written=1, status="COMPLETED", pending_ids=[],
            limits=dict(requests=http, max_requests=http, output_tokens_reserved=10,
                        max_output_tokens=10, cost_reserved_usd=0, max_cost_usd=0,
                        known_cost_usd=0, unknown_usage_attempts=0, elapsed_s=1, stop_reason=None))))
        sources.append(dict(tier=tier, path=str(raw), ids=["prior"], sha256=launcher.digest(raw),
                            manual_review_ledger=str(ledger), manual_review_sha256=launcher.digest(ledger)))
        receipts.append(dict(path=str(receipt), sha256=launcher.digest(receipt)))
    prior_manifest, previous = tmp_path / "prior-sources.json", tmp_path / "previous.json"
    prior_manifest.write_text(json.dumps(dict(sources=sources)))
    previous.write_text(json.dumps(dict(receipts=receipts, auxiliary_http_spent=4,
        total_http_accounting=9, total_http_cap=8, budget_status="FAIL_AUXILIARY_HTTP_CAP_BY_1")))
    output = tmp_path / "packet-preparation"
    with monkeypatch.context() as preparation:
        preparation.setattr(budget, "build_labels_from_manifest", lambda *a, **kw:
            (None, dict(assigned_rows=1, unknown_rows=0), None))
        packet = next_budget.prepare_next_packet(data, prior_manifest, contract_path, profile_path,
            receipt_root, previous, output, per_source=2, seed=42)
    next_budget.write_next_packet(packet, output)
    path = output / "packet.json"
    return packet, path, launcher.digest(path)


@pytest.fixture
def sample(prepared_packet, tmp_path, monkeypatch):
    p, path, digest = prepared_packet
    proof = tmp_path / "proof.json"
    proof.write_text(json.dumps({"token_evidence": {tier: {"rows": [{"id": "q0", "input_tokens": 10},
        {"id": "q1", "input_tokens": 10}]} for tier in ("flash", "pro")}}))
    monkeypatch.setattr(launcher, "_runtime_pins", lambda: [])
    return p, path, digest, proof


@pytest.fixture
def optional_real_packet():
    if not PACKET.is_file():
        pytest.skip("Optional local packet-v4 artifact is absent in a fresh checkout")
    return PACKET


def summary():
    return dict(valid_until=(launcher.utcnow() + timedelta(hours=4)).isoformat(),
                generation_min_interval_seconds=60.001)


def session_for(p, path, sha, proof):
    return dict(packet_path=str(path), packet_sha256=sha, admission_path=str(proof),
                admission_sha256=launcher.digest(proof), launcher_pins=[],
                admission_summary=summary(), started_monotonic=launcher.time.monotonic(),
                global_monotonic_deadline=launcher.time.monotonic() + 9785)


def stage(sample):
    p, path, sha, proof = sample
    runtime = Path(p["runtime_root"])
    runtime.mkdir()
    for tier in launcher.TIERS:
        launcher.write_json(runtime / (tier + "-window.json"), dict(started_monotonic=launcher.time.monotonic(),
                           deadline=launcher.time.monotonic() + 200))
    return p, session_for(p, path, sha, proof)


def test_real_packet_readonly_verifies_without_creating_namespace(optional_real_packet, monkeypatch):
    receipt_root = Path(json.loads(optional_real_packet.read_text())["receipt_root"]).resolve()
    orig_rglob = Path.rglob

    def scoped_rglob(self, pattern, *args, **kwargs):
        results = orig_rglob(self, pattern, *args, **kwargs)
        if self.resolve() != receipt_root:
            return results
        return (p for p in results if not p.relative_to(receipt_root).parts[0].startswith("resumable-labels-"))

    monkeypatch.setattr(Path, "rglob", scoped_rglob)
    p = launcher.verify_packet(optional_real_packet, launcher.digest(optional_real_packet))
    assert p["total_generation_cap"] == 96
    assert p["total_native_http_cap"] == 160 and p["total_http_cap"] == 164
    assert not Path(p["runtime_root"]).exists() and not Path(p["responses_root"]).exists()
    assert all(not Path(c).exists() for c in p["required_claims"])


def test_cli_defaults_offline(prepared_packet, capsys):
    from scripts.launch_next_response_packet import main
    packet, path, digest = prepared_packet
    assert main(["--packet", str(path), "--packet-sha256", digest]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["runtime_claims_created"] is False
    assert result["model_generations"] == result["project_http_requests"] == 0
    assert result["generation_cap"] == 6 and result["total_http_cap"] == 14


@pytest.mark.parametrize("argv", [[], ["--packet", "x"], ["--packet", "x", "--packet-sha256", "a", "--execute"],
    ["--worker", "x"], ["--worker", "x", "--tier", "local", "--execute"]])
def test_cli_invalid_or_implicit_execution_rejected(argv):
    from scripts.launch_next_response_packet import main
    with pytest.raises(SystemExit):
        main(argv)


def test_packet_sha_drift_blocks_before_claims(sample):
    p, path, sha, proof = sample
    path.write_text(path.read_text() + "\n")
    with pytest.raises(ValueError, match="SHA256 mismatch"):
        launcher.verify_packet(path, sha)
    assert not Path(p["runtime_root"]).exists()


@pytest.mark.parametrize("defect", ["claim", "order", "memory", "journal"])
def test_bad_layout_rejected(sample, defect):
    p, path, sha, proof = sample
    if defect == "claim": p["required_claims"][0] = "/tmp/not-this-packet"
    elif defect == "order": p["execution_order"].reverse()
    elif defect == "memory": p["memory_min_available_mib"] = 100
    else: p["auxiliary_allocation"]["journal"] = "/tmp/not-this-journal"
    path.write_text(json.dumps(p))
    with pytest.raises(ValueError):
        launcher.verify_packet(path, launcher.digest(path))


def test_blocked_proof_no_claim_no_client(sample, monkeypatch):
    p, path, sha, proof = sample
    def blocked(*a):
        raise ValueError("quota_unverified")
    monkeypatch.setattr(launcher, "packet_auxiliary", lambda *a: pytest.fail("Client before admission"))
    with pytest.raises(ValueError, match="quota_unverified"):
        launcher.launch_packet(path, sha, proof, admission_validator=blocked)
    assert not Path(p["runtime_root"]).exists()


def test_namespace_tombstone_forbids_replay(sample):
    p, path, sha, proof = sample
    runtime = Path(p["runtime_root"])
    runtime.mkdir()
    launcher.write_json(runtime / "local.claim.json", {"partial": True}, exclusive=True)
    with pytest.raises(ValueError, match="already claimed"):
        launcher.verify_packet(path, sha)
    assert json.loads((runtime / "local.claim.json").read_text()) == {"partial": True}


@pytest.mark.parametrize("reason", ["stop", "memory", "deadline", "proof_drift", "proof_expiry", "code_drift"])
def test_stopgate_failclosed(sample, reason):
    p, path, sha, proof = sample
    Path(p["runtime_root"]).mkdir()
    s = session_for(p, path, sha, proof)
    if reason == "stop": launcher.write_json(Path(p["runtime_root"]) / "stop-request.json", {})
    if reason == "deadline": s["global_monotonic_deadline"] = 0
    if reason == "proof_drift": proof.write_text("changed")
    if reason == "proof_expiry": s["admission_summary"]["valid_until"] = "2000-01-01T00:00:00+00:00"
    if reason == "code_drift": s["launcher_pins"] = [{"path": str(path), "sha256": "0" * 64}]
    with pytest.raises(RunLimitExceeded):
        launcher.check_stop(p, s, memory=lambda: 100 if reason == "memory" else 5000)


def test_watchdog_first_sample_precedes_transport_and_stops_low_ram(sample):
    p, path, sha, proof = sample
    runtime = Path(p["runtime_root"])
    runtime.mkdir()
    with pytest.raises(RunLimitExceeded, match="memory_headroom"):
        with launcher.MemoryWatchdog(runtime, 3072, memory=lambda: 2000):
            pytest.fail("Low first RAM sample reached dispatch")
    rows = [json.loads(x) for x in (runtime / "memory-samples.jsonl").read_text().splitlines()]
    assert rows[0]["samples"] == 1 and rows[0]["MemAvailable_MiB"] == 2000
    assert (runtime / "memory-stop-request.json").exists()


class Process:
    pid = 123
    def __init__(self, events, *, times_out=False, returncode=0):
        self.events, self.alive, self.returncode, self.times_out = events, True, returncode, times_out
    def poll(self):
        return None if self.alive else self.returncode
    def wait(self, timeout=None):
        self.events.append("wait")
        if self.times_out and self.alive:
            raise subprocess.TimeoutExpired("fixture", timeout)
        self.alive = False
        return self.returncode
    def terminate(self):
        self.events.append("terminate")
    def kill(self):
        self.events.append("kill")
        self.alive, self.returncode = False, -9


def test_timeout_terminate_kill_reap_before_watchdog_close():
    events, now = [], iter([0, 2])
    process = Process(events, times_out=True)
    with pytest.raises(RunLimitExceeded, match="worker_timeout"):
        try:
            launcher.wait_worker(process, 1, lambda: None, clock=lambda: next(now))
        finally:
            events.append("watchdog_close")
    assert events == ["terminate", "wait", "kill", "wait", "watchdog_close"]
    assert process.poll() == -9


def test_external_stop_also_reaps_worker():
    events, process = [], Process([])
    process.events = events
    def stop():
        raise RunLimitExceeded("memory")
    with pytest.raises(RunLimitExceeded):
        launcher.wait_worker(process, 5, stop)
    assert events == ["terminate", "wait"] and process.poll() == 0


def response(data=None, status=200):
    r = requests.Response()
    r.status_code = status
    r._content = json.dumps(data or {}).encode()
    r._content_consumed = True
    return r


def guard_for(sample, tier, transport, stop=lambda: None):
    p, s = stage(sample)
    return launcher.NativeTransportGuard(p, s, tier, transport, stop_check=stop)


def payload(guard):
    if guard.tier == "local":
        return dict(model=guard.budget["model"], messages=[dict(role="system", content=guard.system),
                    dict(role="user", content=guard.prompts[0])], options=dict(num_predict=guard.budget["output_cap_per_call"]))
    return dict(model=guard.budget["model"], input=guard.prompts[0], instructions=guard.system,
                max_output_tokens=guard.budget["output_cap_per_call"])


@pytest.mark.parametrize("tier", launcher.TIERS)
def test_native_dispatch_durable_before_transport_and_timeout_bounded(sample, tier):
    calls = []
    def transport(session, method, url, **kw):
        guard.journal.flush()
        row = json.loads(Path(guard.journal.name).read_text().splitlines()[-1])
        assert row["event"] == "DISPATCH"
        assert 0 < kw["timeout"] <= 200
        calls.append((method, url))
        return response()
    guard = guard_for(sample, tier, transport)
    url = "http://localhost:11434/api/chat" if tier == "local" else "https://api.groq.com/openai/v1/responses"
    try:
        guard.send(None, "POST", url, json=payload(guard), timeout=500, allow_redirects=False)
        assert guard.state["http"] == guard.state["generations"] == 1
        assert guard.state["output_reserved"] == guard.budget["output_cap_per_call"]
        assert len(calls) == 1
    finally:
        guard.close()


@pytest.mark.parametrize("defect", ["host", "redirect", "model", "cap", "prompt", "system", "timeout"])
def test_native_bad_request_blocked_without_send(sample, defect):
    guard = guard_for(sample, "pro", lambda *a, **kw: pytest.fail("Bad payload reached provider"))
    p, url, kw = payload(guard), "https://api.groq.com/openai/v1/responses", dict(timeout=60, allow_redirects=False)
    if defect == "host": url = "https://example.com/openai/v1/responses"
    elif defect == "redirect": kw["allow_redirects"] = True
    elif defect == "model": p["model"] = "other"
    elif defect == "cap": p["max_output_tokens"] += 1
    elif defect == "prompt": p["input"] = "unapproved input"
    elif defect == "system": p["instructions"] = "different instructions"
    else: kw["timeout"] = None
    try:
        with pytest.raises(RunLimitExceeded):
            guard.send(None, "POST", url, json=p, **kw)
    finally:
        guard.close()


def test_metadata_get_obeys_stopgate_and_partition(sample):
    n = []
    guard = guard_for(sample, "flash", lambda *a, **kw: n.append(1))
    guard.stop_check = lambda: (_ for _ in ()).throw(RunLimitExceeded("stop"))
    try:
        with pytest.raises(RunLimitExceeded, match="stop"):
            guard.send(None, "GET", "https://api.groq.com/openai/v1/models", timeout=60, allow_redirects=False)
        assert not n and guard.state["http"] == 0
    finally:
        guard.close()


def test_cloud_metadata_drift_stops_before_any_generation(sample):
    guard = guard_for(sample, "flash", lambda *a, **kw: response({"data": []}))
    try:
        with pytest.raises(RunLimitExceeded, match="metadata_drift"):
            guard.send(None, "GET", "https://api.groq.com/openai/v1/models", timeout=60, allow_redirects=False)
        assert guard.stopped and guard.state == dict(http=1, generations=0, metadata=1, output_reserved=0)
    finally:
        guard.close()


def test_auxiliary_factory_retains_original_clock(sample, monkeypatch):
    p, path, sha, proof = sample
    p["global_admission_seconds"] = 9000
    class Limits:
        started, max_seconds = 100, 9000
    class Aux:
        limits = Limits()
        def __enter__(self): return self
        def __exit__(self, *a): pass
    made = []
    def factory(packet, *, journal):
        made.append(journal)
        return Aux()
    monkeypatch.setattr(launcher, "make_packet_auxiliary", factory)
    s = {"started_monotonic": 10}
    with launcher.packet_auxiliary(p, s) as aux:
        assert aux.limits.started == 10 and aux.limits.max_seconds == 9000
    assert made == [p["auxiliary_allocation"]["journal"]]


def test_full_mock_execution_uses_four_claims_original_clock_one_aux_and_no_tracking(sample, monkeypatch):
    p, path, sha, proof = sample
    events, clients, admissions, processes = [], [], [], []
    class Aux:
        def request(self, route):
            events.append(route)
            return response()
        def snapshot(self): return {"auxiliary_attempts": 4}
    @contextmanager
    def auxiliary(packet, session):
        clients.append(session)
        assert session["preflight_monotonic_deadline"] - session["started_monotonic"] == 120
        assert session["global_monotonic_deadline"] - session["started_monotonic"] == 9785
        yield Aux()
    monkeypatch.setattr(launcher, "packet_auxiliary", auxiliary)
    # Skip real cooldown without changing ordering or invoking a model.
    clock = [100.0]
    monkeypatch.setattr(launcher.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(launcher.time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    def admitted(*args):
        admissions.append(args)
        return summary()
    def preflight(packet, session, aux, proof, stop):
        stop()
        assert (Path(packet["runtime_root"]) / "memory-samples.jsonl").stat().st_size > 0
        assert all(Path(c).exists() for c in packet["required_claims"])
        aux.request("groq_models")
        aux.request("ollama_tags")
        return {"status": "PASS_MOCK"}
    def popen(argv, **kw):
        events.append(argv[-1])
        _closed_artifacts(p, argv[-1])
        process = Process(events)
        processes.append(process)
        return process
    result = launcher.launch_packet(path, sha, proof, admission_validator=admitted,
        preflight=preflight, popen=popen, memory=lambda: 6000)
    assert result["status"] == "COLLECTION_COMPLETE_REVIEW_PENDING"
    assert len(clients) == len(admissions) == 1 and len(processes) == 3
    assert len(list(Path(p["runtime_root"]).glob("*.claim.json"))) == 4
    assert events.index("local") < events.index("ollama_heartbeat") < events.index("flash") < events.index("pro")
    assert all(process.poll() == 0 for process in processes)
    assert result["generation_cap"] == 6 and result["total_http_cap"] == 14
    # Reconciled new native receipts now change the retained inventory as well.
    # Real pin validation rejects replay before even reaching the claim check.
    claims_before = {claim: Path(claim).read_bytes() for claim in p["required_claims"]}
    with pytest.raises(ValueError, match="Receipt/raw inventory changed"):
        launcher.launch_packet(path, sha, proof, admission_validator=admitted)
    assert {claim: Path(claim).read_bytes() for claim in p["required_claims"]} == claims_before


def test_launch_journal_failure_still_reaps_before_watchdog_close(sample, monkeypatch):
    p, path, sha, proof = sample
    events = []
    class Watchdog:
        failed = launcher.threading.Event()
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): events.append("watchdog_close")
    class Aux:
        def snapshot(self): return {}
    @contextmanager
    def auxiliary(*a): yield Aux()
    monkeypatch.setattr(launcher, "MemoryWatchdog", Watchdog)
    monkeypatch.setattr(launcher, "packet_auxiliary", auxiliary)
    real_write = launcher.write_json
    def write(path, value, **kw):
        if Path(path).name == "local-launch.json":
            raise OSError("launch journal unavailable")
        return real_write(path, value, **kw)
    monkeypatch.setattr(launcher, "write_json", write)
    process = Process(events, times_out=True)
    result = launcher.launch_packet(path, sha, proof, admission_validator=lambda *a: summary(),
        preflight=lambda *a: {"status": "MOCK"}, popen=lambda *a, **kw: process, memory=lambda: 6000)
    assert result["status"] == "STOPPED_NO_AUTOMATIC_RESTART"
    assert events == ["terminate", "wait", "kill", "wait", "watchdog_close"]
    assert len(list(Path(p["runtime_root"]).glob("*.claim.json"))) == 4
    assert not process.alive


def test_cloud_generation_spacing_preserves_original_deadline(sample, monkeypatch):
    clock, dispatched = [100.0], []
    monkeypatch.setattr(launcher.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(launcher.time, "sleep", lambda n: clock.__setitem__(0, clock[0] + n))
    guard = guard_for(sample, "flash", lambda *a, **kw: dispatched.append(clock[0]) or response())
    url = "https://api.groq.com/openai/v1/responses"
    try:
        first = payload(guard)
        guard.send(None, "POST", url, json=first, timeout=60, allow_redirects=False)
        second = dict(first, input=guard.prompts[1])
        guard.send(None, "POST", url, json=second, timeout=60, allow_redirects=False)
        assert dispatched[1] - dispatched[0] >= 60.001
        assert guard.window["started_monotonic"] == 100
        assert guard.window["deadline"] == 300
    finally:
        guard.close()


def test_every_post_and_get_checks_stop_twice(sample):
    checks, sent = [], []
    def stop(): checks.append(1)
    guard = guard_for(sample, "pro", lambda *a, **kw: sent.append(1) or response({"data": [dict(
        id="openai/gpt-oss-120b", active=True, context_window=131072)]}), stop=stop)
    try:
        guard.send(None, "GET", "https://api.groq.com/openai/v1/models", timeout=60, allow_redirects=False)
        guard.send(None, "POST", "https://api.groq.com/openai/v1/responses", json=payload(guard), timeout=60, allow_redirects=False)
        assert len(checks) == 4 and len(sent) == 2
    finally:
        guard.close()


def _closed_artifacts(packet, tier):
    b = next(b for b in packet["budgets"] if b["tier"] == tier)
    scope = packet["scopes"][tier]
    folder = Path(packet["responses_root"]) / (packet["dataset_version"] + "-" + packet["dataset_sha256"][:12])
    folder.mkdir(parents=True, exist_ok=True)
    identity = {k: packet[k] for k in ("dataset_version", "dataset_sha256", "dataset_manifest_sha256")}
    rows = [dict(id=i, run_id=tier, model=b["model"], **identity,
                 generation_config_sha256=scope["generation_config_sha256"],
                 question_content_sha256=scope["question_content_sha256_by_id"].get(i),
                 finish_reason="stop", extra={"attempts": 1}, cost_usd=0.01,
                 input_tokens=10, output_tokens=2, thinking_tokens=1) for i in scope["selected_ids"]]
    raw = folder / (tier + ".jsonl")
    raw.write_text("".join(json.dumps(row)+"\n" for row in rows))
    receipt = dict(**identity, status="COMPLETED", pending_ids=[], selected_ids=scope["selected_ids"],
        run_id=tier, responses_written=b["generation_cap"], scope_selection_sha256=next(c["scope_sha256"] for c in packet["commands"] if c["tier"] == tier),
        limits=dict(requests=b["native_http_cap"], max_requests=b["native_http_cap"],
                    output_tokens_reserved=b["total_output_token_cap"], max_output_tokens=b["total_output_token_cap"],
                    max_cost_usd=b["modeled_reserve_ceiling_usd"], unknown_usage_attempts=0, stop_reason=None))
    launcher.write_json(folder / (tier + ".test.run.json"), receipt)
    journal = Path(packet["runtime_root"]) / (tier + "-http.jsonl")
    records = [{"event": "DISPATCH", "method": "POST"} for _ in range(b["generation_cap"])]
    records += [{"event": "DISPATCH", "method": "GET"} for _ in range(b["metadata_http_cap"])]
    journal.write_text("".join(json.dumps(row)+"\n" for row in records))
    return raw, folder / (tier + ".test.run.json"), journal


@pytest.mark.parametrize("defect", ["missing", "receipt_status", "scope", "error", "unknown", "incomplete", "limits", "journal"])
def test_zero_exit_without_reconciled_artifacts_cannot_complete(sample, defect):
    p, path, sha, proof = sample
    Path(p["runtime_root"]).mkdir()
    if defect == "missing":
        with pytest.raises(RunLimitExceeded, match="receipts"):
            launcher.verify_tier_artifacts(p, "local")
        return
    raw, receipt_path, journal = _closed_artifacts(p, "local")
    receipt = json.loads(receipt_path.read_text())
    rows = [json.loads(line) for line in raw.read_text().splitlines()]
    if defect == "receipt_status": receipt["status"] = "FAILED"
    elif defect == "scope": receipt["selected_ids"] = []
    elif defect == "error": rows[0]["error"] = "provider failed"
    elif defect == "unknown": rows[0]["cost_usd"] = None
    elif defect == "incomplete": rows[0]["finish_reason"] = "length"
    elif defect == "limits": receipt["limits"]["requests"] = 1
    else: journal.write_text("")
    launcher.write_json(receipt_path, receipt)
    raw.write_text("".join(json.dumps(row)+"\n" for row in rows))
    with pytest.raises(RunLimitExceeded):
        launcher.verify_tier_artifacts(p, "local")


def test_preflight_binds_both_models_local_digest_and_original_timeout(sample, monkeypatch):
    p, path, sha, proof = sample
    import src.llm_client as llm
    class Client:
        def _connection(self): return "https://api.groq.com/openai/v1", "fixture-key-not-a-secret"
    monkeypatch.setattr(llm, "get_client", lambda tier: Client())
    pproof = {"local_model_digest": "a" * 64}
    s = session_for(p, path, sha, proof)
    s["preflight_monotonic_deadline"] = launcher.time.monotonic() + 5
    calls = []
    class Aux:
        timeout = 15
        def request(self, route, **kw):
            assert 0 < self.timeout <= 5
            calls.append(route)
            if route == "groq_models":
                return response({"data": [dict(id=b["model"], active=True,
                    context_window=b["input_reservation_per_call"]) for b in p["budgets"] if b["tier"] != "local"]})
            return response({"models": [dict(name=p["budgets"][0]["model"], digest="a" * 64)]})
    aux = Aux()
    out = launcher._preflight(p, s, aux, pproof, lambda: None)
    assert calls == ["groq_models", "ollama_tags"]
    assert out["model_generations"] == 0 and out["local_model_digest"] == "a" * 64
    assert aux.timeout == 15


def test_expired_preflight_blocks_before_http(sample, monkeypatch):
    p, path, sha, proof = sample
    import src.llm_client as llm
    class Client:
        def _connection(self): return "https://api.groq.com/openai/v1", "fixture-key-not-a-secret"
    monkeypatch.setattr(llm, "get_client", lambda tier: Client())
    s = session_for(p, path, sha, proof)
    s["preflight_monotonic_deadline"] = 0
    class Aux:
        def request(self, *a, **kw): pytest.fail("Expired preflight reached transport")
    with pytest.raises(RunLimitExceeded, match="preflight_deadline"):
        launcher._preflight(p, s, Aux(), {}, lambda: None)


def test_watchdog_later_sampling_error_sets_in_memory_failure_flag(sample):
    p, path, sha, proof = sample
    runtime = Path(p["runtime_root"])
    runtime.mkdir()
    n = [0]
    def memory():
        n[0] += 1
        if n[0] > 1: raise OSError("meminfo unavailable")
        return 6000
    with launcher.MemoryWatchdog(runtime, 3072, memory=memory, interval=0.001) as monitor:
        assert monitor.failed.wait(timeout=1)
    assert (runtime / "memory-stop-request.json").exists()


@pytest.mark.parametrize("tier", ["flash", "pro"])
@pytest.mark.parametrize("defect", ["input_bound", "output_cap", "unknown", "negative", "missing", "finish", "cost"])
def test_response_usage_drift_stops_before_next_native_dispatch(sample, tier, defect):
    from types import SimpleNamespace
    p, path, sha, proofpath = sample
    guard = guard_for(sample, tier, lambda *a, **kw: pytest.fail("Usage drift permitted another dispatch"))
    proof = json.loads(proofpath.read_text())
    row = dict(id="q0", input_tokens=10, output_tokens=2, thinking_tokens=1, cost_usd=0.01,
               finish_reason="stop", extra={"attempts": 1})
    if defect == "input_bound": row["input_tokens"] = 11
    elif defect == "output_cap": row["thinking_tokens"] = guard.budget["output_cap_per_call"]
    elif defect == "unknown": row["extra"]["usage_missing"] = True
    elif defect == "negative": row["output_tokens"] = -1
    elif defect == "missing": row["input_tokens"] = None
    elif defect == "finish": row["finish_reason"] = "length"
    else: row["cost_usd"] = None
    limits = SimpleNamespace(stop_reason=None)
    try:
        reason = launcher.stop_after_response(p, tier, row, proof, guard, limits)
        assert guard.stopped and limits.stop_reason == reason
        if defect == "input_bound": assert reason == "actual_input_exceeded_proof_bound"
        artifact = json.loads((Path(p["runtime_root"]) / (tier + "-response-stop.json")).read_text())
        assert artifact["id"] == "q0" and artifact["reason"] == reason
        with pytest.raises(RunLimitExceeded):
            guard.send(None, "POST", "https://api.groq.com/openai/v1/responses", json=payload(guard), timeout=60, allow_redirects=False)
        assert guard.state["http"] == 0
    finally:
        guard.close()


@pytest.mark.parametrize("defect", ["pins_missing", "not_admitted", "packet_sha", "summary", "clock"])
def test_worker_cannot_bypass_admission_by_manually_writing_summary(sample, monkeypatch, defect):
    p, path, sha, proof = sample
    s = session_for(p, path, sha, proof)
    s["launcher_pins"] = [{"path": str(launcher.ROOT / name), "sha256": launcher.digest(launcher.ROOT / name)}
                          for name in ("src/next_run_launcher.py", "src/quota_admission.py", "scripts/launch_next_response_packet.py")]
    s["admission_summary"].update(admitted=True, packet_sha256=sha, checked_at=launcher.utcnow().isoformat())
    s["started_at_utc"] = launcher.utcnow().isoformat()
    s["preflight_monotonic_deadline"] = s["started_monotonic"] + p["preflight_deadline_seconds"]
    s["global_monotonic_deadline"] = s["started_monotonic"] + p["global_admission_seconds"]
    actual = deepcopy(s["admission_summary"])
    monkeypatch.setattr(launcher, "_validate_admission", lambda *a: actual)
    if defect == "pins_missing": s["launcher_pins"] = []
    elif defect == "not_admitted": s["admission_summary"]["admitted"] = False
    elif defect == "packet_sha": s["admission_summary"]["packet_sha256"] = "0" * 64
    elif defect == "summary": s["admission_summary"]["reserves"] = {"unvalidated": True}
    else: s["global_monotonic_deadline"] += 100
    with pytest.raises(RunLimitExceeded):
        launcher.validate_worker_session(p, s)
