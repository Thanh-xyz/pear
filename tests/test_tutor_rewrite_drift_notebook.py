"""AP264: notebook presentation must preserve AP212 scoring/accounting contracts."""
from copy import deepcopy
import json
from pathlib import Path
import re
import socket

import pandas as pd
import pytest

from examples import tutor_rewrite_drift_offline as harness

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/90_tutor_rewrite_drift_offline.ipynb'


def _isolated_notebook(artifact):
    """Execute a memory-only copy without overwriting the shared AP264 figure."""
    import nbformat
    nb = nbformat.read(NOTEBOOK, as_version=4)
    replacements = 0
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
            cell.source, count = re.subn(
                r"ARTIFACT = ROOT / '[^']+'",
                lambda _: f'ARTIFACT = Path({str(artifact)!r})', cell.source)
            replacements += count
    assert replacements == 1
    return nb


@pytest.fixture(scope='module')
def executed(tmp_path_factory):
    from nbclient import NotebookClient
    artifact = tmp_path_factory.mktemp('tutor-rewrite-kernel')
    return NotebookClient(_isolated_notebook(artifact), timeout=120,
                          kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT / 'notebooks')}}).execute()


@pytest.fixture
def namespace(monkeypatch, tmp_path):
    calls = []
    original = harness.run_example

    def spy():
        calls.append(True)
        return original()

    def deny(*args, **kwargs):
        raise AssertionError('network forbidden')

    monkeypatch.setattr(harness, 'run_example', spy)
    monkeypatch.setattr(socket, 'create_connection', deny)
    monkeypatch.setattr(socket, 'getaddrinfo', deny)
    monkeypatch.chdir(ROOT / 'notebooks')
    ns = {}
    for cell in _isolated_notebook(tmp_path).cells:
        if cell['cell_type'] == 'code':
            exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    ns['_calls'] = calls
    yield ns
    ns['plt'].close('all')


def test_clean_kernel_and_real_outputs(executed):
    outputs = [o for c in executed.cells if c.cell_type == 'code' for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert any('image/png' in o.get('data', {}) for o in outputs)
    assert any('text/html' in o.get('data', {}) for o in outputs)
    assert all(c.execution_count is not None for c in executed.cells if c.cell_type == 'code')
    text = json.dumps(outputs)
    assert 'fixture_sha256' in text and 'not_reviewed' in text
    assert 'ac665968f55b613bff17a717a897b4851575ff7eb300c2fb0886bbb65e2875d2' in text


def test_tables_match_harness_and_fixed_upstream(namespace):
    ns = namespace
    expected = harness.results_table(harness.run_example())
    pd.testing.assert_frame_equal(ns['table'][expected.columns], expected)
    pd.testing.assert_frame_equal(ns['correctness_table'], ns['table'][ns['correctness_columns']])
    assert set(ns['table'].review_status) == {'not_reviewed'}
    assert len(ns['pairs']) == 6 and ns['pairs'].upstream_equal.all()
    assert ns['pairs'].arms.tolist() == [4] * 6
    assert ns['pairs'].upstream_sha256.str.len().eq(64).all()
    for _, group in ns['table'].groupby(['case_id', 'config']):
        assert set(group.arm) == {'preserve', 'drift', 'empty', 'hint'}
    assert len(ns['text_table']) == 24
    for row, run in zip(ns['text_table'].to_dict('records'), ns['cached']['runs']):
        assert row['solved_text'] == run['result']['solved_text']
        assert row['final_text'] == run['result']['final_text']


def test_nulls_and_cost_call_additivity(namespace):
    ns = namespace
    for row in ns['table'].to_dict('records'):
        if row['arm'] in ('empty', 'hint'):
            assert row['final_text_correct'] is None and row['correctness_lost'] is None
        if row['arm'] == 'hint':
            assert row['scoring_status'] == 'hint_not_answer_scored'
        if row['arm'] == 'empty':
            assert row['scoring_status'] == 'error' and row['tutor_error']
        if row['case_id'] == 'unknown_usage':
            assert all(row[c] is None for c in ns['cost_columns'])
        else:
            assert row['total_cost_usd'] == pytest.approx(row['pre_tutor_cost_usd'] + row['tutor_cost_usd'])
    for row in ns['cost_table'].to_dict('records'):
        assert row['pre_tutor_calls'] + row['tutor_calls'] == row['total_calls'] == 4
    for row in ns['summary_rows']:
        assert (row['n_known_cost'], row['n_runs']) == (2, 3)
        assert row['total_cost_usd'] == pytest.approx(row['pre_tutor_cost_usd'] + row['tutor_cost_usd'])
        assert row['pre_tutor_calls'] + row['tutor_calls'] == row['total_calls'] == 12


@pytest.mark.parametrize('filters,n', [({}, 24), ({'case_id': 'correct'}, 8),
    ({'config': 'C3', 'arm': 'hint'}, 3),
    ({'case_id': 'correct', 'config': 'C3', 'arm': 'drift'}, 1),
    ({'arm': 'absent'}, 0)])
def test_cached_filter_nonmutating(namespace, filters, n):
    ns = namespace
    snapshot = deepcopy(ns['cached'])
    before = ns['table'].copy(deep=True)
    filtered = ns['filter_cached'](ns['table'], **filters)
    assert len(filtered) == n
    filtered['review_status'] = 'changed-view-only'
    assert ns['cached'] == snapshot
    pd.testing.assert_frame_equal(ns['table'], before)
    assert ns['_calls'] == [True]


def test_transport_error_not_false_in_shared_scorer():
    # Presentation imports scorer results; no chain/prompt changes or live fault injection.
    assert harness.answer_correct('Đáp án: 4', '4', error='transport_timeout') is None
    assert harness.answer_correct('Đáp án: 5', '4', error='transport_timeout') is None
