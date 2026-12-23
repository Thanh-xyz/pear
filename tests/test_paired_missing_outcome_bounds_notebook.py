"""AP275: shared helper, fixed-scope denominators, nulls and clean Run All."""
from copy import deepcopy
import json
from pathlib import Path
import socket

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/paired_missing_outcome_bounds_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    import nbformat
    from nbclient import NotebookClient
    return NotebookClient(nbformat.read(NOTEBOOK, as_version=4), timeout=120,
                          kernel_name='python3', resources={'metadata': {'path': str(ROOT)}}).execute()


@pytest.fixture(scope='module')
def namespace():
    import examples.paired_missing_outcome_bounds_offline as helper
    with pytest.MonkeyPatch.context() as patch:
        calls = []
        original = helper.compare_missing_outcome_bounds

        def spy(left, right, *, scope_ids):
            before = deepcopy((left, right, scope_ids))
            result = original(left, right, scope_ids=scope_ids)
            assert (left, right, scope_ids) == before
            calls.append(before)
            return result

        def denied(*args, **kwargs):
            raise AssertionError('network forbidden')

        patch.setattr(helper, 'compare_missing_outcome_bounds', spy)
        for attr in ('connect', 'connect_ex'):
            patch.setattr(socket.socket, attr, denied)
        for attr in ('create_connection', 'getaddrinfo'):
            patch.setattr(socket, attr, denied)
        patch.chdir(ROOT / 'notebooks')
        ns = {}
        for cell in json.loads(NOTEBOOK.read_text())['cells']:
            if cell['cell_type'] == 'code':
                exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
        ns['_calls'] = calls
        yield ns
        ns['plt'].close('all')


def test_clean_kernel_and_saved_outputs(executed):
    import nbformat
    saved = nbformat.read(NOTEBOOK, as_version=4)
    for nb in (saved, executed):
        code = [c for c in nb.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in code)
        outputs = [o for c in code for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
        assert sum('text/html' in o.get('data', {}) for o in outputs) == 4
        assert 'fixture_sha256' in json.dumps(outputs)
        assert 'not_reviewed' in json.dumps(outputs)


def test_parity_inputs_and_scope(namespace):
    from examples.paired_missing_outcome_bounds_offline import compare_missing_outcome_bounds, synthetic_example
    ns = namespace
    assert ns['scope_ids'] == ['001', '2', '3', '4']
    assert (ns['scope_ids'], ns['fixtures']) == ns['snapshot']
    assert len(ns['_calls']) == 4  # three cases plus synthetic_example parity
    for name, case in ns['fixtures'].items():
        assert ns['summaries'][name] == compare_missing_outcome_bounds(**case, scope_ids=ns['scope_ids'])
        assert {r['review_status'] for rows in case.values() for r in rows} <= {'not_reviewed'}
    assert ns['summaries']['asymmetric'] == synthetic_example()
    assert len(ns['fixture_sha256']) == len(ns['helper_sha256']) == 64


def test_expected_deltas_and_null(namespace):
    ns = namespace
    table = ns['delta_table'].set_index('scenario')
    row = table.loc['asymmetric']
    assert (row.complete_pair_delta, row.complete_pairs_n, row.scope_n, row.coverage_fraction) == (1, 1, 4, .25)
    assert (row.full_scope_lower, row.full_scope_upper) == (-.5, .25)
    row = table.loc['no_complete']
    assert row.complete_pair_delta is None
    assert (row.complete_pairs_n, row.coverage_fraction, row.full_scope_lower, row.full_scope_upper) == (0, 0, -1, 1)
    row = table.loc['fully_observed']
    assert row.complete_pair_delta == row.full_scope_lower == row.full_scope_upper == .75
    assert row.complete_pairs_n == row.scope_n == 4 and row.coverage_fraction == 1
    json.dumps(ns['delta_table'].to_dict('records'), allow_nan=False)


def test_state_counts_and_denominators(namespace):
    ns = namespace
    for row in ns['coverage_table'].itertuples():
        assert row.n_known + row.n_present_unknown + row.n_absent == row.scope_n == 4
        assert row.n_present == row.n_known + row.n_present_unknown
    table = ns['coverage_table'].set_index(['scenario', 'configuration'])
    right = table.loc[('asymmetric', 'right')]
    assert (right.n_absent, right.n_present_unknown, right.n_known) == (2, 1, 1)
    assert ns['state_table'].query("scenario == 'asymmetric'")['right_state'].tolist() == ['known', 'unknown', 'absent', 'absent']
    assert all(isinstance(i, str) for i in ns['state_table']['id'])
    pd.testing.assert_frame_equal(ns['delta_table'], pd.DataFrame(ns['delta_rows'], dtype=object))


def test_plot_semantics(namespace):
    ax = namespace['ax']
    assert ax.get_xlabel() == 'Delta right-minus-left (accuracy fraction, unitless)'
    assert 'denominator' in ax.get_ylabel()
    assert ax.get_legend() is not None
    assert ax.get_xlim()[0] < -1 and ax.get_xlim()[1] > 1
    assert [list(line.get_xdata()) for line in ax.lines[:3]] == [[-.5, .25], [-1, 1], [.75, .75]]
    assert len(ax.collections) == 2  # absent complete-pair point is not plotted at zero
    assert any('null' in t.get_text() for t in ax.texts)
    assert all('/4' in t.get_text() for t in ax.get_yticklabels())
