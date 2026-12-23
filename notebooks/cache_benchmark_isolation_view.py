"""Presentation and event reconciliation for AP140; no new cache policy."""
from copy import deepcopy
from hashlib import sha256
from unittest.mock import patch

import pandas as pd

from examples import cache_benchmark_isolation_offline as harness

# The bounded synthetic ledger has only 44 rows. Keep its accounting visible.
pd.set_option('display.max_columns', None)
pd.set_option('display.max_rows', 60)
pd.set_option('display.max_colwidth', 96)


def collect():
    objects, observations = [], []
    original = harness.ProxyPipeline

    def tracked(**kwargs):
        cache = kwargs['cache']
        objects.append(tuple(kwargs[k] for k in ('cache', 'store', 'client_factory')))
        observations.append({'initial_hits': cache.hits, 'initial_misses': cache.misses})
        return original(**kwargs)

    # Read counters from the actual instances, including disabled-cache arms.
    with patch.object(harness, 'ProxyPipeline', tracked):
        result = harness.run_replay()
    for observation, (cache, _, _) in zip(observations, objects):
        observation.update(final_hits=cache.hits, final_misses=cache.misses)
    for column in range(3):
        assert len({id(obj[column]) for obj in objects}) == len(objects)
    return result, observations


def verify(result, observations):
    """Reconcile labels, counters and phase denominators against event evidence."""
    assert result['fixture_sha256'] == harness.digest(result['fixtures'])
    assert len(result['runs']) == len(observations) == 8
    keys = {(r['order_index'], r['schedule'], r['config']) for r in result['runs']}
    assert keys == {(i, s, c) for i in range(len(harness.ORDERS))
                    for s in harness.SCHEDULES for c in harness.CONFIGS}
    for run, obs in zip(result['runs'], observations):
        schedule = harness.SCHEDULES[run['schedule']]
        enabled = harness.CONFIGS[run['config']]
        assert run['cache_enabled'] == enabled
        assert run['initial_cache_size'] == run['initial_store_requests'] == 0
        assert obs['initial_hits'] == obs['initial_misses'] == 0
        assert run['warmup_ids'] == list(schedule['warmup_ids'])
        assert run['request_ids'] == list(schedule['request_ids'])
        assert len(run['records']) == sum(len(schedule[k]) for k in ('warmup_ids', 'request_ids'))
        size = run['initial_cache_size']
        for phase, key in [('warmup', 'warmup_ids'), ('evaluation', 'request_ids')]:
            rows = [r for r in run['records'] if r['phase'] == phase]
            assert [r['fixture_id'] for r in rows] == list(schedule[key])
            assert [r['position'] for r in rows] == list(range(len(rows)))
            if phase == 'evaluation':
                assert run['evaluation_start_cache_size'] == size
            for row in rows:
                assert row['cache_size_before'] == size
                size = row['cache_size_after']
                assert row['generate_calls'] == int(not row['cached'])
            assert run[phase] == harness.summarize(rows)
        assert run['final_cache_size'] == size
        calls = sum(r['generate_calls'] for r in run['records'])
        assert run['actual_generate_calls'] == len(run['generate_log']) == calls
        assert run['persisted_requests'] == len(run['records'])
        # Disabled cache never performs a lookup; event misses are NOT its counter.
        assert obs['final_hits'] == (sum(r['cached'] for r in run['records']) if enabled else 0)
        assert obs['final_misses'] == (sum(not r['cached'] for r in run['records']) if enabled else 0)
    for config in harness.CONFIGS:
        for schedule in harness.SCHEDULES:
            pair = [deepcopy(r) for r in result['runs']
                    if r['config'] == config and r['schedule'] == schedule]
            for r in pair:
                r.pop('order_index')
            assert pair[0] == pair[1]


def tables(result, observations):
    verify(result, observations)
    states, ledger, summaries = [], [], []
    for run, obs in zip(result['runs'], observations):
        key = {k: run[k] for k in ('order_index', 'schedule', 'config')}
        states.append({**key, **{k: run[k] for k in (
            'initial_cache_size', 'evaluation_start_cache_size', 'final_cache_size',
            'initial_store_requests', 'persisted_requests')}, **obs})
        ledger.extend({**key, **row} for row in run['records'])
        summaries.append({**key, 'warmup_requests': run['warmup']['requests'],
                          'warmup_backend_calls': run['warmup']['generate_calls'],
                          'evaluation_requests': run['evaluation']['requests'],
                          'evaluation_hits': run['evaluation']['hits'],
                          'evaluation_backend_calls': run['evaluation']['generate_calls'],
                          'all_backend_calls': run['actual_generate_calls'],
                          'evaluation_hit_rate': run['evaluation']['hits'] / run['evaluation']['requests'],
                          'modeled_evaluation_cost_usd': run['evaluation']['fake_cost_usd'],
                          'measured_latency_ms': None, 'real_cost_usd': None})
    return pd.DataFrame(states), pd.DataFrame(ledger), pd.DataFrame(summaries)


def provenance(root, result):
    paths = ['examples/cache_benchmark_isolation_offline.py', 'src/cache.py',
             'notebooks/cache_benchmark_isolation_view.py']
    rows = [{'path': p, 'sha256': sha256((root / p).read_bytes()).hexdigest()} for p in paths]
    rows.append({'path': 'synthetic fixtures (canonical harness JSON)',
                 'sha256': result['fixture_sha256']})
    return pd.DataFrame(rows)
