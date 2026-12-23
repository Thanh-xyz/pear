"""Clean-kernel notebook evidence and shared-helper parity, no network data."""
import json
from copy import deepcopy
from io import StringIO
from pathlib import Path
import socket

import numpy as np
import pandas as pd
import pytest

from examples.tutor_ordinal_agreement_offline import run_example

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/tutor_ordinal_agreement_offline.ipynb'


MIME = 'application/vnd.ap588+json'
BOOTSTRAP = '''
import socket
def _ap588_denied(*args, **kwargs):
    raise RuntimeError('AP588 network forbidden')
socket.create_connection = _ap588_denied
socket.socket.connect = _ap588_denied
socket.socket.connect_ex = _ap588_denied
for _ap588_connect in (socket.create_connection, socket.socket().connect, socket.socket().connect_ex):
    try:
        _ap588_connect(('192.0.2.1', 443))
    except RuntimeError as exc:
        assert str(exc) == 'AP588 network forbidden'
    else:
        raise AssertionError('network guard missing')
import IPython.display as _ap588_ipd
import pandas as _ap588_pd
_ap588_display_original = _ap588_ipd.display
def _ap588_display(*objects, **kwargs):
    for obj in objects:
        if isinstance(obj, _ap588_pd.DataFrame):
            _ap588_display_original({'application/vnd.ap588+json': {
                'kind': 'DataFrame', 'split': obj.to_json(orient='split', double_precision=15),
                'index_name': obj.index.name, 'columns_name': obj.columns.name
            }}, raw=True)
    return _ap588_display_original(*objects, **kwargs)
_ap588_ipd.display = _ap588_display
'''


@pytest.fixture(scope='module')
def executed_outputs():
    import nbformat
    from nbclient import NotebookClient
    original = NOTEBOOK.read_bytes()
    nb = nbformat.reads(original.decode(), as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    nb.cells.insert(0, nbformat.v4.new_code_cell(BOOTSTRAP))
    nb.cells.append(nbformat.v4.new_code_cell('''
_ap588_display_original({'application/vnd.ap588+json': {
    'kind': 'snapshot', 'result': result
}}, raw=True)
'''))
    executed = NotebookClient(nb, timeout=120,
        kernel_name='python3', resources={'metadata': {'path': str(ROOT)}}).execute()
    assert NOTEBOOK.read_bytes() == original, 'Run All must not modify notebook bytes'
    saved = nbformat.reads(original.decode(), as_version=4)
    for nb in (executed, saved):
        code = [c for c in nb.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in code)
        outputs = [o for c in code for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert sum('text/html' in o.get('data', {}) for o in outputs) == 13
        text = json.dumps(outputs)
        for marker in ('synthetic', 'fixture_sha256', 'not_reviewed', 'zero_expected_disagreement', 'n_pairs'):
            assert marker in text
    return [o for c in executed.cells if c.cell_type == 'code' for o in c.outputs]


def _frame(entry):
    frame = pd.read_json(StringIO(entry['split']), orient='split', precise_float=True)
    return frame.rename_axis(index=entry['index_name'], columns=entry['columns_name'])


def _equal(actual, expected):
    # JSON tables represent missing scalars as null; normalize pandas' None/NaN
    # distinction without ever converting an undefined value into a score of 0.
    actual = actual.astype(object).where(actual.notna(), None)
    expected = expected.astype(object).where(expected.notna(), None)
    pd.testing.assert_frame_equal(actual, expected, check_dtype=False,
                                  check_exact=False, rtol=1e-12, atol=1e-14)


def _reconcile(outputs):
    captured = [o['data'][MIME] for o in outputs if MIME in o.get('data', {})]
    assert [c['kind'] for c in captured] == ['DataFrame'] * 13 + ['snapshot']
    expected = run_example()
    assert captured[-1]['result'] == expected
    provenance = {k: v for k, v in expected.items() if k not in ('results', 'disagreement_weights')}
    _equal(_frame(captured[0]), pd.DataFrame([provenance]).rename_axis('synthetic provenance'))
    metrics = pd.DataFrame(expected['results'], dtype=object)
    # Explicit presentation contract, independent of the notebook's `columns` variable.
    columns = ['config', 'mode', 'criterion', 'n_union_keys', 'n_present_both',
               'n_pairs', 'n_missing_left', 'n_missing_right', 'n_invalid_pairs_missing',
               'exact_agreement', 'mae', 'pearson', 'spearman', 'observed_disagreement',
               'expected_disagreement', 'quadratic_kappa', 'kappa_reason']
    comparison = _frame(captured[1])
    selected = _frame(captured[2])
    _equal(comparison, metrics.loc[(metrics['mode'] == 'hint') & (metrics.criterion == 'correctness'), columns]
           .rename_axis('synthetic; exact=proportion of n_pairs; MAE=rubric points; correlations/kappa=unitless'))
    _equal(selected, metrics.loc[(metrics.config == 'systematic_shift') &
           (metrics['mode'] == 'full') & (metrics.criterion == 'pedagogy'), columns]
           .rename_axis('synthetic selected; same valid-pair denominator'))
    assert len(comparison) == 6 and len(selected) == 1
    labels = [1, 2, 3, 4, 5]
    weights = np.subtract.outer(labels, labels) ** 2 / 16
    _equal(_frame(captured[3]), pd.DataFrame(weights, index=labels, columns=labels)
           .rename_axis(index='synthetic W: A score', columns='B score; weight unitless'))
    headings = ''.join(o.get('text', '') for o in outputs)
    for offset, config in enumerate(('systematic_shift', 'broad_margins', 'narrow_margins')):
        identity = (config, 'hint', 'correctness')
        row = metrics.set_index(['config', 'mode', 'criterion']).loc[identity]
        assert f'SYNTHETIC {config}: hint/correctness; valid n=4, union=4' in headings
        confusion, margins, expected_table = map(_frame, captured[4 + 3*offset:7 + 3*offset])
        _equal(confusion, pd.DataFrame(row.confusion, index=labels, columns=labels)
               .rename_axis(index='synthetic A score; count pairs', columns='B score'))
        _equal(margins, pd.DataFrame({'A count': row.left_margin_counts,
               'B count': row.right_margin_counts}, index=labels)
               .rename_axis('synthetic marginal score; count pairs'))
        _equal(expected_table, pd.DataFrame(row.expected_proportions, index=labels, columns=labels)
               .rename_axis(index='synthetic E: A score; probability', columns='B score'))
        counts = confusion.to_numpy(dtype=float)
        assert counts.shape == (5, 5)
        assert (counts >= 0).all() and (counts == np.floor(counts)).all()
        n = counts.sum()
        assert n == 4
        np.testing.assert_array_equal(margins['A count'], counts.sum(axis=1))
        np.testing.assert_array_equal(margins['B count'], counts.sum(axis=0))
        e = np.outer(counts.sum(axis=1), counts.sum(axis=0)) / n**2
        np.testing.assert_allclose(expected_table, e, rtol=1e-12, atol=1e-14)
        assert expected_table.to_numpy().sum() == pytest.approx(1)
        observed_d = (weights * counts).sum() / n
        expected_d = (weights * expected_table.to_numpy()).sum()
        shown = comparison.set_index(['config', 'mode', 'criterion']).loc[identity]
        for field, value in {'n_pairs': n, 'exact_agreement': np.trace(counts) / n,
                             'mae': (np.abs(np.subtract.outer(labels, labels)) * counts).sum() / n,
                             'observed_disagreement': observed_d, 'expected_disagreement': expected_d,
                             'quadratic_kappa': 1 - observed_d / expected_d}.items():
            assert shown[field] == pytest.approx(value, rel=1e-12, abs=1e-14)
    for shown in (comparison, selected):
        shift = shown.loc[shown.config == 'systematic_shift'].iloc[0]
        assert shift.pearson == pytest.approx(1) and shift.spearman == pytest.approx(1)
        assert shift.exact_agreement == 0 and shift.mae == 1
    constant = comparison.loc[comparison.config == 'constant'].iloc[0]
    assert constant.expected_disagreement == 0
    assert pd.isna(constant.quadratic_kappa)
    assert constant.kappa_reason == 'zero_expected_disagreement'
    partial = comparison.loc[comparison.config == 'partial'].iloc[0]
    assert (partial.n_union_keys, partial.n_present_both, partial.n_pairs) == (4, 3, 2)
    assert partial.n_missing_left == partial.n_missing_right == 1
    assert partial.n_invalid_pairs_missing == 2
    assert partial.exact_agreement == 1 and partial.mae == 0


def test_clean_kernel_display_reconciliation(executed_outputs):
    _reconcile(executed_outputs)


@pytest.mark.parametrize('table,field', [(1, 'mae'), (2, 'n_pairs'), (3, None),
                                       (4, None), (5, None), (6, None)])
def test_display_mutation_rejected_with_unchanged_internal_result(executed_outputs, table, field):
    outputs = deepcopy(executed_outputs)
    captured = [o['data'][MIME] for o in outputs if MIME in o.get('data', {})]
    split = json.loads(captured[table]['split'])
    column = split['columns'].index(field) if field else 0
    split['data'][0][column] += 1
    captured[table]['split'] = json.dumps(split)
    assert captured[-1]['result'] == run_example()
    assert 'zero_expected_disagreement' in json.dumps(outputs)
    with pytest.raises(AssertionError):
        _reconcile(outputs)


def test_shared_helper_cached_selection_no_network(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError('No network permitted')
    monkeypatch.setattr(socket, 'create_connection', denied)
    monkeypatch.setattr(socket.socket, 'connect', denied)
    monkeypatch.setattr(socket.socket, 'connect_ex', denied)
    monkeypatch.chdir(ROOT / 'notebooks')
    ns = {}
    for cell in json.loads(NOTEBOOK.read_text())['cells']:
        if cell['cell_type'] == 'code':
            exec(''.join(cell['source']), ns)
    assert ns['result'] == run_example()
    before = ns['metric_table'].copy(deep=True)
    for row in before.to_dict('records'):
        identity = {key: row[key] for key in ('config', 'mode', 'criterion')}
        selected = ns['select_view'](**identity)
        assert len(selected) == 1
        assert selected[['config', 'mode', 'criterion']].iloc[0].to_dict() == identity
        selected.loc[:, 'mae'] = -100
        pd.testing.assert_frame_equal(before, ns['metric_table'])
    for invalid in ({'criterion': 'all'}, {'mode': 'all'}, {'config': 'all'}):
        with pytest.raises(ValueError):
            ns['select_view'](**invalid)
    assert len(ns['comparison']) == 6
    assert len(ns['metric_table']) == 48
    assert ns['provenance']['human_review_count'] == ns['provenance']['live_calls'] == 0
