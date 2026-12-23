"""Train-only trace pilot, NOT a benchmark. Offline unless explicitly confirmed.

Live gold input MUST be a separately prepared train-only normalized JSONL export
(id, split='train', question, gold, answer_type). Never pass the mixed dataset.
Reservations persist before HTTP admission, including catalog calls and failures.
Unknown prices fail closed; USD limits bound modeled list-price reservations,
not provider invoices. Resume uses the same directory and cumulative limits.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.answer_extract import GRADER_VERSION, grade
from src.chains.chain import run_chain
from src.run_limits import RunLimits

DIAGNOSTIC = ROOT / 'data/processed/audits/2026-12-23/kaggle-bundle-v2/train_labels_diagnostic.jsonl'
CONFIG = ROOT / 'configs/models.yaml'
CONFIGS = ('C0', 'C1', 'C2')
SEED = 42


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dump(path, value):
    temporary = path.with_suffix(path.suffix + '.tmp')
    with temporary.open('w', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def load_hard(path):
    rows = [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
    if any(row.get('split', 'train') != 'train' for row in rows):
        raise ValueError('Diagnostic must contain train only')
    if len({r['id'] for r in rows}) != len(rows):
        raise ValueError('Duplicate diagnostic id')
    hard = sorted((r for r in rows if r.get('correct_flash') is False), key=lambda r: r['id'])
    if len(hard) != 20:
        raise ValueError('Exactly 20 hard train ids required')
    if any(not isinstance(r['id'], str) or not isinstance(r['question'], str)
           or not r['question'].strip() or r['label'] not in (0, 1, 2, 3) for r in hard):
        raise ValueError('Invalid diagnostic schema')
    return hard


def load_gold(path, hard):
    # A separate train-only export is intentional: no mixed val/test source is opened.
    if Path(path).resolve() == (ROOT / 'data/processed/dataset.jsonl').resolve():
        raise ValueError('Mixed canonical dataset forbidden; supply train-only export')
    wanted = {r['id']: r for r in hard}
    found = {}
    with Path(path).open(encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line)
            if row.get('split') != 'train':
                raise ValueError('Gold export must be train-only with explicit split')
            if row['id'] not in wanted:
                continue
            if row['id'] in found or row['question'] != wanted[row['id']]['question']:
                raise ValueError('Gold duplicate or question mismatch')
            if not isinstance(row.get('gold'), str) or not row['gold'].strip():
                raise ValueError('Gold must be a nonempty string')
            if row.get('answer_type') not in ('number', 'expr', 'mcq'):
                raise ValueError('Unsupported answer type')
            found[row['id']] = row
    if set(found) != set(wanted):
        raise ValueError('Missing train gold ids')
    return found


def redact(value):
    """Sanitize every persisted response field, never persist raw exceptions."""
    if isinstance(value, str):
        for name, secret in os.environ.items():
            if secret and any(tag in name.upper() for tag in ('KEY', 'TOKEN', 'SECRET', 'PASSWORD')):
                value = value.replace(secret, '[redacted]')
        return value
    if isinstance(value, list):
        return [redact(v) for v in value]
    if isinstance(value, dict):
        return {redact(k): redact(v) for k, v in value.items()}
    return value


def summarize(records):
    def mean(values):
        return sum(values) / len(values) if values else None

    def quantile(values, p):
        if not values:
            return None
        values = sorted(values)
        position = (len(values) - 1) * p
        low, high = math.floor(position), math.ceil(position)
        return values[low] + (values[high] - values[low]) * (position - low)

    result = []
    for config in CONFIGS:
        rows = [r for r in records if r['config'] == config]
        graded = [r for r in rows if r.get('correct') is not None]
        latencies = [r['wall_latency_s'] for r in rows if r.get('wall_latency_s') is not None]
        label3 = [r for r in rows if r['label'] == 3]
        result.append(dict(config=config, attempted=len(rows), graded=len(graded),
                           accuracy=mean([r['correct'] for r in graded]),
                           cost_per_question_usd=(mean([r['cost_usd'] for r in rows])
                               if rows and all(r.get('cost_usd') is not None for r in rows) else None),
                           latency_p50_s=quantile(latencies, .5), latency_p95_s=quantile(latencies, .95),
                           mean_verify_rounds=mean([r['verify_loops'] for r in rows
                                                   if r.get('verify_loops') is not None]),
                           label3_attempted=len(label3),
                           label3_rescued=sum(r.get('correct') is True for r in label3),
                           label3_ungraded=sum(r.get('correct') is None for r in label3)))
    return result


class DurableLimits(RunLimits):
    def __init__(self, path, **kwargs):
        super().__init__(**kwargs)
        self.path = path
        if path.exists():
            old = json.loads(path.read_text())
            # Validate before restoring anything; malformed accounting must not
            # reset the run to a fresh admission budget.
            for key in ('max_requests', 'max_seconds', 'max_output_tokens', 'max_cost_usd'):
                if type(old.get(key)) not in (int, float) or old[key] != getattr(self, key):
                    raise ValueError('Resume budget limits mismatch')
            for key in ('requests', 'output_tokens_reserved', 'unknown_usage_attempts'):
                if type(old.get(key)) is not int or old[key] < 0:
                    raise ValueError('Invalid resume budget counter')
            for key in ('cost_reserved_usd', 'known_cost_usd'):
                if type(old.get(key)) not in (int, float) or not math.isfinite(old[key]) or old[key] < 0:
                    raise ValueError('Invalid resume budget cost')
            if ('stop_reason' not in old or
                    (old['stop_reason'] is not None and
                     (not isinstance(old['stop_reason'], str) or not old['stop_reason']))):
                raise ValueError('Invalid resume stop state')
            if (old['requests'] > self.max_requests or
                    old['output_tokens_reserved'] > self.max_output_tokens or
                    old['cost_reserved_usd'] > self.max_cost_usd + 1e-12 or
                    old['unknown_usage_attempts'] > old['requests'] or
                    (old['requests'] == 0 and any(old[key] != 0 for key in
                        ('output_tokens_reserved', 'cost_reserved_usd', 'known_cost_usd'))) or
                    (old['known_cost_usd'] > old['cost_reserved_usd'] + 1e-12
                     and old['stop_reason'] is None)):
                raise ValueError('Inconsistent resume budget counters')
            for key in ('requests', 'output_tokens_reserved', 'cost_reserved_usd',
                        'known_cost_usd', 'unknown_usage_attempts', 'stop_reason'):
                setattr(self, key, old[key])

    def reserve(self, **kwargs):
        try:
            super().reserve(**kwargs)
        finally:
            # Also preserve a stop caused by rejected admission.
            dump(self.path, self.snapshot())

    def record(self, *args, **kwargs):
        super().record(*args, **kwargs)
        dump(self.path, self.snapshot())


def execute_pilot(args, *, client_factory=None):
    random.seed(SEED)
    hard = load_hard(args.diagnostic)
    import yaml
    profile = yaml.safe_load(CONFIG.read_text())
    model = profile['tiers'][args.solve_tier]
    plan = dict(pilot_only=True, split='train', seed=SEED, ids=[r['id'] for r in hard],
                configs=list(CONFIGS), solve_tier=args.solve_tier, model=model['model'],
                provider=model['provider'], max_calls=args.max_calls, max_usd=args.max_usd,
                max_generation_calls=20 * (2 + 3 + 2 * args.max_verify_retries),
                diagnostic_sha256=digest(args.diagnostic), config_sha256=digest(CONFIG),
                grader=GRADER_VERSION)
    if not args.confirm_live_train:
        return dict(mode='dry-run', **plan)
    if not args.train_gold:
        raise ValueError('Live requires --train-gold train-only normalized export')
    gold = load_gold(args.train_gold, hard)
    # Restrict live transport to reviewed configured Groq models; no env profile overrides.
    if os.getenv('NLP_MODELS_CONFIG'):
        raise ValueError('Alternate model profiles forbidden')
    if model['provider'] != 'groq':
        raise ValueError('Only configured Groq transport reviewed for this pilot')
    if any(v is None or not math.isfinite(v) or v < 0 for v in (args.price_in, args.price_out)) or not args.price_source:
        raise ValueError('Verified explicit prices and --price-source required; unknown fails closed')
    plan.update(gold_sha256=digest(args.train_gold), price_in=args.price_in,
                price_out=args.price_out, price_source=args.price_source,
                max_verify_retries=args.max_verify_retries,
                engine_sha256=digest(ROOT / 'src/chains/chain.py'),
                client_sha256=digest(ROOT / 'src/llm_client.py'),
                grader_sha256=digest(ROOT / 'src/answer_extract.py'),
                prompt_hashes={p.name: digest(p) for p in sorted((ROOT / 'src/chains/prompts').glob('*.txt'))})
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    with (output / '.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        manifest = output / 'manifest.json'
        budget_path = output / 'budget.json'
        records_path = output / 'records.jsonl'
        inflight_path = output / 'inflight.json'
        # Any prior run artifact requires BOTH identity and accounting. Never
        # interpret lost accounting as an unused budget, even if no records
        # were committed (a request may have been in flight).
        existing_run = any(path.exists() for path in
                           (manifest, budget_path, records_path, inflight_path,
                            output / 'summary.json'))
        if existing_run and not (manifest.is_file() and budget_path.is_file()):
            raise ValueError('Incomplete checkpoint: manifest and budget required')
        if manifest.exists() and json.loads(manifest.read_text()) != plan:
            raise ValueError('Resume input/config/budget mismatch')
        limits = DurableLimits(budget_path, max_requests=args.max_calls,
                               max_seconds=3600, max_output_tokens=args.max_calls * model['max_output_tokens'],
                               max_cost_usd=args.max_usd)
        if not existing_run:
            # Initialize accounting before publishing identity, before any
            # client can be created. A crash between these writes fails closed.
            dump(budget_path, limits.snapshot())
            dump(manifest, plan)
        records = [json.loads(line) for line in records_path.read_text().splitlines()] if records_path.exists() else []
        done = {(r['id'], r['config']) for r in records}
        if len(done) != len(records) or any(i not in plan['ids'] or c not in CONFIGS for i, c in done):
            raise ValueError('Invalid checkpoint records')
        inflight = json.loads(inflight_path.read_text()) if inflight_path.exists() else None
        clients = {}

        def factory(tier):
            if tier not in clients:
                if client_factory is None:
                    from src.llm_client import get_client
                    client = get_client(tier)
                else:
                    client = client_factory(tier)
                client.cfg = dict(client.cfg, price_in=args.price_in, price_out=args.price_out)
                clients[tier] = client
            client = clients[tier]

            class Bounded:
                def generate(self, prompt):
                    limits.check()
                    return client.generate(prompt, limits=limits, max_retries=0,
                                           max_output_tokens=model['max_output_tokens'])
            return Bounded()

        def append(record):
            record = redact(record)
            with records_path.open('a', encoding='utf-8') as stream:
                stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + '\n')
                stream.flush()
                os.fsync(stream.fileno())
            records.append(record)
            done.add((record['id'], record['config']))

        # An interrupted chain is never automatically reissued (unknown billed usage).
        if inflight and (inflight['id'], inflight['config']) not in done:
            append(dict(**inflight, error='interrupted_unknown', correct=None, cost_usd=None))
        for row in hard:
            for config in CONFIGS:
                if (row['id'], config) in done:
                    continue
                if limits.requests >= args.max_calls or limits.cost_reserved_usd >= args.max_usd or limits.stop_reason:
                    break
                record = dict(id=row['id'], config=config, split='train', label=row['label'],
                              seed=SEED, input_sha256=plan['diagnostic_sha256'], grader=GRADER_VERSION)
                dump(inflight_path, record)
                started = time.perf_counter()
                try:
                    result = run_chain(row['question'], config=config, solve_tier=args.solve_tier,
                                       max_verify_retries=args.max_verify_retries, client_factory=factory)
                    record.update(result.to_dict())
                    record['error'] = 'step_error' if any(t.error for t in result.traces) else None
                    pred, correct = grade(result.final_text or '', gold[row['id']]['gold'], gold[row['id']]['answer_type']) if not record['error'] else (None, None)
                    record.update(answer=pred, correct=correct)
                except Exception:
                    record.update(error='execution_error', correct=None, cost_usd=None)
                record['wall_latency_s'] = time.perf_counter() - started
                append(record)
                inflight_path.unlink(missing_ok=True)
        summary = dict(pilot_only=True, summary=summarize(records), budget=limits.snapshot(),
                       cost_basis='modeled public-list estimate, not invoice; null means unknown')
        dump(output / 'summary.json', summary)
        return summary


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--diagnostic', type=Path, default=DIAGNOSTIC)
    p.add_argument('--train-gold', type=Path)
    p.add_argument('--output', type=Path, default=ROOT / 'data/processed/audits/2026-12-23/live-chain-pilot')
    p.add_argument('--confirm-live-train', action='store_true')
    p.add_argument('--solve-tier', choices=('flash', 'pro'), default='flash')
    p.add_argument('--max-calls', type=int, default=10)
    p.add_argument('--max-usd', type=float, default=.10)
    p.add_argument('--max-verify-retries', type=int, default=1)
    p.add_argument('--price-in', type=float)
    p.add_argument('--price-out', type=float)
    p.add_argument('--price-source')
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.max_calls < 1 or not math.isfinite(args.max_usd) or args.max_usd <= 0 or args.max_verify_retries < 0:
            raise ValueError('Invalid limits')
        print(json.dumps(execute_pilot(args), ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except Exception:
        # No exception body or user-controlled paths: may contain credentials.
        print('Pilot stopped safely; verify train-only inputs, resume manifest and limits.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
