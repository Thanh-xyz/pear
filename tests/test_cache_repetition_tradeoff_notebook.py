"""AP258: clean-kernel replay, table reconciliation and cache-only UI."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import socket

import pandas as pd
import pytest

from examples import cache_repetition_tradeoff_offline as helper

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/84_cache_repetition_tradeoff_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    import nbformat
    from nbclient import NotebookClient
    nb = nbformat.read(NOTEBOOK, as_version=4)
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_clean_kernel_html_png(executed):
    cells = [c for c in executed.cells if c.cell_type == 'code']
    outputs = [o for c in cells for o in c.outputs]
    assert all(c.execution_count is not None for c in cells)
    assert not any(o.output_type == 'error' for o in outputs)
    assert any('image/png' in o.get('data', {}) for o in outputs)
    assert any('text/html' in o.get('data', {}) for o in outputs)
    text = json.dumps(outputs)
    assert 'fixture_sha256' in text and 'not_reviewed' in text


@pytest.fixture
def namespace(monkeypatch):
    calls = []
    original = helper.run_example

    def spy():
        calls.append(1)
        return original()

    def denied(*args, **kwargs):
        raise AssertionError('network forbidden in notebook replay')

    monkeypatch.setattr(helper, 'run_example', spy)
    monkeypatch.setattr(socket, 'create_connection', denied)
    monkeypatch.setattr(socket, 'getaddrinfo', denied)
    monkeypatch.setattr(socket.socket, 'connect', denied)
    monkeypatch.chdir(ROOT / 'notebooks')
    ns = {}
    for cell in json.loads(NOTEBOOK.read_text())['cells']:
        if cell['cell_type'] == 'code':
            exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
    ns['_calls'] = calls
    yield ns
    ns['plt'].close('all')


def test_all_tables_reconcile_helper(namespace):
    ns = namespace
    report = ns['replay']
    expected = pd.DataFrame([{'level': r['level'], 'cache_enabled': r['cache_enabled'],
                              **r['summary']} for r in report['runs']])
    pd.testing.assert_frame_equal(ns['summary_table'], expected)
    pd.testing.assert_frame_equal(ns['paired_table'], pd.DataFrame(report['paired']))
    expected_trace = pd.DataFrame([
        {'level': r['level'], 'cache_enabled': r['cache_enabled'], **row,
         'review_status': 'not_reviewed'} for r in report['runs'] for row in r['records']])
    pd.testing.assert_frame_equal(ns['trace_table'], expected_trace)
    expected_hash = sha256(json.dumps(report['fixture'], sort_keys=True,
                                      ensure_ascii=False).encode()).hexdigest()
    assert ns['fixture_sha256'] == expected_hash
    assert ns['_calls'] == [1]
    assert report['provider_price_usd'] is None
    assert ns['paired_table']['real_cost_savings_usd'].isna().all()
    for field in ['observed_cost_usd', 'token_usage', 'model_latency_ms']:
        assert ns['summary_table'][field].isna().all()
    for level, schedule in helper.SCHEDULES.items():
        off, on = [r for r in report['runs'] if r['level'] == level]
        assert [(r['request_id'], r['question_id']) for r in off['records']] == [
            (r['request_id'], r['question_id']) for r in on['records']]
        assert [r['question_id'] for r in on['records']] == list(schedule)
        assert on['summary']['request_weighted_correctness'] == pytest.approx(3 / len(schedule))
        assert on['summary']['unique_question_weighted_correctness'] == pytest.approx(2 / 3)


@pytest.mark.parametrize('filters,n', [({}, 58), ({'level': 'low'}, 10),
    ({'level': 'high', 'cache_enabled': True, 'question_id': 'product'}, 13),
    ({'cache_enabled': False, 'question_id': 'sum'}, 6),
    ({'level': 'absent'}, 0), ({'question_id': ''}, 0)])
def test_filter_no_replay_no_mutation(namespace, monkeypatch, filters, n):
    ns = namespace
    before = deepcopy(ns['replay'])
    # Nullable numeric columns contain NaN: compare serialized snapshots rather
    # than Python float equality (NaN != NaN), retaining nested trace contents.
    rows_before = json.dumps(ns['trace_table'].to_dict('records'), sort_keys=True)

    def denied(*args, **kwargs):
        raise AssertionError('filter must not replay')

    monkeypatch.setattr(helper, 'run_example', denied)
    monkeypatch.setattr(helper, 'run_cell', denied)
    ns['run_example'] = denied
    selected = ns['filter_cached'](ns['trace_table'], **filters)
    assert len(selected) == n
    assert list(selected.columns) == list(ns['trace_table'].columns)
    if len(selected):
        selected.iloc[0]['trace'][0]['step'] = 'changed-view-only'
        selected.loc[:, 'review_status'] = 'changed-view-only'
    assert ns['replay'] == before
    assert json.dumps(ns['trace_table'].to_dict('records'), sort_keys=True) == rows_before
    empty = ns['filter_cached'](ns['trace_table'].iloc[:0], **filters)
    assert empty.empty and list(empty.columns) == list(ns['trace_table'].columns)
    assert ns['_calls'] == [1]


def test_chart_units_and_denominators(namespace):
    ns = namespace
    for ax in ns['axes']:
        assert 'fraction' in ax.get_xlabel()
        assert ax.get_ylabel()
        assert ax.get_ylim()[0] == 0
        assert ax.get_legend() is not None
    labels = [line.get_label() for line in ns['axes'][0].lines]
    assert any('unique-question-weighted' in s for s in labels)
    assert any('request-weighted' in s for s in labels)
