"""Packet-bound next-run launcher, with offline verification as the default.

All claims and journals are one-shot. Native worker partitions and the single
auxiliary partition remain disjoint; neither retries nor resume are implemented.
Workers write only runtime/response artifacts, never shared progress documents.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import subprocess
import threading
import time
from urllib.parse import urlsplit
from uuid import uuid4

import requests

from src.response_budget_next import ROOT, TIERS, make_packet_auxiliary, validate_pins
from src.run_limits import RunLimitExceeded


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def utcnow():
    return datetime.now(timezone.utc)


def write_json(path, value, *, exclusive=False):
    """Persist only artifact state; never release a consumed claim."""
    path = Path(path)
    with path.open("x" if exclusive else "w", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def memory_available_mib():
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) / 1024
    raise RunLimitExceeded("memory_unverified")


def verify_packet(packet_path, expected_sha256, *, require_unclaimed=True):
    """Read/verify only, with no client, network, response root or claim writes."""
    packet_path = Path(packet_path).resolve()
    if not re.fullmatch(r"[0-9a-f]{64}", str(expected_sha256)) or digest(packet_path) != expected_sha256:
        raise ValueError("Packet SHA256 mismatch")
    packet = json.loads(packet_path.read_text())
    validate_pins(packet)
    runtime = Path(packet["runtime_root"]).resolve()
    claims = [runtime / (tier + ".claim.json") for tier in (*TIERS, "packet")]
    if (runtime != packet_path.parent / "runtime"
            or packet["required_claims"] != [str(p) for p in claims]
            or any(c["required_claim"] != str(runtime / (c["tier"] + ".claim.json"))
                   for c in packet["commands"])
            or packet["execution_order"] != list(TIERS)):
        raise ValueError("Packet claims/order differ from reviewed launcher layout")
    if (type(packet["memory_min_available_mib"]) not in (int, float)
            or not math.isfinite(packet["memory_min_available_mib"])
            or packet["memory_min_available_mib"] < 3072):
        raise ValueError("RAM threshold cannot be weakened")
    for key in ("preflight_deadline_seconds", "global_admission_seconds",
                "inter_cloud_tier_cooldown_seconds"):
        value = packet[key]
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            raise ValueError("Invalid launcher deadline/cooldown")
    if packet["auxiliary_allocation"]["journal"] != str(runtime / "auxiliary-http.jsonl"):
        raise ValueError("Auxiliary journal differs from runtime partition")
    if require_unclaimed and (runtime.exists() or Path(packet["responses_root"]).exists()
                              or any(p.exists() for p in claims)):
        raise ValueError("Runtime/response namespace already claimed; no automatic restart")
    return packet


def _runtime_pins():
    paths = [ROOT / "src/next_run_launcher.py", ROOT / "src/quota_admission.py",
             ROOT / "scripts/launch_next_response_packet.py"]
    return [{"path": str(p), "sha256": digest(p)} for p in paths]


def _assert_session_pins(session):
    for pin in session["launcher_pins"]:
        if digest(pin["path"]) != pin["sha256"]:
            raise RunLimitExceeded("launcher_code_drift")
    if digest(session["admission_path"]) != session["admission_sha256"]:
        raise RunLimitExceeded("admission_proof_drift")
    if digest(session["packet_path"]) != session["packet_sha256"]:
        raise RunLimitExceeded("packet_drift")


def _validate_admission(packet, packet_sha256, proof, now):
    from src.quota_admission import require_admission
    return require_admission(packet, packet_sha256, proof, now)


def check_stop(packet, session, *, clock=None, memory=memory_available_mib):
    """Fail closed before every tier/request and while waiting for workers."""
    clock = time.monotonic if clock is None else clock
    runtime = Path(packet["runtime_root"])
    if any((runtime / name).exists() for name in ("stop-request.json", "memory-stop-request.json")):
        raise RunLimitExceeded("stop_requested")
    if clock() >= session["global_monotonic_deadline"]:
        raise RunLimitExceeded("global_deadline")
    if memory() < packet["memory_min_available_mib"]:
        raise RunLimitExceeded("memory_headroom")
    _assert_session_pins(session)
    valid_until = datetime.fromisoformat(session["admission_summary"]["valid_until"].replace("Z", "+00:00"))
    if valid_until.tzinfo is None or utcnow() >= valid_until:
        raise RunLimitExceeded("admission_lease_expired")


class MemoryWatchdog:
    """Sample immediately, before any local HTTP; signal parent via stop marker."""
    def __init__(self, runtime, threshold, *, memory=memory_available_mib, interval=2):
        self.runtime, self.threshold, self.memory = Path(runtime), threshold, memory
        self.interval, self.samples, self.minimum = interval, 0, None
        self._stop = threading.Event()
        self._thread = None
        self._journal = None
        self.failed = threading.Event()

    def sample(self):
        available = self.memory()
        self.samples += 1
        self.minimum = available if self.minimum is None else min(self.minimum, available)
        row = dict(at_utc=utcnow().isoformat(), MemAvailable_MiB=available,
                   minimum_available_MiB=self.minimum, samples=self.samples,
                   threshold_MiB=self.threshold)
        self._journal.write(json.dumps(row, allow_nan=False) + "\n")
        self._journal.flush()
        os.fsync(self._journal.fileno())
        if available < self.threshold:
            write_json(self.runtime / "memory-stop-request.json", row)
            raise RunLimitExceeded("memory_headroom")
        return row

    def _watch(self):
        while not self._stop.wait(self.interval):
            try:
                self.sample()
            except BaseException as error:
                self.failed.set()
                write_json(self.runtime / "memory-stop-request.json",
                           {"error_class": type(error).__name__, "automatic_restart": False})
                return

    def __enter__(self):
        self._journal = (self.runtime / "memory-samples.jsonl").open("x")
        try:
            self.sample()
            self._thread = threading.Thread(target=self._watch, name="packet-memory-watchdog", daemon=True)
            self._thread.start()
        except BaseException:
            self._journal.close()
            raise
        return self

    def __exit__(self, *exc):
        self._stop.set()
        if self._thread:
            self._thread.join()
        self._journal.close()


def terminate_and_reap(process, *, grace_seconds=5):
    """Never stop monitoring while a timed-out worker is still alive."""
    try:
        still_running = process.poll() is None
    except Exception:
        still_running = True
    if still_running:
        process.terminate()
        try:
            process.wait(timeout=grace_seconds)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
    else:
        process.wait()


def wait_worker(process, timeout, stop_check, *, clock=time.monotonic):
    end = clock() + timeout
    try:
        while True:
            stop_check()
            remaining = end - clock()
            if remaining <= 0:
                raise RunLimitExceeded("worker_timeout")
            try:
                return process.wait(timeout=min(0.25, remaining))
            except subprocess.TimeoutExpired:
                continue
    finally:
        # Also handles KeyboardInterrupt, memory stop, proof expiry and exceptions.
        terminate_and_reap(process)


@contextmanager
def packet_auxiliary(packet, session):
    """Use the reviewed factory once, anchored to the original invocation clock."""
    with make_packet_auxiliary(packet, journal=packet["auxiliary_allocation"]["journal"]) as aux:
        aux.limits.started = session["started_monotonic"]
        aux.limits.max_seconds = packet["global_admission_seconds"]
        yield aux


def _preflight(packet, session, aux, proof, stop_check):
    from src.llm_client import get_client
    base, key = get_client("flash")._connection()
    if base != "https://api.groq.com/openai/v1":
        raise RunLimitExceeded("preflight_endpoint_drift")
    rows = {}
    for route in ("groq_models", "ollama_tags"):
        stop_check()
        remaining = session["preflight_monotonic_deadline"] - time.monotonic()
        if remaining <= 0:
            raise RunLimitExceeded("preflight_deadline")
        aux.timeout = min(packet["auxiliary_allocation"]["per_request_timeout_seconds"], remaining)
        with aux.request(route, headers={"Authorization": "Bearer " + key} if route == "groq_models" else None) as response:
            rows[route] = response.json()
    if time.monotonic() >= session["preflight_monotonic_deadline"]:
        raise RunLimitExceeded("preflight_deadline")
    for b in packet["budgets"]:
        if b["tier"] == "local":
            models = [m for m in rows["ollama_tags"].get("models", []) if m.get("name") == b["model"]]
            if (len(models) != 1 or not re.fullmatch(r"[0-9a-f]{64}", str(proof.get("local_model_digest", "")))
                    or models[0].get("digest") != proof["local_model_digest"]):
                raise RunLimitExceeded("local_model_digest_drift_or_missing")
        else:
            models = [m for m in rows["groq_models"].get("data", []) if m.get("id") == b["model"]]
            if (len(models) != 1 or models[0].get("active") is not True
                    or models[0].get("context_window") != b["input_reservation_per_call"]):
                raise RunLimitExceeded("cloud_model_metadata_drift")
    aux.timeout = packet["auxiliary_allocation"]["per_request_timeout_seconds"]
    return {"status": "PASS_METADATA_CONTRACT", "auxiliary_http": 2,
            "local_model_digest": proof["local_model_digest"], "model_generations": 0}


def response_stop_reason(packet, tier, row, proof):
    b = next(b for b in packet["budgets"] if b["tier"] == tier)
    extra = row.get("extra", {})
    if row.get("error"):
        return "response_error"
    if extra.get("usage_missing") or extra.get("prior_attempt_usage_unknown"):
        return "usage_unknown"
    if row.get("finish_reason") not in ("stop", "completed"):
        return "incomplete_finish"
    if any(type(row.get(k)) is not int or row[k] < 0 for k in ("input_tokens", "output_tokens", "thinking_tokens")):
        return "usage_invalid"
    cost = row.get("cost_usd")
    if type(cost) not in (int, float) or not math.isfinite(cost) or cost < 0:
        return "cost_unknown_or_invalid"
    if row["output_tokens"] + row["thinking_tokens"] > b["output_cap_per_call"]:
        return "actual_output_exceeded_cap"
    if tier != "local":
        bounds = {r["id"]: r["input_tokens"] for r in proof.get("token_evidence", {}).get(tier, {}).get("rows", [])}
        bound = bounds.get(row.get("id"))
        if type(bound) is not int or bound < 0:
            return "proof_input_bound_missing"
        if row["input_tokens"] > bound:
            return "actual_input_exceeded_proof_bound"
    return None


def stop_after_response(packet, tier, row, proof, guard, limits):
    """Retain the attempted response, then close admission if usage drifts."""
    reason = response_stop_reason(packet, tier, row, proof)
    if guard.stopped:
        reason = reason or "native_transport_stopped"
    if reason:
        guard.stopped = True
        limits.stop_reason = reason
        write_json(Path(packet["runtime_root"]) / (tier + "-response-stop.json"),
                   dict(reason=reason, id=row.get("id"), automatic_restart=False))
    return reason


def verify_tier_artifacts(packet, tier, proof=None):
    """Exit zero alone is insufficient: reconcile bounded receipts/raw/journal."""
    b = next(b for b in packet["budgets"] if b["tier"] == tier)
    scope = packet["scopes"][tier]
    folder = Path(packet["responses_root"]) / (packet["dataset_version"] + "-" + packet["dataset_sha256"][:12])
    receipts = list(folder.glob(tier + ".*.run.json"))
    if len(receipts) != 1:
        raise RunLimitExceeded("missing_or_multiple_native_receipts")
    receipt = json.loads(receipts[0].read_text())
    raw = folder / (tier + ".jsonl")
    rows = [json.loads(line) for line in raw.read_text().splitlines() if line.strip()]
    limits = receipt["limits"]
    expected = scope["selected_ids"]
    identity = ("dataset_version", "dataset_sha256", "dataset_manifest_sha256")
    if (receipt.get("status") != "COMPLETED" or receipt.get("pending_ids") != []
            or receipt.get("selected_ids") != expected or receipt.get("responses_written") != b["generation_cap"]
            or [row.get("id") for row in rows] != expected or len(rows) != b["generation_cap"]
            or any(receipt.get(k) != packet[k] for k in identity)
            or receipt.get("scope_selection_sha256") != next(c["scope_sha256"] for c in packet["commands"] if c["tier"] == tier)):
        raise RunLimitExceeded("native_receipt_scope_or_completion_mismatch")
    for row in rows:
        if (row.get("run_id") != receipt["run_id"] or row.get("model") != b["model"]
                or any(row.get(k) != packet[k] for k in identity)
                or row.get("generation_config_sha256") != scope["generation_config_sha256"]
                or row.get("question_content_sha256") != scope["question_content_sha256_by_id"].get(row["id"])
                or response_stop_reason(packet, tier, row, proof or {})
                or row.get("extra", {}).get("attempts") != 1
                or row.get("extra", {}).get("usage_missing")
                or row.get("extra", {}).get("prior_attempt_usage_unknown")
                or row.get("cost_usd") is None):
            raise RunLimitExceeded("native_response_error_unknown_or_contract_drift")
    expected_limits = dict(requests=b["native_http_cap"], max_requests=b["native_http_cap"],
        output_tokens_reserved=b["total_output_token_cap"], max_output_tokens=b["total_output_token_cap"],
        max_cost_usd=b["modeled_reserve_ceiling_usd"], unknown_usage_attempts=0, stop_reason=None)
    if any(limits.get(k) != value for k, value in expected_limits.items()):
        raise RunLimitExceeded("native_receipt_limits_mismatch")
    journal = Path(packet["runtime_root"]) / (tier + "-http.jsonl")
    dispatches = [json.loads(line) for line in journal.read_text().splitlines() if line.strip()]
    dispatches = [r for r in dispatches if r.get("event") == "DISPATCH"]
    if (len(dispatches) != b["native_http_cap"]
            or sum(r.get("method") == "POST" for r in dispatches) != b["generation_cap"]
            or sum(r.get("method") == "GET" for r in dispatches) != b["metadata_http_cap"]):
        raise RunLimitExceeded("native_transport_receipt_mismatch")
    return dict(status="RECONCILED_NOT_REVIEWED", responses=len(rows), native_http=len(dispatches),
                receipt_sha256=digest(receipts[0]), raw_sha256=digest(raw), journal_sha256=digest(journal))


def launch_packet(packet_path, expected_sha256, admission_path, **kwargs):
    """Coordinate legacy packets with the new cumulative collection registry."""
    from src.collection_ledger import active_collection, registry_gate
    with registry_gate():
        packet = verify_packet(packet_path, expected_sha256)
        if active_collection(packet["dataset_sha256"]):
            raise RunLimitExceeded("dataset_owned_by_resumable_collection")
        return _launch_legacy_packet(packet_path, expected_sha256, admission_path, **kwargs)


def _launch_legacy_packet(packet_path, expected_sha256, admission_path, *,
                  admission_validator=_validate_admission, preflight=_preflight,
                  popen=subprocess.Popen, memory=memory_available_mib):
    """Execute only with a fresh hash-bound proof; never called by default CLI."""
    packet = verify_packet(packet_path, expected_sha256)
    proof_path = Path(admission_path).resolve()
    proof = json.loads(proof_path.read_text())
    admission_summary = admission_validator(packet, expected_sha256, proof, utcnow())
    runtime = Path(packet["runtime_root"])
    started = time.monotonic()
    session = dict(schema_version="next-launch-session-v1", owner_run_id=uuid4().hex,
        packet_path=str(Path(packet_path).resolve()), packet_sha256=expected_sha256,
        admission_path=str(proof_path), admission_sha256=digest(proof_path),
        launcher_pins=_runtime_pins(), admission_summary=admission_summary, started_monotonic=started,
        started_at_utc=utcnow().isoformat(), global_monotonic_deadline=started + packet["global_admission_seconds"],
        preflight_monotonic_deadline=started + packet["preflight_deadline_seconds"],
        automatic_restart=False, automatic_resume=False)
    runtime.mkdir(exist_ok=False)
    # A partial acquisition is deliberately retained. No cleanup can reset spent admission.
    for claim in packet["required_claims"]:
        write_json(claim, session, exclusive=True)
    Path(packet["responses_root"]).mkdir(parents=True, exist_ok=False)
    session_path = runtime / "session.json"
    write_json(session_path, session, exclusive=True)
    result = dict(status="IN_PROGRESS", packet_sha256=expected_sha256, tiers=[],
                  generation_cap=packet["total_generation_cap"],
                  native_http_cap=packet["total_native_http_cap"], total_http_cap=packet["total_http_cap"])
    watchdog = MemoryWatchdog(runtime, packet["memory_min_available_mib"], memory=memory)
    def stop():
        if watchdog.failed.is_set():
            raise RunLimitExceeded("watchdog_failed")
        check_stop(packet, session, memory=memory)
    try:
        with watchdog:
            stop()
            with packet_auxiliary(packet, session) as aux:
                write_json(runtime / "preflight.json", preflight(packet, session, aux, proof, stop), exclusive=True)
                for tier in TIERS:
                    stop()
                    if tier == "pro":
                        until = time.monotonic() + packet["inter_cloud_tier_cooldown_seconds"]
                        while time.monotonic() < until:
                            stop()
                            time.sleep(min(0.25, until - time.monotonic()))
                    command = next(c for c in packet["commands"] if c["tier"] == tier)
                    budget = next(b for b in packet["budgets"] if b["tier"] == tier)
                    stop()
                    tier_started = time.monotonic()
                    tier_state = {"tier": tier, "started_monotonic": tier_started,
                                  "deadline": min(session["global_monotonic_deadline"], tier_started + budget["deadline_seconds"])}
                    write_json(runtime / (tier + "-window.json"), tier_state, exclusive=True)
                    argv = [str(ROOT / ".venv/bin/python"), "-m", "scripts.launch_next_response_packet",
                            "--worker", str(session_path), "--tier", tier]
                    with (runtime / (tier + "-native-output.txt")).open("x") as output:
                        process = popen(argv, cwd=ROOT, stdout=output, stderr=subprocess.STDOUT,
                                        env={**os.environ, **command["environment"], "PYTHONUNBUFFERED": "1"})
                        try:
                            write_json(runtime / (tier + "-launch.json"), {"pid": process.pid, "argv": argv}, exclusive=True)
                            rc = wait_worker(process, tier_state["deadline"] - time.monotonic(), stop)
                        finally:
                            # Includes launch-journal failures before wait_worker starts.
                            terminate_and_reap(process)
                    result["tiers"].append({"tier": tier, "returncode": rc})
                    if rc != 0:
                        raise RunLimitExceeded("native_worker_stopped_" + tier)
                    result["tiers"][-1]["artifacts"] = verify_tier_artifacts(packet, tier, proof)
                    if tier == "local":
                        # One shared instance also accounts for post-local HEAD + GET diagnostics.
                        for route in ("ollama_heartbeat", "ollama_ps"):
                            stop()
                            with aux.request(route):
                                pass
                result.update(status="COLLECTION_COMPLETE_REVIEW_PENDING", auxiliary=aux.snapshot())
    except BaseException as error:
        result.update(status="STOPPED_NO_AUTOMATIC_RESTART", error_class=type(error).__name__)
        if isinstance(error, RunLimitExceeded):
            result["stop_code"] = str(error)
        write_json(runtime / "stop-request.json", {"reason": type(error).__name__, "automatic_restart": False})
        if isinstance(error, (KeyboardInterrupt, SystemExit)):
            raise
    finally:
        write_json(runtime / "launcher-result.json", result)
    return result


class NativeTransportGuard:
    """Allowlisted, durable native partition; stop gate precedes every transport."""
    def __init__(self, packet, session, tier, transport, *, stop_check=None):
        self.packet, self.session, self.tier, self.transport = packet, session, tier, transport
        self.budget = next(b for b in packet["budgets"] if b["tier"] == tier)
        self.window = json.loads((Path(packet["runtime_root"]) / (tier + "-window.json")).read_text())
        self.stop_check = stop_check or (lambda: check_stop(packet, session))
        self.state = dict(http=0, generations=0, metadata=0, output_reserved=0)
        self.journal = (Path(packet["runtime_root"]) / (tier + "-http.jsonl")).open("x")
        self.stopped = False
        self.last_generation_at = None
        self.min_interval = session["admission_summary"].get("generation_min_interval_seconds", 60.001)
        if type(self.min_interval) not in (int, float) or not math.isfinite(self.min_interval) or self.min_interval < 60.001:
            raise ValueError("Invalid cloud dispatch interval")
        from src.prompts import SYSTEM_SOLVER, solver_prompt
        self.system = SYSTEM_SOLVER
        data = next(p["path"] for p in packet["input_pins"] if p["role"] == "dataset")
        by_id = {r["id"]: r for r in (json.loads(line) for line in Path(data).read_text().splitlines() if line.strip())}
        scope = packet["scopes"][tier]
        self.prompts = [solver_prompt(by_id[i]["question"], by_id[i]["answer_type"]) for i in scope["selected_ids"]]

    def _event(self, event, **value):
        self.journal.write(json.dumps(dict(event=event, **value), allow_nan=False) + "\n")
        self.journal.flush()
        os.fsync(self.journal.fileno())

    def send(self, session, method, url, **kwargs):
        self.stop_check()
        remaining = min(self.window["deadline"], self.session["global_monotonic_deadline"]) - time.monotonic()
        if self.stopped or remaining <= 0:
            raise RunLimitExceeded("native_stopped_or_deadline")
        method, address = method.upper(), urlsplit(url)
        generation = method == "POST"
        allowed = ((self.tier == "local" and method == "POST" and address.scheme == "http"
                    and address.hostname in ("localhost", "127.0.0.1") and address.port == 11434
                    and address.path == "/api/chat")
                   or (self.tier != "local" and address.scheme == "https" and address.hostname == "api.groq.com"
                       and address.port in (None, 443) and (method, address.path) in
                       (("GET", "/openai/v1/models"), ("POST", "/openai/v1/responses"))))
        if (not allowed or address.query or address.fragment or address.username or address.password
                or kwargs.get("allow_redirects") is not False):
            raise RunLimitExceeded("transport_allowlist")
        if self.state["http"] >= self.budget["native_http_cap"]:
            raise RunLimitExceeded("native_http_cap")
        if generation:
            if self.tier != "local" and self.last_generation_at is not None:
                until = self.last_generation_at + self.min_interval
                while time.monotonic() < until:
                    self.stop_check()
                    if time.monotonic() >= self.window["deadline"]:
                        raise RunLimitExceeded("native_tier_deadline")
                    time.sleep(min(0.25, max(0, until - time.monotonic())))
            payload = kwargs.get("json") or {}
            cap = ((payload.get("options") or {}).get("num_predict") if self.tier == "local"
                   else payload.get("max_output_tokens"))
            if (payload.get("model") != self.budget["model"] or cap != self.budget["output_cap_per_call"]
                    or self.state["generations"] >= self.budget["generation_cap"]
                    or self.state["output_reserved"] + cap > self.budget["total_output_token_cap"]):
                raise RunLimitExceeded("payload_or_generation_cap_drift")
            prompt = self.prompts[self.state["generations"]]
            expected_messages = [{"role": "system", "content": self.system}, {"role": "user", "content": prompt}]
            if ((self.tier == "local" and payload.get("messages") != expected_messages)
                    or (self.tier != "local" and (payload.get("input") != prompt or payload.get("instructions") != self.system))):
                raise RunLimitExceeded("payload_prompt_drift")
            self.state["generations"] += 1
            self.state["output_reserved"] += cap
        else:
            if self.state["metadata"] >= self.budget["metadata_http_cap"]:
                raise RunLimitExceeded("native_metadata_cap")
            self.state["metadata"] += 1
        self.state["http"] += 1
        try:
            self._event("DISPATCH", **self.state, method=method, path=address.path)
            self.stop_check()
            remaining = min(self.window["deadline"], self.session["global_monotonic_deadline"]) - time.monotonic()
            if remaining <= 0:
                raise RunLimitExceeded("native_tier_deadline")
            timeout = kwargs.get("timeout")
            if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
                raise RunLimitExceeded("invalid_transport_timeout")
            kwargs["timeout"] = min(timeout, remaining)
            response = self.transport(session, method, url, **kwargs)
            if generation:
                # Wait a full minute after the preceding response completed.
                self.last_generation_at = time.monotonic()
            self._event("RESPONSE", sequence=self.state["http"], status_code=response.status_code)
            if response.status_code != 200:
                self.stopped = True
            elif not generation:
                models = [m for m in response.json().get("data", []) if m.get("id") == self.budget["model"]]
                if len(models) != 1 or models[0].get("active") is not True or models[0].get("context_window") != self.budget["input_reservation_per_call"]:
                    raise RunLimitExceeded("native_metadata_drift")
            return response
        except BaseException:
            self.stopped = True
            raise

    def close(self):
        self.journal.close()


def validate_worker_session(packet, session):
    """Reconstruct admission at its original check time, never grant a new window."""
    expected_paths = {str(ROOT / name) for name in ("src/next_run_launcher.py", "src/quota_admission.py",
                                                   "scripts/launch_next_response_packet.py")}
    pins = session.get("launcher_pins", [])
    if len(pins) != len(expected_paths) or {p.get("path") for p in pins} != expected_paths:
        raise RunLimitExceeded("worker_launcher_pins_missing_or_duplicate")
    _assert_session_pins(session)
    summary = session["admission_summary"]
    if summary.get("admitted") is not True or summary.get("packet_sha256") != session["packet_sha256"]:
        raise RunLimitExceeded("worker_admission_summary_unverified")
    checked = datetime.fromisoformat(summary["checked_at"].replace("Z", "+00:00"))
    started = datetime.fromisoformat(session["started_at_utc"].replace("Z", "+00:00"))
    if (checked.tzinfo is None or started.tzinfo is None or not 0 <= (started - checked).total_seconds() <= 120
            or session["global_monotonic_deadline"] != session["started_monotonic"] + packet["global_admission_seconds"]
            or session["preflight_monotonic_deadline"] != session["started_monotonic"] + packet["preflight_deadline_seconds"]):
        raise RunLimitExceeded("worker_original_window_drift")
    # The same frozen evidence must produce exactly the admitted summary.
    proof = json.loads(Path(session["admission_path"]).read_text())
    if _validate_admission(packet, session["packet_sha256"], proof, checked) != summary:
        raise RunLimitExceeded("worker_admission_summary_drift")
    return proof


def run_worker(session_path, tier):
    if tier not in TIERS:
        raise ValueError("Unknown worker tier")
    session = json.loads(Path(session_path).read_text())
    packet = verify_packet(session["packet_path"], session["packet_sha256"], require_unclaimed=False)
    proof = validate_worker_session(packet, session)
    runtime = Path(packet["runtime_root"])
    if Path(session_path).resolve() != runtime / "session.json":
        raise RunLimitExceeded("worker_session_path_drift")
    for claim in packet["required_claims"]:
        if json.loads(Path(claim).read_text()) != session:
            raise RunLimitExceeded("worker_claim_drift")
    check_stop(packet, session)
    command = next(c for c in packet["commands"] if c["tier"] == tier)
    os.environ.update(command["environment"])
    # Config caches may be loaded during imports; freeze the already pinned profile.
    from src.config import load_yaml
    load_yaml.cache_clear()
    import scripts.run_models as runner
    guard = NativeTransportGuard(packet, session, tier, requests.sessions.Session.request)
    original_request = requests.sessions.Session.request
    original_append, original_limits = runner.append_jsonl, runner.limits_from_args
    native_limits = {}

    def bounded_limits(args):
        limits = original_limits(args)
        limits.started = guard.window["started_monotonic"]
        limits.max_seconds = guard.window["deadline"] - limits.started
        native_limits["value"] = limits
        return limits

    def append_artifact(path, row):
        original_append(path, row)
        with Path(path).open("rb") as stream:
            os.fsync(stream.fileno())
        stop_after_response(packet, tier, row, proof, guard, native_limits["value"])
        # No callback to shared tracking: workers only persist bounded artifacts.

    requests.sessions.Session.request = lambda self, method, url, **kw: guard.send(self, method, url, **kw)
    runner.limits_from_args, runner.append_jsonl = bounded_limits, append_artifact
    try:
        return runner.main(command["native_argv"][3:])
    finally:
        requests.sessions.Session.request = original_request
        runner.limits_from_args, runner.append_jsonl = original_limits, original_append
        guard.close()
