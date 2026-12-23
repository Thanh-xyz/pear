"""AP262 cached UI and semantic checks; no network/model calls allowed."""
from copy import deepcopy
import json
from pathlib import Path
import socket

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/88_llm_repeatability_offline.ipynb'


@pytest.fixture(scope='module')
def namespace():
    from unittest.mock import patch
    from examples import llm_judge_repeatability_offline as demo
    import src.routers.llm_router as runtime
    nb = json.loads(NOTEBOOK.read_text())
    ns = {}
    def blocked(*args, **kwargs):
        raise AssertionError('network/default client forbidden')
    with patch.object(socket, 'create_connection', blocked), \
         patch.object(socket.socket, 'connect', blocked), \
         patch.object(runtime, '_default_client_factory', blocked), \
         patch.object(demo, 'run_experiment', wraps=demo.run_experiment) as spy:
        for cell in nb['cells']:
            if cell['cell_type'] == 'code':
                exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
        assert spy.call_count == 1
        ns['_spy'] = spy
    return ns


def test_pooled_counts_and_rates(namespace):
    r = namespace['cached']
    for key in ('all_pairs_denominator', 'valid_rating_pairs_denominator',
                'excluded_invalid_rating_pairs', 'difficulty_agreements_valid',
                'routing_agreements_all', 'both_fallback_pairs'):
        assert r['comparison'][key] == sum(row[key] for row in r['by_id'].values())
    c = r['comparison']
    assert (c['all_pairs_denominator'], c['valid_rating_pairs_denominator'],
            c['excluded_invalid_rating_pairs'], c['both_fallback_pairs']) == (18, 13, 5, 3)
    assert c['difficulty_agreement_rate_valid'] == 8 / 13
    assert c['routing_agreement_rate_all'] == 15 / 18
    assert r['by_id']['all-parse']['difficulty_agreement_rate_valid'] is None
    assert r['manifest']['real_price_usd'] is None
    assert r['manifest']['real_model_repeatability'] is None


def test_prompt_hash_and_overhead(namespace):
    ns = namespace
    assert ns['records'].groupby('id')['prompt_sha256'].nunique().eq(1).all()
    assert set(ns['records']['review_status']) == {'not_reviewed'}
    for identity, rows in ns['records'].groupby('id'):
        assert set(rows['prompt_sha256']) == {ns['cached']['manifest']['prompt_sha256_by_id'][identity]}
    overhead = ns['overhead'].set_index('measurement')
    assert overhead.loc['cost_usd', 'known_subtotal'] == pytest.approx(.09)
    assert overhead.loc['cost_usd', 'coverage'] == 15 / 18
    assert overhead.loc['thinking_tokens', 'coverage'] == 0
    assert overhead['strict_total'].isna().all()
    assert len(ns['result_sha256']) == 64


@pytest.mark.parametrize('filters,expected', [
    ({'identity': 'all-parse'}, 3), ({'identity': ''}, 0),
    ({'fallback': True}, 4), ({'fallback': False}, 14),
    ({'identity': 'partial-parse', 'fallback': True}, 1),
    ({'tier': 'absent'}, 0), ({}, 18)])
def test_filter_is_cached_nonmutating(namespace, monkeypatch, filters, expected):
    ns = namespace
    from src.routers.llm_router import LLMRouter
    def blocked(*args, **kwargs):
        raise AssertionError('filter called router')
    monkeypatch.setattr(LLMRouter, 'route_with_telemetry', blocked)
    cached = deepcopy(ns['cached'])
    frame = ns['records'].copy(deep=True)
    selected = ns['filter_cached'](ns['records'], **filters)
    assert len(selected) == expected
    selected.loc[:, 'review_status'] = 'view-only'
    assert ns['cached'] == cached
    pd.testing.assert_frame_equal(ns['records'], frame)
    assert ns['_spy'].call_count == 1


def test_notebook_structure_and_figure(namespace):
    nb = json.loads(NOTEBOOK.read_text())
    code = '\n'.join(''.join(c['source']) for c in nb['cells'] if c['cell_type'] == 'code')
    assert code.count('run_experiment()') == 1
    fig = namespace['fig']
    ax = fig.axes[0]
    assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
    assert ax.get_ylim()[0] == 0
