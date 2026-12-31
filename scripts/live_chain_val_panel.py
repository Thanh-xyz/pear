"""Dry-run-first, resumable runner for the pinned AP9403 validation panel."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.answer_extract import GRADER_VERSION, grade
from src.chains.chain import run_chain
from src.run_limits import RunLimits
from scripts.plan_chain_val_calls import MANIFEST_SHA256, PACKET, load_panel, validate_rows

CONFIG = ROOT / 'configs/models.yaml'
CONFIGS = ('C0', 'C1', 'C2', 'C2-mix')
DEFAULT_PANEL = PACKET
TRACE_TEXT_LIMIT = 1000


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dump(path, value):
    tmp = path.with_suffix(path.suffix + '.tmp')
    with tmp.open('w', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False, allow_nan=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)


def compact_traces(traces):
    """Keep step-level diagnostics bounded and JSON-safe in each record."""
    result = []
    for trace in traces or []:
        if not isinstance(trace, dict):
            continue
        parsed = trace.get('parsed_json')
        result.append({
            'step': trace.get('step'),
            'tier': trace.get('tier'),
            'verdict': parsed.get('hop_le') if isinstance(parsed, dict) else None,
            'parsed_json': parsed,
            'error': trace.get('error'),
            'text': (trace.get('text') or '')[:TRACE_TEXT_LIMIT],
        })
    return result


def exception_trace(config, solve_tier, exc):
    """Record safe context when the chain runner fails before returning traces."""
    step = {'C0': 'solve_zero_shot', 'C1': 'solve_cot'}.get(config, 'chain_runner')
    tier = solve_tier
    return {'step': step, 'tier': tier, 'config': config,
            'verdict': None, 'parsed_json': None,
            # Do not persist exception messages or response bodies; they may contain secrets.
            'error': f'{step}_exception_{type(exc).__name__}', 'text': ''}


class DurableLimits(RunLimits):
    """Persist counters at each reservation/usage update; never reset on resume."""
    def __init__(self, path, **kwargs):
        super().__init__(**kwargs)
        self.path = path
        if path.exists():
            old = json.loads(path.read_text())
            for key in ('max_requests', 'max_seconds', 'max_output_tokens', 'max_cost_usd'):
                if type(old.get(key)) not in (int, float) or old[key] != getattr(self, key):
                    raise ValueError('Resume budget limits mismatch')
            for key in ('requests', 'output_tokens_reserved', 'unknown_usage_attempts'):
                if type(old.get(key)) is not int or old[key] < 0:
                    raise ValueError('Invalid resume budget counter')
            for key in ('cost_reserved_usd', 'known_cost_usd'):
                if type(old.get(key)) not in (int, float) or not math.isfinite(old[key]) or old[key] < 0:
                    raise ValueError('Invalid resume budget cost')
            if (old['requests'] > self.max_requests or old['cost_reserved_usd'] > self.max_cost_usd + 1e-12
                    or old['unknown_usage_attempts'] > old['requests']):
                raise ValueError('Inconsistent resume budget counters')
            for key in ('requests', 'output_tokens_reserved', 'cost_reserved_usd', 'known_cost_usd',
                        'unknown_usage_attempts', 'stop_reason'):
                setattr(self, key, old[key])
            # A deadline is per process invocation, so a resume starts a fresh window.
            if self.stop_reason == 'deadline':
                self.stop_reason = None

    def reserve(self, **kwargs):
        try:
            super().reserve(**kwargs)
        finally:
            dump(self.path, self.snapshot())

    def record(self, *args, **kwargs):
        super().record(*args, **kwargs)
        dump(self.path, self.snapshot())


def limit_hit(limits):
    return bool(limits.stop_reason) or limits.remaining_seconds() <= 0


def load_rows(path):
    # The authenticated manifest/panel loader checks exact bytes and val-only rows.
    if Path(path).resolve() != (PACKET / 'questions.jsonl').resolve():
        raise ValueError('Only the pinned questions.jsonl is accepted')
    panel_dir = PACKET.resolve()
    pinned = load_panel(panel_dir)
    rows = [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]
    validate_rows(rows)
    if pinned['manifest_sha256'] != MANIFEST_SHA256 or len(rows) != 22:
        raise ValueError('Pinned val panel mismatch')
    required = {'id', 'split', 'gold', 'label', 'question'}
    if any(not required.issubset(row) or not isinstance(row['gold'], str) or not row['gold'].strip()
           or not isinstance(row['question'], str) or not row['question'].strip() for row in rows):
        raise ValueError('Invalid val row schema')
    return rows


def load_profile(path=CONFIG):
    import yaml
    profile = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
    if not isinstance(profile, dict) or not isinstance(profile.get('tiers'), dict):
        raise ValueError('Invalid model configuration')
    return profile


def build_plan(args, rows, profile):
    solve = profile['tiers'][args.solve_tier]
    if solve.get('provider') != 'groq':
        raise ValueError('Only configured Groq solve model is allowed')
    models = {name: solve['model'] for name in ('C0', 'C1', 'C2')}
    mix_aux = profile['tiers']['flash']
    if mix_aux.get('provider') != 'groq':
        raise ValueError('Only configured Groq auxiliary model is allowed')
    models['C2-mix'] = {'solve': solve['model'], 'analyze_verify': mix_aux['model']}
    # Conservative per logical model generation upper bound (C2 uses at most 1 analyze + 2*(1+verify)).
    per_question = {'C0': 1, 'C1': 1, 'C2': 5, 'C2-mix': 5}
    maximum = sum(per_question.values()) * len(rows)
    return {'mode': 'live-val-panel', 'split': 'val', 'manifest_sha256': MANIFEST_SHA256,
            'questions_sha256': digest(args.panel), 'ids': [r['id'] for r in rows],
            'configs': list(CONFIGS), 'models': models, 'solve_tier': args.solve_tier,
            'max_usd': args.max_usd,
            'max_generation_calls': maximum, 'max_calls': args.max_calls or maximum,
            'grader': GRADER_VERSION}


def execute_panel(args, *, client_factory=None, chain_runner=run_chain):
    rows = load_rows(args.panel)
    profile = load_profile()
    plan = build_plan(args, rows, profile)
    if not args.confirm_live_val:
        return {**plan, 'mode': 'dry-run'}
    if args.max_calls is None:
        raise ValueError('--max-calls required for live val')
    if os.getenv('NLP_MODELS_CONFIG'):
        raise ValueError('Alternate model profiles forbidden')
    if any(v is None or not math.isfinite(v) or v < 0 for v in (args.price_in, args.price_out)) or not args.price_source:
        raise ValueError('Explicit verified prices and --price-source required; unknown fails closed')
    if args.max_calls is None or args.max_usd is None or args.max_calls < 1 or not math.isfinite(args.max_usd) or args.max_usd <= 0:
        raise ValueError('Positive --max-calls and --max-usd required')
    plan.update(price_in=args.price_in, price_out=args.price_out, price_source=args.price_source,
                config_sha256=digest(CONFIG), chain_sha256=digest(ROOT / 'src/chains/chain.py'))
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    with (output / '.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        manifest_path, budget_path = output / 'manifest.json', output / 'budget.json'
        records_path, inflight_path = output / 'records.jsonl', output / 'inflight.json'
        existing = any(p.exists() for p in (manifest_path, budget_path, records_path, inflight_path))
        if existing and not (manifest_path.is_file() and budget_path.is_file()):
            raise ValueError('Incomplete checkpoint; refusing resume')
        if manifest_path.exists() and json.loads(manifest_path.read_text()) != plan:
            raise ValueError('Resume input/config/limits mismatch')
        max_output = args.max_calls * max(profile['tiers'][t]['max_output_tokens'] for t in ('flash', args.solve_tier))
        limits = DurableLimits(budget_path, max_requests=args.max_calls, max_seconds=3600,
                               max_output_tokens=max_output, max_cost_usd=args.max_usd)
        if not existing:
            dump(budget_path, limits.snapshot())
            dump(manifest_path, plan)
        records = [json.loads(x) for x in records_path.read_text().splitlines() if x.strip()] if records_path.exists() else []
        done = {(r['config'], r['id']) for r in records if r.get('status') in ('completed', 'error', 'timeout')}
        if len(done) != sum(r.get('status') in ('completed', 'error', 'timeout') for r in records):
            raise ValueError('Duplicate or invalid checkpoint key')
        if any((r['config'], r['id']) not in {(c, row['id']) for c in CONFIGS for row in rows} for r in records):
            raise ValueError('Checkpoint outside pinned panel')
        if inflight_path.exists():
            old = json.loads(inflight_path.read_text())
            if (old['config'], old['id']) not in done:
                records.append({**old, 'status': 'timeout', 'error': 'interrupted_unknown', 'correct': None,
                                'answer': None, 'cost_usd': None})
                with records_path.open('a', encoding='utf-8') as f:
                    f.write(json.dumps(records[-1], ensure_ascii=False, allow_nan=False) + '\n'); f.flush(); os.fsync(f.fileno())
                done.add((old['config'], old['id']))
                inflight_path.unlink()
        clients = {}
        def factory(tier):
            if tier not in clients:
                if client_factory:
                    client = client_factory(tier)
                else:
                    from src.llm_client import GroqClient
                    client = GroqClient(tier)
                if getattr(client, 'provider', 'groq') != 'groq':
                    raise ValueError('Only Groq transport is permitted')
                client.cfg = dict(client.cfg, price_in=args.price_in, price_out=args.price_out)
                clients[tier] = client
            client = clients[tier]
            class Bounded:
                def generate(self, prompt):
                    return client.generate(prompt, limits=limits, max_retries=0,
                                           max_output_tokens=profile['tiers'][tier]['max_output_tokens'])
            return Bounded()
        for row in rows:
            for config in CONFIGS:
                key = (config, row['id'])
                if key in done:
                    continue
                if limit_hit(limits):
                    break
                record = {'config': config, 'id': row['id'], 'split': 'val', 'label': row['label'],
                          'model': plan['models'][config], 'solve_tier': args.solve_tier,
                          'grader': GRADER_VERSION, 'answer': None, 'correct': None, 'traces': []}
                dump(inflight_path, record)
                started = time.perf_counter()
                try:
                    result = chain_runner(row['question'], config=config, solve_tier=args.solve_tier,
                                          aux_tier='flash', max_verify_retries=1, client_factory=factory)
                    result_dict = result.to_dict()
                    traces = result_dict.get('traces') or []
                    record['traces'] = compact_traces(traces)
                    failed = any(t.get('error') for t in traces)
                    answer, correct = (None, None)
                    if not failed and result_dict.get('final_text'):
                        answer, correct = grade(result_dict['final_text'], row['gold'], 'expr')
                    record.update(answer=answer, correct=correct, response=result_dict.get('final_text'),
                                  input_tokens=result_dict.get('input_tokens'), output_tokens=result_dict.get('output_tokens'),
                                  verify_loops=result_dict.get('verify_loops'), cost_usd=result_dict.get('cost_usd'),
                                  error=('step_error' if failed else None), status=('error' if failed or not result_dict.get('final_text') else 'completed'))
                except TimeoutError as exc:
                    record['traces'] = [exception_trace(config, args.solve_tier, exc)]
                    record.update(status='timeout', error='timeout', response=None, correct=None, cost_usd=None)
                except Exception as exc:
                    record['traces'] = [exception_trace(config, args.solve_tier, exc)]
                    record.update(status='error', error=type(exc).__name__, response=None, correct=None, cost_usd=None)
                record['latency_s'] = time.perf_counter() - started
                if record['status'] != 'completed' and limit_hit(limits):
                    # Cut off by a run limit: leave it pending so a resume can run it.
                    inflight_path.unlink(missing_ok=True)
                    break
                with records_path.open('a', encoding='utf-8') as f:
                    f.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + '\n')
                    f.flush(); os.fsync(f.fileno())
                records.append(record); done.add(key); inflight_path.unlink(missing_ok=True)
        summary = {'plan': plan, 'budget': limits.snapshot(), 'records': len(records),
                   'cost_basis': 'modeled from explicit prices; billed cost unknown'}
        dump(output / 'summary.json', summary)
        return summary


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--panel', type=Path, default=DEFAULT_PANEL / 'questions.jsonl')
    p.add_argument('--output', type=Path, default=ROOT / 'data/processed/audits/2026-12-27/live-chain-val-panel')
    p.add_argument('--confirm-live-val', action='store_true')
    p.add_argument('--solve-tier', choices=('flash', 'pro'), default='flash')
    p.add_argument('--max-calls', type=int)
    p.add_argument('--max-usd', type=float)
    p.add_argument('--price-in', type=float)
    p.add_argument('--price-out', type=float)
    p.add_argument('--price-source')
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        print(json.dumps(execute_panel(args), ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except Exception:
        print('Val panel stopped safely; verify pinned val inputs and explicit limits.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
