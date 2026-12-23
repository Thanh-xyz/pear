"""AP138: fixed hand counts, cached filters, helper parity and stale locks."""
from copy import deepcopy
from pathlib import Path

import nbformat
import pandas as pd
import pytest

from eval.self_consistency_outcomes import analyze_self_consistency_outcomes

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def view(monkeypatch):
    monkeypatch.chdir(ROOT)
    nb = nbformat.read(ROOT / 'notebooks/65_consensus_correctness_offline.ipynb', as_version=4)
    ns = {}
    # Execute actual notebook fixture and table/filter code, not copied logic.
    codes = [c.source for c in nb.cells if c.cell_type == 'code']
    exec(compile(codes[0], '<fixture>', 'exec'), ns)
    ns['display'] = lambda *args: None
    exec(compile(codes[1], '<tables>', 'exec'), ns)
    return ns


def test_hand_counts_helper_parity_and_independence(view):
    out = view['outcomes']
    assert out == analyze_self_consistency_outcomes(view['traces'], view['observations'])
    s = out['summary']
    for key, value in dict(n_traces=7, matched_correctness=6, accepted_by_consensus=6,
                           pro_fallback=1, correctness_true=3, correctness_false=2,
                           correctness_unknown=2, accuracy_denominator=5, consensus_wrong=1,
                           consensus_correctness_denominator=4).items():
        assert s[key] == value
    assert s['consensus_wrong_rate'] == .25
    assert s['observed_final_accuracy'] == .6
    assert len(out['unmatched_traces']) == len(out['unmatched_correctness']) == 1
    assert out['unmatched_traces'][0]['id'] == '006'
    assert out['unmatched_correctness'][0]['id'] == 'orphan'
    assert len(out['by_scope_final_tier']) == 4
    assert view['summary'].iloc[0]['correctness_coverage'] == pytest.approx(5 / 7)
    rows = view['rows'].set_index(['scope', 'id'])
    assert rows.loc[('synthetic-main-v1', '002'), 'correctness'] is False
    assert rows.loc[('synthetic-main-v1', '005'), 'matched_correctness'] is True
    assert rows.loc[('synthetic-main-v1', '006'), 'matched_correctness'] is False
    changed = deepcopy(view['observations'])
    changed[1]['correctness'] = True
    assert analyze_self_consistency_outcomes(view['traces'], changed)['summary']['consensus_wrong'] == 0


def test_telemetry_unknown_is_not_zero(view):
    s = view['outcomes']['summary']
    assert s['latency_s'] is None and s['cost_usd'] is None
    assert s['known_latency_s'] == 13
    assert s['known_cost_usd'] == pytest.approx(.26)
    assert s['unknown_latency_count'] == s['unknown_cost_count'] == 3
    assert view['rows']['calls_count'].sum() == 29
    pro = next(g for g in view['outcomes']['by_scope_final_tier'] if g['final_tier'] == 'pro')
    assert pro['latency_s'] == 4.5  # All 9 local/Flash/Pro calls.
    assert pro['consensus_wrong_rate'] is None


def test_cached_scope_tier_filters_are_isolated(view, monkeypatch):
    before = deepcopy(view['outcomes'])
    original = view['rows'].copy(deep=True)
    def forbidden(*args, **kwargs):
        raise AssertionError('filter must not rerun helper or generator')
    monkeypatch.setitem(view, 'analyze_self_consistency_outcomes', forbidden)
    monkeypatch.setitem(view, 'run_self_consistency_cascade', forbidden)
    select = view['filter_rows']
    assert len(select('synthetic-main-v1')) == 6
    assert len(select(tier='local')) == 5
    assert list(select('synthetic-main-v1', 'flash')['id']) == ['003']
    assert select('absent', 'local').empty
    selected = select()
    selected.loc[:, 'review_status'] = 'changed'
    pd.testing.assert_frame_equal(original, view['rows'])
    assert view['outcomes'] == before
    assert set(view['rows']['review_status']) == {'not_reviewed'}


@pytest.mark.parametrize('field,value', [('final_answer', 'stale'), ('final_tier', 'flash')])
def test_old_observation_rejected(view, field, value):
    obs = deepcopy(view['observations'])
    obs[0][field] = value
    with pytest.raises(ValueError, match='final answer/tier conflicts'):
        analyze_self_consistency_outcomes(view['traces'], obs)


def test_executed_notebook_has_outputs():
    nb = nbformat.read(ROOT / 'notebooks/65_consensus_correctness_offline.ipynb', as_version=4)
    codes = [c for c in nb.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in codes)
    assert not any(o.output_type == 'error' for c in codes for o in c.outputs)
    assert any('image/png' in o.get('data', {}) for c in codes for o in c.outputs)
