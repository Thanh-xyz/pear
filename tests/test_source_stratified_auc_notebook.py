"""AP304: execute real notebook in a fresh kernel, with offline guard and spies."""
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/source_stratified_auc_offline.ipynb'

GUARD = '''
import socket
def denied(*args, **kwargs):
    raise AssertionError('AP304 forbids network')
for name in ('connect', 'connect_ex'):
    setattr(socket.socket, name, denied)
for name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyaddr', 'gethostbyname_ex'):
    setattr(socket, name, denied)
from examples import source_stratified_auc_offline as harness
_make, _analyze = harness.make_fixture, harness.analyze_auc
calls = {'make': 0, 'analyze': 0}
def make_spy():
    calls['make'] += 1
    return _make()
def analyze_spy(frame):
    calls['analyze'] += 1
    return _analyze(frame)
harness.make_fixture, harness.analyze_auc = make_spy, analyze_spy
'''

CHECK = '''
assert calls == {'make': 1, 'analyze': 5}
assert summary.total_pairs.tolist() == [100, 110, 100]
assert summary.pooled_auc.tolist() == [.9, .9, .1]
assert summary.macro_source_auc.tolist() == [.5, .5, .5]
assert baseline == _analyze(_make())
assert len(blocks) == 17 and len(per_source) == 7 and len(components) == 6
assert blocks.loc[blocks.scenario.eq('baseline'), 'pairs'].tolist() == [9, 81, 1, 9]
assert blocks.loc[blocks.scenario.eq('baseline'), 'credit'].tolist() == [4.5, 81., 0., 4.5]
assert blocks.loc[blocks.scenario.eq('baseline'), 'weight'].tolist() == [.09, .81, .01, .09]
single = per_source.loc[per_source.source.eq('single')].iloc[0]
assert pd.isna(single.auc) and single.reason == 'single_class_source'
assert summary.source_coverage.iloc[1] == 2/3
assert blocks.loc[blocks.positive_source.eq('single'), 'pairs'].sum() == 10
assert blocks.loc[blocks.positive_source.eq('single'), 'auc_contribution'].sum() == 9/110
original = blocks.copy(deep=True)
from itertools import product
for scenario, kind, pos, neg in product([None, *results, 'absent'], [None, 'within', 'between', 'absent'], [None, 'high', 'low', 'single', 'absent'], [None, 'high', 'low', 'single', 'absent']):
    expected = blocks.copy()
    for col, val in dict(scenario=scenario, kind=kind, positive_source=pos, negative_source=neg).items():
        if val is not None:
            expected = expected.loc[expected[col].eq(val)]
    view = filter_blocks(scenario, kind, pos, neg)
    pd.testing.assert_frame_equal(view, expected)
    if len(view):
        view.loc[view.index[0], 'credit'] = -1
pd.testing.assert_frame_equal(blocks, original)
assert calls == {'make': 1, 'analyze': 5}
assert interactive_html.count('<select ') == 2
assert interactive_html.count('<tr data-') == len(blocks)
assert 'onchange=' in interactive_html and 'r.hidden=' in interactive_html
assert len(ax.containers) == 2
for container, kind in zip(ax.containers, ['within', 'between']):
    assert all(math.isclose(patch.get_height(), expected, abs_tol=1e-12) for patch, expected in zip(container, plot_data[kind]))
assert ax.get_ylim() == (0., 1.)
assert ax.get_xlabel() and 'total pairs' in ax.get_ylabel()
assert ax.get_legend() is not None
print('AP304 numeric tables, filters, harness spies and figure heights PASS')
'''


@pytest.fixture(scope='module')
def executed():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    for cell in notebook.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    notebook.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    notebook.cells.append(nbformat.v4.new_code_cell(CHECK))
    return NotebookClient(notebook, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_fresh_kernel_offline_tables_and_invariants(executed):
    outputs = [o for c in executed.cells if c.cell_type == 'code' for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert any('numeric tables, filters, harness spies' in o.get('text', '') for o in outputs)
    assert any('image/png' in o.get('data', {}) for o in outputs)


def test_saved_clean_run_outputs():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    code = [c for c in notebook.cells if c.cell_type == 'code']
    assert [c.execution_count for c in code] == list(range(1, len(code) + 1))
    outputs = [o for c in code for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    text = '\n'.join(o.get('text', '') + o.get('data', {}).get('text/plain', '') for o in outputs)
    assert 'Invariant PASS' in text and 'single_class_source' in text
    from examples.source_stratified_auc_offline import analyze_auc, make_fixture
    assert analyze_auc(make_fixture())['fixture_sha256'] in text
