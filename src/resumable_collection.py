"""Bounded, restartable collection using the frozen three-tier response contract.

Provider quota remaining is observational, never assumed. Durable attempt/HTTP
reservations replace the old packet's all-at-once quota proof for this protocol.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import random
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit
from uuid import uuid4

import pandas as pd
import requests

from scripts.run_models import generation_fingerprint
from src.answer_extract import GRADER_VERSION, grade
from src.config import models_cfg, models_config_path
from src.data_adapters import content_hash
from src.labeling import TIERS, build_labels, load_dataset, validate_contract
from src.llm_client import get_client
from src.multisource_labels import build_labels_from_manifest
from src.prompts import SYSTEM_SOLVER, solver_prompt
from src.run_limits import RunLimits

ROOT = Path(__file__).resolve().parents[1]
CONTEXT_BOUND = 131072
LOCAL_DIGEST = "357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b"
MODELS = {"local": "qwen2.5:3b", "flash": "openai/gpt-oss-20b", "pro": "openai/gpt-oss-120b"}
CAPS = {"local": 1024, "flash": 3072, "pro": 6144}
SAFE_HEADERS = ("retry-after", "x-ratelimit-limit-requests", "x-ratelimit-remaining-requests",
                "x-ratelimit-reset-requests", "x-ratelimit-limit-tokens",
                "x-ratelimit-remaining-tokens", "x-ratelimit-reset-tokens")


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def write_new(path, value):
    """Idempotent artifact recovery; an existing different artifact is an error."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if path.exists():
        if path.read_text() != text:
            raise ValueError("Existing artifact differs: " + path.name)
        return
    with path.open("x", encoding="utf-8") as stream:
        stream.write(text)
        stream.flush()
        os.fsync(stream.fileno())


def verify_pins(pins, *, runtime_job=None):
    """Only runtime pins may be redirected. A partial snapshot fails closed."""
    directory = Path(runtime_job) / 'runtime' if runtime_job is not None else None
    if directory is not None and directory.is_symlink():
        raise ValueError('Invalid runtime snapshot')
    snapshot = directory is not None and directory.exists()
    for pin in pins:
        source = Path(pin['path'])
        path = directory / source.name if snapshot else source
        if (snapshot and path.is_symlink()) or not path.is_file() or digest(path) != pin['sha256']:
            raise ValueError('Collection input/source hash drift: ' + source.name)


def verify_job_pins(plan, job_dir):
    verify_pins(plan['input_pins'])
    verify_pins(plan['runtime_pins'], runtime_job=job_dir)


def _profile_contract(contract):
    profile = models_cfg()
    if profile.get("ollama", {}).get("host") != "http://localhost:11434":
        raise ValueError("Collection requires the pinned loopback Ollama endpoint")
    for tier in TIERS:
        cfg = profile["tiers"][tier]
        expected_provider = "ollama" if tier == "local" else "groq"
        if (cfg.get("provider") != expected_provider or cfg.get("model") != MODELS[tier]
                or cfg.get("max_output_tokens") != CAPS[tier] or cfg.get("max_workers") != 1
                or (tier != "local" and cfg.get("rpm") != 1)):
            raise ValueError("Unreviewed model/profile configuration")
        fake = SimpleNamespace(provider=cfg["provider"], model=cfg["model"], cfg=cfg,
                               temperature=profile["generation"]["temperature"], max_output_tokens=CAPS[tier])
        if generation_fingerprint(fake, {"max_output_tokens": CAPS[tier]}) != contract["tiers"][tier]["generation_config_sha256"]:
            raise ValueError("Frozen prompt/model fingerprint drift")
    return profile


def validate_free_evidence(path, expected_sha256, account=None, *, now=None):
    if digest(path) != expected_sha256:
        raise ValueError("Free evidence hash drift")
    evidence = json.loads(Path(path).read_text())
    observed_at = datetime.fromisoformat(evidence["observed_at"])
    if observed_at.tzinfo is None:
        raise ValueError("Free evidence timestamp must include a timezone")
    observed = observed_at.timestamp()
    now = time.time() if now is None else now
    if (not 0 <= now - observed <= 86400 or evidence.get("account_plan") != "free"
            or evidence.get("source") != "authenticated_browser_billing"
            or evidence.get("visible_plan_name") != "Free" or evidence.get("visible_price") != "$0"
            or evidence.get("current_plan_marker") is not True
            or evidence.get("url") != "https://console.groq.com/settings/billing/plans"
            or not evidence.get("organization") or not evidence.get("project")):
        raise ValueError("Fresh authenticated Free/account evidence required")
    identity = {key: evidence[key] for key in ("organization", "project")}
    if account is not None and identity != account:
        raise ValueError("Free evidence account/project changed")
    return {"path": str(Path(path).resolve()), "sha256": expected_sha256, "account": identity,
            "observed_at": evidence["observed_at"], "remaining_quota": None}


def _collection_labels(frame, identity, path, contract, *, view):
    manifest = json.loads(Path(path).read_text())
    if view and manifest == {**identity, 'schema_version': 'response-sources-v1', 'sources': []}:
        return build_labels(frame, identity, {}, contract=contract)
    return build_labels_from_manifest(frame, identity, path, contract=contract, apply_manual=True)


def _heldout_view(dataset_path, identity, contract, manifest_path, job_dir, frame):
    # Validate all parent sources before dropping train-only evidence. Existing
    # held-out responses need explicit provenance migration, never recollection.
    metadata = json.loads(Path(manifest_path).read_text())
    _collection_labels(frame, identity, manifest_path, contract, view=True)
    selected = frame[frame.split.isin(('val', 'test'))]
    if set(selected.split) != {'val', 'test'} or len(selected) == len(frame):
        raise ValueError('Expected a proper held-out subset containing val and test')
    ids = set(selected.id)
    if any(ids.intersection(source['ids']) for source in metadata['sources']):
        raise ValueError('Held-out responses already exist in parent manifest')
    directory = Path(job_dir).resolve().with_name(Path(job_dir).name + '.view')
    data = directory / 'dataset.jsonl'
    raw = Path(dataset_path).read_bytes()
    if sha256(raw).hexdigest() != identity['dataset_sha256']:
        raise ValueError('Parent dataset changed during preparation')
    lines = [line for line in raw.splitlines(keepends=True) if json.loads(line)['id'] in ids]
    write_new(data, b''.join(lines).decode('utf-8'))
    write_new(directory / 'manifest.json', {
        'version': identity['dataset_version'] + '-heldout', 'parent': identity,
        'splits': ['val', 'test'], 'files': [{'path': data.name, 'size_bytes': data.stat().st_size,
                                            'sha256': digest(data)}]})
    subset, child = load_dataset(data)
    cp, mp = directory / 'contract.json', directory / 'response-sources.json'
    write_new(cp, {**contract, **child})
    write_new(mp, {**child, 'schema_version': 'response-sources-v1', 'sources': []})
    return data, cp, mp, subset, child


def prepare_collection(dataset_path, contract_path, manifest_path, job_dir, free_path, free_sha256,
                       *, splits=None):
    """Pass splits=('val', 'test') to freeze a separate sibling <job>.view."""
    from src.collection_ledger import initialize
    frame, identity = load_dataset(dataset_path)
    contract = json.loads(Path(contract_path).read_text())
    validate_contract(contract, identity)
    if frame.groupby("group_id").split.nunique().gt(1).any():
        raise ValueError("Dataset crosses problem groups between splits")
    profile = _profile_contract(contract)
    evidence = validate_free_evidence(free_path, free_sha256)
    parent_paths = []
    if splits is not None:
        if tuple(splits) != ('val', 'test'):
            raise ValueError('Only the ordered val/test view is supported')
        parent_paths = [dataset_path, Path(dataset_path).with_name('manifest.json'), contract_path, manifest_path]
        dataset_path, contract_path, manifest_path, frame, identity = _heldout_view(
            dataset_path, identity, contract, manifest_path, job_dir, frame)
        contract = json.loads(contract_path.read_text())
    labels, summary, _ = _collection_labels(frame, identity, manifest_path, contract, view=splits is not None)
    metadata = json.loads(Path(manifest_path).read_text())
    present = {(source["tier"], identifier) for source in metadata["sources"] for identifier in source["ids"]}
    missing = labels.loc[labels.label.isna(), "id"].tolist()
    # Choose groups by metadata only, never question/gold/verdict. Train first;
    # round-robin sources within each split, deterministic group shuffle.
    label_index = labels.set_index("id")
    order = []
    rng = random.Random(42)
    for split in ("train", "val", "test"):
        scope = frame[frame.id.isin(missing) & frame.split.eq(split)]
        pools = []
        for source in sorted(scope.source.unique()):
            groups = [sorted(g.id.tolist()) for _, g in scope[scope.source.eq(source)].groupby("group_id", sort=True)]
            rng.shuffle(groups)
            pools.append(groups)
        while any(pools):
            for pool in pools:
                if pool:
                    order.extend(pool.pop())
    slots = []
    for identifier in order:
        for tier in TIERS:
            if (tier, identifier) not in present and label_index.loc[identifier, "response_status_" + tier] != "valid":
                slots.append({"slot_key": identifier + "/" + tier, "id": identifier, "tier": tier})
    if not slots:
        raise ValueError("No missing responses to collect; existing ungradable responses require review")
    pins = [{"path": str(Path(p).resolve()), "sha256": digest(p)} for p in
            (*parent_paths, dataset_path, Path(dataset_path).with_name("manifest.json"), contract_path,
             manifest_path, models_config_path())]
    for source in metadata["sources"]:
        for key in ("path", "manual_review_ledger"):
            if source.get(key):
                path = (Path(manifest_path).parent / source[key]).resolve()
                pins.append({"path": str(path), "sha256": digest(path)})
    runtime = ("src/resumable_collection.py", "src/collection_ledger.py", "scripts/collect_labels.py",
               "src/llm_client.py", "src/run_limits.py", "src/prompts.py", "src/answer_extract.py",
               "src/labeling.py", "src/multisource_labels.py", "src/data_adapters.py",
               "src/config.py", "scripts/run_models.py", "src/next_run_launcher.py")
    runtime_pins = [{"path": str(ROOT / p), "sha256": digest(ROOT / p)} for p in runtime]
    prices = {t: {"in": profile["tiers"][t]["price_in"], "out": profile["tiers"][t]["price_out"]} for t in TIERS}
    cost = lambda tier: (CONTEXT_BOUND * prices[tier]["in"] + CAPS[tier] * prices[tier]["out"]) / 1e6
    generation_cap = len(slots) + 30
    policy = {"max_generation_attempts": generation_cap, "max_http": 2 * generation_cap + 500,
              "max_aux_http": 500, "max_output_tokens": sum(CAPS[s["tier"]] for s in slots) + 30 * max(CAPS.values()),
              "max_modeled_cost_usd": math.ceil((sum(cost(s["tier"]) for s in slots) + 30 * max(cost(t) for t in TIERS)) * 100) / 100}
    plan = {"schema_version": "resumable-collection-v1", **identity,
            "job_key": sha256((identity["dataset_sha256"] + digest(contract_path)).encode()).hexdigest(),
            "dataset_path": str(Path(dataset_path).resolve()), "contract_path": str(Path(contract_path).resolve()),
            "base_manifest_path": str(Path(manifest_path).resolve()), "contract": contract,
            "input_pins": pins, "runtime_pins": runtime_pins, "account": evidence["account"],
            "initial_free_evidence": evidence, "ordered_ids": order, "missing_slots": len(slots),
            "prior_assigned_rows": summary["assigned_rows"], "seed": 42, "prices": prices,
            "policy": policy, "local_model_digest": LOCAL_DIGEST, "cloud_interval_seconds": 60.001,
            "chunk_max_ids": 8, "chunk_max_generations": 24, "chunk_max_http": 49,
            "chunk_max_output_tokens": 8 * sum(CAPS.values()), "chunk_modeled_cost_usd": 0.64,
            "chunk_deadline_seconds": 1800, "memory_min_available_mib": 3072}
    if splits is not None:
        plan['splits'] = list(splits)
        plan['parent_dataset_sha256'] = pins[0]['sha256']
    initialize(job_dir, plan, slots)
    return plan


def retry_after_epoch(value, *, now=None):
    if not value:
        return None
    now = time.time() if now is None else now
    try:
        seconds = float(value)
        result = now + seconds
    except (ValueError, TypeError):
        try:
            result = parsedate_to_datetime(value).timestamp()
        except (ValueError, TypeError, OverflowError):
            return None
    if not math.isfinite(result) or not now <= result <= now + 86400:
        return None
    return max(now + 60.001, result)


class CollectionTransport:
    """Persist each allowlisted physical HTTP reservation before sending it."""
    def __init__(self, ledger, slot, attempt_id, limits, original, *, clock=time.time, sleeper=time.sleep):
        self.ledger, self.slot, self.attempt_id = ledger, slot, attempt_id
        self.limits, self.original, self.clock, self.sleeper = limits, original, clock, sleeper
        self.status_code = None
        self.cooldown = None
        self.generation_intent = False

    def send(self, session, method, url, **kwargs):
        self.limits.check()
        method = method.upper()
        address = urlsplit(url)
        if address.username or address.password or address.query or address.fragment:
            raise ValueError("Unexpected request URL")
        tier = self.slot["tier"] if self.slot else None
        local = address.scheme == "http" and address.hostname == "localhost" and address.port == 11434
        cloud = address.scheme == "https" and address.hostname == "api.groq.com" and address.port in (None, 443)
        auxiliary = self.slot is None and method == "GET" and local and address.path == "/api/tags"
        metadata = tier in ("flash", "pro") and method == "GET" and cloud and address.path == "/openai/v1/models"
        generation = method == "POST" and ((tier == "local" and local and address.path == "/api/chat")
                                            or (tier in ("flash", "pro") and cloud and address.path == "/openai/v1/responses"))
        if not (auxiliary or metadata or generation) or kwargs.get("params") or kwargs.get("data"):
            raise ValueError("Transport route is not allowlisted")
        cap, cost = 0, 0.0
        if generation:
            item = self.slot["item"]
            prompt = solver_prompt(item["question"], item["answer_type"])
            expected = ({"model": MODELS[tier], "messages": [{"role": "system", "content": SYSTEM_SOLVER},
                         {"role": "user", "content": prompt}], "stream": False,
                         "options": {"temperature": 0.0, "num_predict": CAPS[tier]}} if tier == "local" else
                        {"model": MODELS[tier], "input": prompt, "store": False,
                         "max_output_tokens": CAPS[tier], "instructions": SYSTEM_SOLVER})
            if kwargs.get("json") != expected:
                raise ValueError("Prompt/model/output payload differs from the frozen contract")
            if tier != "local":
                last = self.ledger.snapshot().get("last_generation_at", {}).get(tier)
                wait = max(0, (last or 0) + self.ledger.plan["cloud_interval_seconds"] - self.clock())
                if wait >= self.limits.remaining_seconds():
                    raise ValueError("Chunk deadline before persistent rate interval")
                if wait:
                    self.sleeper(wait)
                self.limits.check()
            cap = CAPS[tier]
            price = self.ledger.plan["prices"][tier]
            cost = ((0 if tier == "local" else CONTEXT_BOUND) * price["in"] + cap * price["out"]) / 1e6
        http_id = self.ledger.reserve_http(self.attempt_id, "generation" if generation else "local_tags" if auxiliary else "metadata",
                                           output_tokens=cap, cost_usd=cost)
        self.generation_intent |= generation
        self.status_code = None
        session.trust_env = False
        response = self.original(session, method, url, **{**kwargs, "allow_redirects": False,
                                  "timeout": min(kwargs.get("timeout", 60), self.limits.remaining_seconds())})
        self.status_code = response.status_code
        headers = {key: response.headers[key] for key in SAFE_HEADERS if key in response.headers}
        self.ledger.http_result(http_id, response.status_code, headers=headers)
        if response.status_code == 429:
            self.cooldown = retry_after_epoch(headers.get("retry-after"), now=self.clock())
        if response.status_code != 200:
            response.close()
            raise requests.HTTPError("collection_http_status_" + str(response.status_code))
        if metadata:
            candidates = [m for m in response.json().get("data", []) if m.get("id") == MODELS[tier]]
            if (len(candidates) != 1 or candidates[0].get("active") is not True
                    or type(candidates[0].get("context_window")) is not int
                    or not CAPS[tier] <= candidates[0]["context_window"] <= CONTEXT_BOUND):
                raise ValueError("Model metadata drift")
        if generation:
            body = response.json()
            if body.get("model") not in (None, MODELS[tier]):
                raise ValueError("Response model changed")
            if not body.get("error") and body.get("status") not in ("failed", "cancelled"):
                # Preserve a successful provider body before client parsing or
                # grading. A crash here remains an uncertain POST intent and
                # can be reconciled from this artifact without generating again.
                write_new(self.ledger.job_dir / "transport" / (str(http_id) + ".json"),
                          {"http_id": http_id, "attempt_id": self.attempt_id, "body": body})
        return response

    @contextmanager
    def installed(self):
        guard = self
        def request(session, method, url, **kwargs):
            return guard.send(session, method, url, **kwargs)
        with patch("requests.sessions.Session.request", request):
            yield self


def memory_available_mib():
    fields = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
    return int(fields["MemAvailable"].split()[0]) / 1024


def _selected_slots(plan, pending, frame, max_ids):
    pending_keys = {p["slot_key"] for p in pending}
    by_id = frame.set_index("id", drop=False)
    selected, used_groups = [], set()
    for identifier in plan["ordered_ids"]:
        group = by_id.loc[identifier, "group_id"]
        if group in used_groups:
            continue
        peers = [i for i in plan["ordered_ids"] if by_id.loc[i, "group_id"] == group]
        active = [i for i in peers if any(i + "/" + t in pending_keys for t in TIERS)]
        if len(selected) + len(active) <= max_ids:
            selected.extend(active)
            used_groups.add(group)
        if len(selected) == max_ids:
            break
    return [dict(slot_key=i + "/" + t, id=i, tier=t, item=by_id.loc[i].to_dict())
            for i in selected for t in TIERS if i + "/" + t in pending_keys]


def collect_chunk(job_dir, free_path, free_sha256, *, max_ids=1, deadline_seconds=240,
                  client_factory=get_client, transport=None, memory=memory_available_mib):
    from src.collection_ledger import Ledger
    job_dir = Path(job_dir).resolve()
    chunk_id = uuid4().hex
    original = transport or requests.sessions.Session.request
    with Ledger(job_dir) as ledger:
        plan = ledger.plan
        verify_job_pins(plan, job_dir)
        evidence = validate_free_evidence(free_path, free_sha256, plan["account"])
        _profile_contract(plan["contract"])
        if type(max_ids) is not int or not 1 <= max_ids <= plan["chunk_max_ids"]:
            raise ValueError("Chunk ID cap exceeds the frozen policy")
        if not math.isfinite(deadline_seconds) or not 0 < deadline_seconds <= plan["chunk_deadline_seconds"]:
            raise ValueError("Invalid chunk deadline")
        frame, _ = load_dataset(plan["dataset_path"])
        slots = _selected_slots(plan, ledger.pending(), frame, max_ids)
        limits = RunLimits(max_requests=6 * max_ids, max_seconds=deadline_seconds,
                           max_output_tokens=max_ids * sum(CAPS.values()), max_cost_usd=0.08 * max_ids)
        result = {"chunk_id": chunk_id, "status": "RUNNING", "free_evidence": evidence,
                  "initial_counters": ledger.snapshot(), "selected_slots": [s["slot_key"] for s in slots]}
        if not slots:
            result["status"] = "NO_PENDING_SLOTS_FIT_CHUNK"
        else:
            if memory() < plan["memory_min_available_mib"]:
                raise ValueError("Available RAM below collection threshold")
            limits.reserve()
            guard = CollectionTransport(ledger, None, None, limits, original)
            with guard.installed():
                with requests.get("http://localhost:11434/api/tags", timeout=15) as response:
                    models = response.json().get("models", [])
            candidates = [m for m in models if m.get("name") == MODELS["local"]]
            if len(candidates) != 1 or candidates[0].get("digest") != plan["local_model_digest"]:
                raise ValueError("Local model digest drift")
            for slot in slots:
                limits.check()
                if memory() < plan["memory_min_available_mib"]:
                    raise ValueError("Available RAM below collection threshold")
                validate_free_evidence(free_path, free_sha256, plan["account"])
                attempt_id = ledger.begin_attempt(slot["slot_key"], chunk_id)
                guard = CollectionTransport(ledger, slot, attempt_id, limits, original)
                try:
                    client = client_factory(slot["tier"])
                    options = {"max_output_tokens": CAPS[slot["tier"]]}
                    if generation_fingerprint(client, options) != plan["contract"]["tiers"][slot["tier"]]["generation_config_sha256"]:
                        raise ValueError("Client fingerprint drift")
                    with guard.installed():
                        response = client.generate(solver_prompt(slot["item"]["question"], slot["item"]["answer_type"]),
                            system=SYSTEM_SOLVER, limits=limits, max_retries=0,
                            request_timeout_s=90 if slot["tier"] == "local" else 60, **options)
                    if response.error:
                        outcome = "rate_limited" if guard.status_code == 429 else "uncertain" if guard.generation_intent else "blocked"
                        ledger.finish_attempt(attempt_id, outcome, reason="http_" + str(guard.status_code) if guard.status_code else "client_or_transport_error",
                                              not_before=guard.cooldown)
                        result.update(status="STOPPED_" + outcome.upper())
                        break
                    if response.model != MODELS[slot["tier"]] or response.extra.get("usage_missing") or limits.snapshot()["stop_reason"]:
                        raise ValueError("Response model/usage/reservation mismatch")
                    payload = response.to_dict()
                    pred, correct = grade(response.text, slot["item"]["gold"], slot["item"]["answer_type"])
                    row = {**{k: slot["item"][k] for k in ("id", "source", "split", "answer_type", "gold")},
                           **payload, "pred": pred, "correct": correct, "ts": time.time(),
                           **{k: plan[k] for k in ("dataset_version", "dataset_sha256", "dataset_manifest_sha256")},
                           "generation_config_sha256": plan["contract"]["tiers"][slot["tier"]]["generation_config_sha256"],
                           "question_content_sha256": content_hash(slot["item"]), "run_id": chunk_id,
                           "collection_attempt_id": attempt_id, "grader_version": GRADER_VERSION}
                    ledger.finish_attempt(attempt_id, "complete", response=row)
                except BaseException:
                    ledger.finish_attempt(attempt_id, "uncertain" if guard.generation_intent else "blocked", reason="worker_exception")
                    result["status"] = "STOPPED_WORKER_EXCEPTION"
                    raise
            else:
                result["status"] = "CHUNK_COLLECTED_REVIEW_PENDING"
        result.update(final_counters=ledger.snapshot(), limits=limits.snapshot())
        write_new(job_dir / "chunks" / (chunk_id + ".json"), result)
        return result


def supervise_chunk(job_dir, free_path, free_sha256, *, max_ids=1, deadline_seconds=240,
                    popen=subprocess.Popen, clock=time.monotonic, sleeper=time.sleep,
                    memory=memory_available_mib):
    """The worker is killable even during a stalled transport; intents survive."""
    from src.next_run_launcher import terminate_and_reap
    if type(max_ids) is not int or not 1 <= max_ids <= 8 or not math.isfinite(deadline_seconds) or not 0 < deadline_seconds <= 1800:
        raise ValueError("Invalid supervisor chunk limits")
    session = uuid4().hex
    directory = Path(job_dir) / "sessions" / session
    directory.mkdir(parents=True, exist_ok=False)
    ticket = directory / "worker-ticket.json"
    write_new(ticket, {"parent_pid": os.getpid(), "job": str(Path(job_dir).resolve()),
                      "max_ids": max_ids, "deadline_seconds": deadline_seconds,
                      "free_path": str(Path(free_path).resolve()), "free_sha256": free_sha256})
    argv = [sys.executable, "-m", "scripts.collect_labels", "worker", "--job", str(Path(job_dir).resolve()),
            "--free-evidence", str(Path(free_path).resolve()), "--free-sha256", free_sha256,
            "--max-ids", str(max_ids), "--deadline-seconds", str(deadline_seconds),
            "--session-ticket", str(ticket.resolve())]
    start = clock()
    reason = None
    with (directory / "worker.log").open("x") as output:
        process = popen(argv, cwd=ROOT, stdout=output, stderr=subprocess.STDOUT)
        try:
            while process.poll() is None:
                if clock() - start >= deadline_seconds:
                    reason = "supervisor_deadline"
                    break
                if memory() < 3072:
                    reason = "supervisor_ram"
                    break
                sleeper(0.25)
        finally:
            if process.poll() is None:
                terminate_and_reap(process)
            else:
                process.wait()
    result = {"session": session, "returncode": process.returncode, "stop_reason": reason,
              "elapsed_s": clock() - start, "worker_reaped": True, "automatic_restart": False}
    # Reopening reconciles any kill-after-POST intent to UNCERTAIN, not pending.
    from src.collection_ledger import Ledger
    with Ledger(job_dir) as ledger:
        result["counters"] = ledger.snapshot()
    write_new(directory / "supervisor.json", result)
    return result


def consume_worker_ticket(path, job_dir, free_path, free_sha256, max_ids, deadline_seconds):
    """Internal CLI workers require a live supervising parent and one-use ticket.

    This coordinates the CLI; it is not a security boundary against local code.
    """
    if path is None:
        raise ValueError("Worker must be started by the process supervisor")
    path = Path(path).resolve()
    job_dir = Path(job_dir).resolve()
    if path.parent.parent != job_dir / "sessions" or path.name != "worker-ticket.json":
        raise ValueError("Worker ticket outside this job")
    expected = {"parent_pid": os.getppid(), "job": str(job_dir), "max_ids": max_ids,
                "deadline_seconds": deadline_seconds, "free_path": str(Path(free_path).resolve()),
                "free_sha256": free_sha256}
    if json.loads(path.read_text()) != expected:
        raise ValueError("Worker ticket differs from supervisor invocation")
    with path.with_name("worker-started").open("x") as stream:
        stream.write(str(os.getpid()))


def export_collection(job_dir):
    """Create an immutable source/label snapshot, including partial chunks.

    Responses are recovered from SQLite, so interruption during file export
    never requires another model call. Original raw files/ledgers are untouched.
    """
    from src.collection_ledger import Ledger
    with Ledger(job_dir) as ledger:
        plan = ledger.plan
        verify_job_pins(plan, job_dir)
        rows = ledger.responses()
        original_path = Path(plan["base_manifest_path"])
        manifest = json.loads(original_path.read_text())
        for source in manifest["sources"]:
            for key in ("path", "manual_review_ledger"):
                if source.get(key):
                    source[key] = str((original_path.parent / source[key]).resolve())
        grouped = {}
        for row in rows:
            grouped.setdefault((row["run_id"], row["tier"]), []).append(row)
        for (chunk_id, tier), part in grouped.items():
            path = Path(job_dir).resolve() / "exports" / chunk_id / (tier + ".jsonl")
            text = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n" for row in part)
            write_new(path, text)
            manifest["sources"].append({"source_id": "chunk-" + chunk_id + "-" + tier,
                "tier": tier, "ids": [row["id"] for row in part], "path": str(path), "sha256": digest(path)})
        directory = Path(job_dir).resolve() / "snapshots" / uuid4().hex
        directory.mkdir(parents=True, exist_ok=False)
        path = directory / "response-sources.json"
        write_new(path, manifest)
        frame, identity = load_dataset(plan["dataset_path"])
        labels, summary, findings = _collection_labels(frame, identity, path, plan['contract'],
            view=plan.get('splits') == ['val', 'test'])
        write_new(directory / "labels.jsonl", labels.to_json(orient="records", lines=True, force_ascii=False))
        write_new(directory / "summary.json", {"summary": summary, "findings": findings})
        result = {"snapshot": str(directory), "collected_new_responses": len(rows),
                  "assigned_rows": summary["assigned_rows"], "unknown_rows": summary["unknown_rows"],
                  "label_counts": summary["label_counts"], "findings": len(findings),
                  "label_sha256": digest(directory / "labels.jsonl"),
                  "manifest_sha256": digest(path), "counters": ledger.snapshot(),
                  "status": "LABELS_COMPLETE" if not summary["unknown_rows"] else "LABELS_INCOMPLETE"}
        write_new(directory / "snapshot.json", result)
        return result
