"""AP268 cached paired presentation; no network or default client allowed."""
from copy import deepcopy
import json
from pathlib import Path
import socket
from unittest.mock import patch

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/94_llm_paraphrase_stability_offline.ipynb'


@pytest.fixture(scope='module')
def view():
    import matplotlib
    matplotlib.use('Agg')
    from examples import llm_paraphrase_stability_offline as harness
    import src.routers.llm_router as runtime
    attempts = []
    def blocked(*args, **kwargs):
        attempts.append('forbidden IO')
        raise AssertionError(attempts[-1])
    ns = {}
    with patch.object(socket, 'create_connection', blocked), \
         patch.object(socket.socket, 'connect', blocked), \
         patch.object(runtime, '_default_client_factory', blocked), \
         patch.object(harness, 'run_example', wraps=harness.run_example) as spy:
        for cell in json.loads(NOTEBOOK.read_text())['cells']:
            if cell['cell_type'] == 'code':
                exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
        assert spy.call_count == 1
    assert not attempts and not ns['forbidden_attempts']
    return ns


def test_harness_parity_and_pair_denominators(view):
    cached = view['cached']
    assert view['summary'] == dict(groups=4, rows=8, valid_pairs=3,
                                   difficulty_changes=2, tier_changes=1,
                                   fallback_rows=1, excluded_pairs=1)
    pd.testing.assert_frame_equal(view['pairs'], cached['pairs'])
    pd.testing.assert_frame_equal(view['observations'].drop(columns='review_status'), cached['observations'])
    pd.testing.assert_frame_equal(view['overhead'][cached['overhead'].columns], cached['overhead'])
    assert view['metadata'] == cached['metadata']
    assert view['rates']['numerator'].tolist() == [2, 1, 1]
    assert view['rates']['denominator'].tolist() == [3, 3, 8]
    assert view['rates']['rate'].tolist() == [2/3, 1/3, 1/8]
    pairs = view['paired'].set_index('group_id')
    assert pairs.loc['same-tier', 'difficulty_changed'] is True
    assert pairs.loc['same-tier', 'tier_changed'] is False
    assert pairs.loc['error', 'difficulty_changed'] is None
    assert pairs.loc['error', 'tier_changed'] is None
    assert pairs.loc['error', 'paraphrase_status'] == 'parse_error'
    assert len(view['valid_pairs']) == 3 and len(view['excluded_pairs']) == 1


def test_hashes_nulls_and_review(view):
    metadata = view['metadata']
    for field in ('input_sha256', 'group_identity_sha256', 'schedule_sha256', 'few_shot_sha256'):
        assert len(metadata[field]) == 64
    assert view['observations'].groupby('group_id')['prompt_sha256'].nunique().eq(2).all()
    assert metadata['generation_calls'] == 8
    assert metadata['live_calls'] == metadata['solver_calls'] == 0
    assert metadata['real_paraphrase_robustness'] is metadata['real_overhead'] is None
    assert set(view['records']['review_status']) == {'not_reviewed'}
    costs = view['overhead'].query("measurement == 'cost_usd'")
    assert costs['known_count'].tolist() == [0, 0]
    assert costs['unknown_count'].tolist() == [4, 4]
    assert costs['strict_total'].tolist() == [None, None]
    assert costs['known_subtotal'].tolist() == [None, None]
    assert view['overhead']['calls_denominator'].eq(4).all()


@pytest.mark.parametrize('filters,count', [({}, 8), ({'group_id': ''}, 0),
    ({'group_id': 'boundary'}, 2), ({'valid_pair': True}, 6),
    ({'valid_pair': False}, 2), ({'status': 'parse_error'}, 1),
    ({'status': 'client_error'}, 0), ({'status': 'ok'}, 7),
    ({'group_id': 'error', 'valid_pair': False, 'status': 'ok'}, 1),
    ({'valid_pair': True, 'status': 'parse_error'}, 0), ({'status': ''}, 0)])
def test_filters_cached_nonmutating(view, monkeypatch, filters, count):
    from src.routers.llm_router import LLMRouter
    def blocked(*args, **kwargs):
        raise AssertionError('filter must not replay')
    monkeypatch.setattr(LLMRouter, 'route_with_telemetry', blocked)
    monkeypatch.setitem(view, 'run_example', blocked)
    before = deepcopy(view['cached'])
    records = view['records'].copy(deep=True)
    selected = view['filter_cached'](**filters)
    assert len(selected) == count
    selected.loc[:, 'review_status'] = 'changed-view-only'
    pd.testing.assert_frame_equal(records, view['records'])
    for key in ('observations', 'pairs', 'overhead'):
        pd.testing.assert_frame_equal(before[key], view['cached'][key])
    for key in ('summary', 'metadata'):
        assert before[key] == view['cached'][key]


def test_figure_and_saved_clean_outputs(view):
    ax = view['fig'].axes[0]
    assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
    assert ax.get_ylim()[0] == 0
    assert [p.get_height() for p in ax.patches] == [2/3, 1/3, 1/8]
    assert {'2/3 valid pairs', '1/3 valid pairs', '1/8 all observations'} <= {t.get_text() for t in ax.texts}
    nb = json.loads(NOTEBOOK.read_text())
    cells = [c for c in nb['cells'] if c['cell_type'] == 'code']
    assert [c['execution_count'] for c in cells] == list(range(1, len(cells)+1))
    outputs = [o for c in cells for o in c['outputs']]
    assert not any(o['output_type'] == 'error' for o in outputs)
    assert any('image/png' in o.get('data', {}) for o in outputs)
    assert any('text/html' in o.get('data', {}) for o in outputs)
    assert sum('run_example()' in ''.join(c['source']) for c in cells) == 1
