"""Audited operational extension: local timeout180s, original dispatch/caps intact."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from uuid import uuid4

from src.collection_local_recovery import extension_pins
from src.resumable_collection import (ROOT, collect_chunk, digest, get_client, memory_available_mib,
                                      verify_pins, write_new)


def operational_proof(job, path):
    write_new(path, {"schema_version": "collection-local-timeout-extension-v1", "local_timeout_s": 180,
                    "job": str(Path(job).resolve()), "plan_sha256": digest(Path(job) / "plan.json"),
                    "extension_pins": extension_pins(), "generation_payload_changes": False})
    return digest(path)


def verify_operational(job, path, expected):
    data = Path(path).read_bytes()
    from hashlib import sha256
    if sha256(data).hexdigest() != expected:
        raise ValueError("Operational proof hash drift")
    proof = json.loads(data)
    if proof != {"schema_version": "collection-local-timeout-extension-v1", "local_timeout_s": 180,
                 "job": str(Path(job).resolve()), "plan_sha256": digest(Path(job) / "plan.json"),
                 "extension_pins": extension_pins(), "generation_payload_changes": False}:
        raise ValueError("Operational contract drift")
    verify_pins(proof["extension_pins"])


def extended_factory(tier, factory=get_client):
    client = factory(tier)
    if tier == "local":
        # get_client caches instances. Never wrap its method in place: repeated
        # local slots would wrap the already extended180s method again.
        class OperationalClient:
            def __getattr__(self, name):
                return getattr(client, name)

            def generate(self, *args, **kwargs):
                if kwargs.get("request_timeout_s") != 90:
                    raise ValueError("Unexpected original local timeout")
                return client.generate(*args, **{**kwargs, "request_timeout_s": 180})
        return OperationalClient()
    return client


def worker(job, free, free_sha, proof, proof_sha, max_ids, deadline):
    verify_operational(job, proof, proof_sha)
    return collect_chunk(job, free, free_sha, max_ids=max_ids, deadline_seconds=deadline,
                         client_factory=extended_factory)


def _safe_terminate_and_reap(process, terminate_and_reap, *, grace_seconds=5):
    try:
        terminate_and_reap(process)
    except Exception:
        process.terminate()
        try:
            process.wait(timeout=grace_seconds)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def supervise(job, free, free_sha, proof, proof_sha, max_ids, deadline):
    from src.next_run_launcher import terminate_and_reap
    from src.collection_ledger import Ledger
    if type(max_ids) is not int or not 1 <= max_ids <= 8 or not 0 < deadline <= 1800:
        raise ValueError("Invalid bounded chunk")
    verify_operational(job, proof, proof_sha)
    job, free, proof = (Path(p).resolve() for p in (job, free, proof))
    directory = job / "sessions" / uuid4().hex
    directory.mkdir(parents=True)
    ticket = directory / "worker-ticket.json"
    write_new(ticket, {"parent_pid": os.getpid(), "job": str(job), "max_ids": max_ids,
                      "deadline_seconds": deadline, "free_path": str(free), "free_sha256": free_sha})
    argv = [sys.executable, "-m", "scripts.collect_labels_extended", "worker", "--job", str(job),
            "--free-evidence", str(free), "--free-sha256", free_sha, "--proof", str(proof),
            "--proof-sha256", proof_sha, "--max-ids", str(max_ids), "--deadline-seconds", str(deadline),
            "--session-ticket", str(ticket)]
    start, reason = time.monotonic(), None
    worker_reaped = False
    with (directory / "worker.log").open("x") as output:
        process = subprocess.Popen(argv, cwd=ROOT, stdout=output, stderr=subprocess.STDOUT)
        try:
            while process.poll() is None:
                if time.monotonic() - start >= deadline or memory_available_mib() < 3072:
                    reason = "supervisor_deadline_or_ram"
                    break
                time.sleep(.25)
        finally:
            try:
                still_running = process.poll() is None
            except Exception:
                still_running = True
            if still_running:
                _safe_terminate_and_reap(process, terminate_and_reap)
            else:
                process.wait()
            try:
                worker_reaped = process.poll() is not None
            except Exception:
                worker_reaped = False
    with Ledger(job) as ledger:
        counters = ledger.snapshot()
    result = {"session": directory.name, "returncode": process.returncode, "stop_reason": reason,
              "elapsed_s": time.monotonic()-start, "worker_reaped": worker_reaped,
              "automatic_restart": False, "counters": counters, "operational_proof_sha256": proof_sha}
    write_new(directory / "supervisor.json", result)
    return result
