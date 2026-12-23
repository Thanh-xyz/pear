"""Local-only pass (plan step 1): grade held-out IDs with the pinned local model.

Why: `plans/cascade-collection-plan.md` §3 bước 1 says measure the label-0 rate with a
zero-API, zero-quota pass over the held-out job before paying for any cloud tier.
This driver never touches provider keys: it only talks to the local Ollama host, writes
one JSONL row per ID, and stops itself when RAM runs low.

Deliberately outside `runtime_pins`: no `src/` file is modified, the cascade job's
ledger is opened read-only, and no cascade slot is written.

Usage:
    .venv/bin/python scripts/local_only_pass.py --job-dir data/responses/resumable-labels-cascade-v1 \
        --out data/processed/audits/<ngày>/cascade-local-pass/local-labels.jsonl [--limit N] [--dry-run]
"""

from __future__ import annotations

import argparse
import fcntl
import gc
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import requests  # noqa: E402

from scripts.ram_guard import DEFAULT_THRESHOLD_MIB, RamGuard, read_mem_available_mib  # noqa: E402
from src.answer_extract import GRADER_VERSION, grade_detailed  # noqa: E402
from src.labeling import load_dataset  # noqa: E402
from src.llm_client import get_client  # noqa: E402
from src.prompts import SYSTEM_SOLVER, solver_prompt  # noqa: E402
from src.resumable_collection import CAPS  # noqa: E402

TIER = 'local'
GOOD_FINISH = {'STOP', 'EOS', 'COMPLETED'}
FLUSH_EVERY = 5


def pending_ids(ledger_path: Path, done: set[str]) -> list[str]:
    """IDs whose local slot is not `complete`, in plan order, skipping `done`."""
    con = sqlite3.connect(f'file:{ledger_path}?mode=ro', uri=True)
    try:
        rows = con.execute(
            "SELECT slot_key, position FROM slots "
            "WHERE slot_key LIKE '%/local' AND status IN ('pending', 'unknown_review') "
            "ORDER BY position").fetchall()
    finally:
        con.close()
    return [slot_key.rsplit('/', 1)[0] for slot_key, _ in rows if slot_key.rsplit('/', 1)[0] not in done]


def verify_local_digest(client, expected: str) -> str:
    """Fail closed unless exactly one local model tag matches the pinned digest."""
    url = f"{client.host}/api/tags"
    with requests.get(url, timeout=15) as raw:
        raw.raise_for_status()
        models = raw.json().get('models', [])
    matches = [m for m in models if m.get('name') == client.model]
    if len(matches) != 1:
        raise SystemExit(f"BLOCKED: expected one '{client.model}' tag in {url}, found {len(matches)}")
    digest = matches[0].get('digest')
    if digest != expected:
        raise SystemExit(f"BLOCKED: local digest drift for {client.model}: {digest} != {expected}")
    return digest


def score(item: dict, response: dict) -> tuple[dict | None, str]:
    """Mirror scripts/cascade_transport.py::_score so local rows stay comparable."""
    finish = str(response.get('finish_reason') or '').upper()
    if finish not in GOOD_FINISH:
        return None, 'unknown_finish_reason'
    text = response.get('text')
    if not isinstance(text, str) or not text.strip():
        return None, 'unknown_empty_output'
    result = grade_detailed(text, item['gold'], item['answer_type'])
    if result.get('correct') is None:
        return result, 'unknown_grade'
    return result, 'complete'


def read_done(path: Path) -> set[str]:
    if not path.is_file():
        return set()
    done = set()
    for line in path.read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue  # torn final line from a killed run
        if row.get('id'):
            done.add(row['id'])
    return done


def single_instance(lock_path: Path):
    """One writer only: a second driver would double Ollama load and risk OOM."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    handle = lock_path.open('w')
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit(f"BLOCKED: another local-only pass holds {lock_path}")
    handle.write(str(os.getpid()))
    handle.flush()
    return handle


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Local-only grading pass (Ollama, no API keys)')
    parser.add_argument('--job-dir', required=True)
    parser.add_argument('--out', required=True, help='JSONL artifact, appended and resumable')
    parser.add_argument('--limit', type=int, default=0, help='cap IDs this run (0 = all pending)')
    parser.add_argument('--ram-mib', type=int, default=DEFAULT_THRESHOLD_MIB,
                        help=f'stop when MemAvailable drops below this (default {DEFAULT_THRESHOLD_MIB})')
    parser.add_argument('--request-timeout', type=float, default=120.0)
    parser.add_argument('--dry-run', action='store_true', help='list IDs only, call nothing')
    args = parser.parse_args(argv)

    job = Path(args.job_dir).resolve()
    plan = json.loads((job / 'plan.json').read_text())
    if plan.get('collection_mode') != 'cascade':
        raise SystemExit(f"BLOCKED: {job} is not a cascade job (collection_mode={plan.get('collection_mode')!r})")

    frame, identity = load_dataset(plan['dataset_path'])
    if identity['dataset_sha256'] != plan['dataset_sha256']:
        raise SystemExit('BLOCKED: dataset drift against plan.json')

    out = Path(args.out).resolve()
    done = read_done(out)
    ids = pending_ids(job / 'ledger.sqlite', done)
    if args.limit:
        ids = ids[:args.limit]
    if args.dry_run:
        print(json.dumps({'dry_run': True, 'pending': len(ids), 'already_done': len(done),
                          'sample': ids[:5], 'out': str(out)}, ensure_ascii=False, indent=2))
        return 0
    if not ids:
        print(json.dumps({'done': True, 'already_done': len(done), 'reason': 'no pending local slots'}))
        return 0

    client = get_client(TIER)
    if client.model != plan['contract']['tiers'][TIER]['model']:
        raise SystemExit(f"BLOCKED: client model {client.model!r} != plan tier model")
    digest = verify_local_digest(client, plan['local_model_digest'])
    items = frame.set_index('id', drop=False, verify_integrity=True).to_dict('index')

    out.parent.mkdir(parents=True, exist_ok=True)
    lock = single_instance(out.with_suffix('.lock'))
    low_ram = RamGuard(on_breach=lambda: None, threshold_mib=args.ram_mib)
    stats = {'complete': 0, 'unknown_review': 0, 'errors': 0, 'correct': 0}
    started = time.time()

    try:
        with low_ram:
            with out.open('a', encoding='utf-8') as sink:
                for index, identifier in enumerate(ids, start=1):
                    if low_ram.breached.is_set():
                        print(json.dumps({'halted': 'ram_below_threshold',
                                          'available_mib': read_mem_available_mib(),
                                          'threshold_mib': args.ram_mib}), flush=True)
                        break
                    item = items[identifier]
                    row = {'id': identifier, 'split': item['split'], 'source': item['source'],
                           'answer_type': item['answer_type'], 'gold': item['gold'],
                           'tier': TIER, 'model': client.model, 'local_model_digest': digest,
                           'dataset_sha256': plan['dataset_sha256'], 'grader_version': GRADER_VERSION,
                           'ts': time.time()}
                    try:
                        response = client.generate(solver_prompt(item['question'], item['answer_type']),
                                                   system=SYSTEM_SOLVER, limits=None, max_retries=0,
                                                   request_timeout_s=args.request_timeout,
                                                   max_output_tokens=CAPS[TIER])
                        body = response.to_dict()
                        graded, status = score(item, body)
                        row.update({'finish_reason': body.get('finish_reason'),
                                    'input_tokens': body.get('input_tokens'),
                                    'output_tokens': body.get('output_tokens'),
                                    'latency_s': body.get('latency_s'), 'text': body.get('text')})
                        if graded is not None:
                            row.update({'pred': graded.get('pred'), 'correct': graded.get('correct'),
                                        'reason': graded.get('reason')})
                        row['status'] = status
                        if status == 'complete':
                            stats['complete'] += 1
                            stats['correct'] += int(bool(row.get('correct')))
                            row['label_local'] = 0 if row.get('correct') else 1
                        else:
                            stats['unknown_review'] += 1
                            row['label_local'] = None
                    except Exception as error:  # one bad ID must not kill a long pass
                        stats['errors'] += 1
                        row.update({'status': 'error', 'label_local': None,
                                    'error': f'{type(error).__name__}: {error}'[:300]})
                    sink.write(json.dumps(row, ensure_ascii=False) + '\n')
                    if index % FLUSH_EVERY == 0:
                        sink.flush()
                        os.fsync(sink.fileno())
                        gc.collect()
                    if index % 25 == 0:
                        elapsed = time.time() - started
                        print(json.dumps({'processed': index, 'of': len(ids), 'stats': stats,
                                          'ids_per_min': round(index / max(elapsed, 1e-9) * 60, 1),
                                          'available_mib': read_mem_available_mib()}), flush=True)
                sink.flush()
                os.fsync(sink.fileno())
    finally:
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()

    graded_total = stats['complete'] + stats['unknown_review'] + stats['errors']
    summary = {'processed': graded_total, 'stats': stats,
               'seconds': round(time.time() - started, 1), 'out': str(out),
               'label0_rate': (round(stats['correct'] / stats['complete'], 4) if stats['complete'] else None)}
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    print('Hint: free the 2.7 GiB residency with `ollama stop qwen2.5:3b` when finished.', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
