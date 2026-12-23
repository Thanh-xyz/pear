"""AP279: executed notebook/helper parity and output-only filtering."""
from copy import deepcopy
import json
from pathlib import Path

import pandas as pd
import pytest

from examples import cache_arrival_order_offline as helper

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/cache_arrival_order_offline.ipynb'


@pytest.fixture(scope='module')
def namespace():
    ns = {}
    for cell in json.loads(NOTEBOOK.read_text())['cells']:
        if cell['cell_type'] == 'code':
            exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
    return ns


def test_helper_parity_and_input_immutability(namespace):
    ns = namespace
    assert ns['report'] == helper.run_example() == ns['report_before']
    assert ns['inputs_before'] == (helper.REQUESTS, helper.ORDERS, helper.ANGLES, helper.RESPONSES)
    expected = pd.DataFrame(ns['report']['joined_by_id']).sort_values(['order', 'cache_enabled', 'id']).reset_index(drop=True)
    actual = ns['sequence'].sort_values(['order', 'cache_enabled', 'id']).reset_index(drop=True)
    pd.testing.assert_frame_equal(actual[expected.columns], expected)
    for run in ns['report']['runs']:
        row = ns['summary'].query('order == @run["order"]') if False else ns['summary'].loc[(ns['summary'].order == run['order']) & (ns['summary'].cache_enabled == run['cache_enabled'])].iloc[0]
        for key, value in run['summary'].items():
            assert row[key] == value
    assert ns['provenance']['review_status'] == 'not_reviewed'


def test_id_join_baseline_and_backend_counts(namespace):
    ns = namespace
    assert ns['comparison'].groupby('order').answer_changed.sum().to_dict() == {'sum_first': 0, 'bridge_first': 1, 'product_first': 1}
    assert len(ns['comparison']) == 12 and len(ns['sequence']) == 24
    for row in ns['comparison'].to_dict('records'):
        run = next(r for r in ns['report']['runs'] if r['order'] == row['order'] and not r['cache_enabled'])
        baseline = next(r for r in run['records'] if r['id'] == row['id'])
        assert row['baseline_answer'] == baseline['answer']
        assert row['baseline_solver_calls'] == baseline['solver_calls']
    assert len(ns['ledger']) == 17


def test_filter_never_replays_or_mutates(namespace, monkeypatch):
    ns = namespace
    before = deepcopy(ns['report'])
    table = ns['sequence'].copy(deep=True)
    def denied(*args, **kwargs):
        raise AssertionError('selection must not recompute')
    monkeypatch.setattr(helper, 'run_example', denied)
    monkeypatch.setattr(helper, 'run_order', denied)
    for order in helper.ORDERS:
        for enabled in (False, True):
            view = ns['select_output'](order, enabled)
            assert view.id.tolist() == list(helper.ORDERS[order])
            view.loc[:, 'answer'] = 'view-only'
    with pytest.raises(ValueError):
        ns['select_output']('missing')
    pd.testing.assert_frame_equal(table, ns['sequence'])
    assert ns['report'] == before


def test_plot_semantics(namespace):
    for ax in namespace['axes']:
        assert ax.get_ylim()[0] == 0
        assert ax.get_ylabel() == 'Count [requests]'
        assert 'denominator = 4' in ax.get_xlabel()
        assert ax.get_legend() is not None


def test_clean_kernel_and_saved_outputs():
    import nbformat
    from nbclient import NotebookClient
    from test_cache_arrival_order_output_regression import NETWORK_GUARD
    saved = nbformat.read(NOTEBOOK, as_version=4)
    guarded = deepcopy(saved)
    guarded.cells.insert(0, nbformat.v4.new_code_cell(NETWORK_GUARD))
    executed = NotebookClient(guarded, timeout=120, kernel_name='python3', resources={'metadata': {'path': str(ROOT)}}).execute()
    for nb in (saved, executed):
        code = [c for c in nb.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in code)
        outputs = [o for c in code for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
        assert any('text/html' in o.get('data', {}) for o in outputs)
        assert 'fixture_sha256' in json.dumps(outputs)
