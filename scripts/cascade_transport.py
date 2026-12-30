"""Single-worker cascade adapters. Build one generator per locked chunk."""
from __future__ import annotations

import hashlib

import time

import requests

from scripts.ram_guard import above_threshold
from scripts.run_models import generation_fingerprint
from src import resumable_collection as collection
from src.answer_extract import GRADER_VERSION, grade_detailed
from src.collection_ledger import LedgerBlocked
from src.data_adapters import content_hash
from src.labeling import load_dataset
from src.llm_client import get_client
from src.prompts import SYSTEM_SOLVER, solver_prompt
from src.run_limits import RunLimits


class CascadeRateLimited(LedgerBlocked):
    """Driver must propagate without finishing this attempt a second time."""

    attempt_finished = True


def _items(plan):
    frame, identity = load_dataset(plan['dataset_path'])
    if identity['dataset_sha256'] != plan['dataset_sha256']:
        raise LedgerBlocked('cascade_dataset_drift')
    return frame.set_index('id', drop=False, verify_integrity=True).to_dict('index')


def _score(item, response):
    # Match src.labeling for newly generated responses and persisted rows alike.
    if str(response.get('finish_reason', '')).upper() not in {'STOP', 'EOS', 'COMPLETED'}:
        return None, None
    text = response.get('text')
    if not isinstance(text, str) or not text.strip():
        return None, None
    result = grade_detailed(text, item['gold'], item['answer_type'])
    return result['pred'], result['correct']


def make_grade(plan, manual=None):
    """`manual`: optional {slot_key: {value, response_text_sha256}} of hash-bound human grades.

    It only fills in where the strict grader returns None, and only when the stored
    response text still hashes to the reviewed text.
    """
    items = _items(plan)

    def grade(response) -> bool | None:
        if not isinstance(response, dict) or response.get('error'):
            return None
        identifier = response.get('id')
        if not isinstance(identifier, str) or identifier not in items:
            return None
        strict = _score(items[identifier], response)[1]
        if strict is not None or not manual:
            return strict
        entry = manual.get(f"{identifier}/{response.get('tier')}")
        text = response.get('text')
        if (entry and type(entry.get('value')) is bool and isinstance(text, str)
                and hashlib.sha256(text.encode()).hexdigest() == entry.get('response_text_sha256')):
            return entry['value']
        return None

    return grade


def make_generate(ledger, plan, proof_path, proof_sha, *, ram_guard=None, cooldown_sleep=None):
    """Use inside the ledger lock. No provider retry within an attempt."""
    if ledger.plan != plan or plan.get('collection_mode') != 'cascade':
        raise LedgerBlocked('cascade_plan_required')
    collection.verify_job_pins(plan, ledger.job_dir)
    collection._profile_contract(plan['contract'])
    items = _items(plan)
    owner = ledger
    sleep = cooldown_sleep if cooldown_sleep is not None else time.sleep
    limits = RunLimits(max_requests=plan['chunk_max_http'], max_seconds=plan['chunk_deadline_seconds'],
                       max_output_tokens=plan['chunk_max_output_tokens'],
                       max_cost_usd=float(plan['chunk_modeled_cost_usd']))
    original = requests.sessions.Session.request
    local_verified = False

    def check_ram():
        if ((ram_guard is not None and ram_guard.breached.is_set())
                or not above_threshold(threshold_mib=plan['memory_min_available_mib'])):
            raise LedgerBlocked('cascade_low_ram')

    def checked_request(*args, **kwargs):
        check_ram()
        return original(*args, **kwargs)

    def generate(ledger, attempt, identifier, tier):
        nonlocal local_verified
        check_ram()
        limits.check()
        if ledger is not owner or tier not in collection.CAPS or identifier not in plan['ordered_ids']:
            raise LedgerBlocked('cascade_slot_mismatch')
        record = ledger.db.execute(
            "SELECT chunk_id FROM attempts WHERE attempt_id=? AND slot_key=? AND state='started'",
            (attempt, f'{identifier}/{tier}')).fetchone()
        if record is None:
            raise LedgerBlocked('cascade_attempt_mismatch')
        collection.validate_free_evidence(proof_path, proof_sha, plan['account'])
        item = items[identifier]
        contract = plan['contract']['tiers'][tier]
        client = get_client(tier)
        options = {'max_output_tokens': collection.CAPS[tier]}
        fingerprint = generation_fingerprint(client, options)
        if (client.model != contract['model'] or client.model != collection.MODELS[tier]
                or fingerprint != contract['generation_config_sha256']):
            raise LedgerBlocked('cascade_client_drift')
        if tier == 'local' and not local_verified:
            limits.reserve()
            tags = collection.CollectionTransport(ledger, None, None, limits, checked_request)
            with tags.installed(), requests.get('http://localhost:11434/api/tags', timeout=15) as raw:
                matches = [m for m in raw.json()['models'] if m.get('name') == client.model]
            if len(matches) != 1 or matches[0].get('digest') != plan['local_model_digest']:
                raise LedgerBlocked('cascade_local_digest_drift')
            local_verified = True

        guard = collection.CollectionTransport(ledger, dict(tier=tier, item=item), attempt,
                                               limits, checked_request, clock=time.time, sleeper=sleep)
        try:
            with guard.installed():
                response = client.generate(solver_prompt(item['question'], item['answer_type']),
                                           system=SYSTEM_SOLVER, limits=limits, max_retries=0,
                                           request_timeout_s=90 if tier == 'local' else 60, **options)
        except requests.HTTPError:
            if guard.status_code != 429:
                raise
        if guard.status_code == 429:
            # CollectionTransport.send computes cooldown with retry_after_epoch.
            # Persist it before sleep so an interrupted worker cannot retry early.
            ledger.finish_attempt(attempt, 'rate_limited', reason='http_429', not_before=guard.cooldown)
            deadline = max(guard.cooldown or 0, ledger.snapshot().get('not_before_epoch') or 0)
            remaining = deadline - time.time()
            if remaining > 0:
                sleep(remaining)
            raise CascadeRateLimited('cascade_http_429')
        if (not guard.generation_intent or guard.status_code != 200 or response.error
                or response.tier != tier or response.model != client.model
                or response.extra.get('usage_missing') or limits.snapshot()['stop_reason']):
            raise LedgerBlocked('cascade_generation_failed')
        row = response.to_dict()
        pred, correct = _score(item, row)
        return {**row, **{k: item[k] for k in ('id', 'source', 'split', 'answer_type', 'gold')},
                **{k: plan[k] for k in ('dataset_version', 'dataset_sha256', 'dataset_manifest_sha256')},
                'pred': pred, 'correct': correct, 'ts': time.time(), 'run_id': record[0],
                'collection_attempt_id': attempt, 'generation_config_sha256': fingerprint,
                'question_content_sha256': content_hash(item), 'grader_version': GRADER_VERSION}

    return generate
