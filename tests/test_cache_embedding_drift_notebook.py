"""AP270: helper parity, cached filters, provenance and offline clean Run All."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import socket

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/96_cache_embedding_drift_offline.ipynb'


@pytest.fixture(scope='module')
def namespace():
    import examples.cache_embedding_drift_offline as helper
    from unittest.mock import patch
    original = helper.run_example
    calls = []

    def spy():
        calls.append(1)
        return original()

    def denied(*args, **kwargs):
        raise AssertionError('network forbidden')

    ns = {}
    with patch.object(helper, 'run_example', spy), \
         patch.object(socket.socket, 'connect', denied), \
         patch.object(socket.socket, 'connect_ex', denied), \
         patch.object(socket, 'create_connection', denied), \
         patch.object(socket, 'getaddrinfo', denied):
        for cell in json.loads(NOTEBOOK.read_text())['cells']:
            if cell['cell_type'] == 'code':
                exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
    ns['_calls'] = calls
    return ns


def test_helper_parity_and_separate_denominators(namespace):
    from examples.cache_embedding_drift_offline import run_example, SCENARIOS
    ns = namespace
    expected = run_example()
    assert ns['report'] == expected
    assert len(ns['_calls']) == 1
    for name, key in [('semantic_table', 'rows'), ('observation_table', 'observations'),
                      ('exact_table', 'exact_controls')]:
        table = ns[name]
        assert set(table['scenario']) == {s for s, _, _ in SCENARIOS}
        assert set(table['review_status']) == {'not_reviewed'}
        assert table.drop(columns='review_status').to_dict('records') == expected[key]
    for row in ns['semantic_table'].to_dict('records'):
        assert sum(row[c] for c in ns['COUNT_COLUMNS']) == row['total_queries'] == 2
        assert row['correct_hit_precision_denominator'] == row['evaluated_hits']
    assert ns['exact_denominators']['exact_control_denominator'].tolist() == [2, 2, 2]
    assert ns['exact_table']['match_type'].tolist() == ['exact'] * 6
    wrong = ns['select_observations'](outcome='wrong_entry_hits').iloc[0]
    assert wrong['query_id'] == 'sum_paraphrase'
    assert wrong['oracle_entry_id'] == 'sum' and wrong['returned_entry_id'] == 'product'


def test_cached_filters_do_not_mutate_or_lookup(namespace, monkeypatch):
    import examples.cache_embedding_drift_offline as helper
    from src.cache import SemanticCache
    ns = namespace
    before = ns['observation_table'].copy(deep=True)
    report = deepcopy(ns['report'])

    def denied(*args, **kwargs):
        raise AssertionError('filter must not run lookup/encoder/helper')

    monkeypatch.setattr(helper, 'run_example', denied)
    monkeypatch.setattr(helper, 'encode', denied)
    monkeypatch.setattr(SemanticCache, 'get', denied)
    for selectors in ({}, {'scenario': 'query_only_rotated'},
                      {'query_id': 'sum_paraphrase'}, {'outcome': 'misses'},
                      {'scenario': 'baseline', 'query_id': 'sum_paraphrase',
                       'outcome': 'correct_entry_hits'}):
        result = ns['select_observations'](**selectors)
        for column, value in selectors.items():
            assert (result[column] == value).all()
        result.loc[:, 'scenario'] = 'view-only'
    for field in ('scenario', 'query_id', 'outcome'):
        empty = ns['select_observations'](**{field: 'unknown'})
        assert empty.empty
        assert empty.dtypes.equals(before.dtypes)
    pd.testing.assert_frame_equal(ns['observation_table'], before)
    assert ns['report'] == report and len(ns['_calls']) == 1


def test_null_precision_preserved_without_zero_fill():
    # The fixed helper fixture has no zero-hit scenario: inject only presentation
    # input, not an extra cache experiment or a modified audit rule.
    import nbformat
    ns = {'report': {'rows': [{'scenario': 'no_hits', 'correct_entry_hits': 0,
          'wrong_entry_hits': 0, 'misses': 2, 'total_queries': 2,
          'correct_hit_precision': None, 'evaluated_hits': 0}],
          'observations': [], 'exact_controls': []}, 'pd': pd,
          'display': lambda *args: None}
    cell = nbformat.read(NOTEBOOK, as_version=4).cells[3].source
    # Only the table construction is under test; later display needs observation schema.
    exec(cell.split('display(semantic_table)')[0], ns)
    assert ns['semantic_table'].iloc[0]['correct_hit_precision'] is None
    json.dumps(ns['semantic_table'].to_dict('records'), allow_nan=False)


def test_provenance_and_plot(namespace):
    ns = namespace
    assert ns['fixture_sha256'] == hashlib.sha256(ns['fixture_json'].encode()).hexdigest()
    assert json.loads(ns['fixture_json'])['THETA'] == 0.95
    assert ns['provenance']['synthetic'] is True
    assert ns['provenance']['encoder_revision_validation_implemented'] is False
    assert ns['provenance']['review_status'] == 'not_reviewed'
    for ax in ns['axes']:
        assert ax.get_ylim()[0] == 0
        assert 'denominator' in ax.get_xlabel()
        assert ax.get_ylabel() and ax.get_legend() is not None
        assert len(ax.get_xticklabels()) == 3


def test_clean_kernel_and_saved_outputs():
    import nbformat
    from nbclient import NotebookClient
    saved = nbformat.read(NOTEBOOK, as_version=4)
    executed = NotebookClient(deepcopy(saved), timeout=120, kernel_name='python3',
        resources={'metadata': {'path': str(ROOT)}}).execute()
    for nb in (saved, executed):
        code = [c for c in nb.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in code)
        outputs = [o for c in code for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
        assert any('text/html' in o.get('data', {}) for o in outputs)
        assert 'fixture_sha256' in json.dumps(outputs)
