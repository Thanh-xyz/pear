"""AP278: helper parity, cache-free filtering and clean saved notebook."""
from copy import deepcopy
from pathlib import Path
import socket

import pandas as pd
import pytest

from examples.cache_same_numbers_semantics_offline import run_example
from notebooks.cache_same_numbers_semantics_view import (
    build_view, hit_rates, plot_hit_rates, select_cases,
)
from src.cache import SemanticCache

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/cache_same_numbers_semantics_offline.ipynb'


@pytest.fixture
def offline(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError('network/cache operation forbidden during view selection')
    monkeypatch.setattr(socket.socket, 'connect', denied)
    monkeypatch.setattr(socket, 'create_connection', denied)
    return denied


def test_every_decision_matches_helper(offline):
    fixture, report, table = build_view()
    expected = run_example(fixture)
    assert report == expected
    assert len(table) == len(expected['observations']) == 12
    queries = {q['query_id']: q for q in fixture['queries']}
    entries = {e['entry_id']: e for e in fixture['entries']}
    for row, observation in zip(table.to_dict('records'), expected['observations']):
        for key, value in observation.items():
            assert row[key] == value
        query = queries[row['query_id']]
        assert row['original_text'] == entries[query['base_entry_id']]['text']
        assert row['variant_text'] == query['text']
        assert row['fixture_equivalent_to_base'] == (query['base_entry_id'] in query['relevant_entry_ids'])
        assert row['actual_hit'] == (row['outcome'] != 'misses')
        assert row['review_status'] == 'not_reviewed'


def test_filters_never_lookup_or_put(monkeypatch, offline):
    fixture, report, table = build_view()
    before = deepcopy(table.to_dict('records'))
    for method in ('get', 'put'):
        monkeypatch.setattr(SemanticCache, method, offline)
    import notebooks.cache_same_numbers_semantics_view as view
    monkeypatch.setattr(view, 'run_example', offline)
    for guard in (None, False, True):
        for kind in [None, *table['kind'].unique(), 'absent']:
            chosen = select_cases(table, guard=guard, kind=kind)
            expected = table
            if guard is not None:
                expected = expected.loc[expected.require_same_numbers.eq(guard)]
            if kind is not None:
                expected = expected.loc[expected.kind.eq(kind)]
            assert chosen.to_dict('records') == expected.to_dict('records')
    for query in fixture['queries']:
        assert len(select_cases(table, query_id=query['query_id'])) == 2
    selected = select_cases(table, query_id='paraphrase')
    selected.iloc[0]['relevant_entry_ids'].append('view-only')
    selected.loc[:, 'variant_text'] = 'view-only'
    assert table.to_dict('records') == before


def test_rate_plot_and_denominators(offline):
    import matplotlib.pyplot as plt
    _, _, table = build_view()
    rates = hit_rates(table)
    assert rates.n_pairs.tolist() == [1] * 12
    for row in rates.itertuples():
        selected = select_cases(table, guard=row.require_same_numbers, kind=row.kind)
        assert row.actual_hits == selected.actual_hit.sum()
        assert row.hit_rate == row.actual_hits / len(selected)
    fig, ax = plot_hit_rates(rates)
    assert ax.get_ylim()[0] == 0
    assert 'unitless' in ax.get_ylabel()
    assert 'denominator' in ax.get_xlabel()
    assert ax.get_legend() is not None
    assert len(ax.patches) == 12
    assert all('/1' in label.get_text() for label in ax.texts)
    plt.close(fig)


def test_clean_run_and_saved_outputs():
    import nbformat
    from nbclient import NotebookClient
    saved = nbformat.read(NOTEBOOK, as_version=4)
    executed = NotebookClient(deepcopy(saved), timeout=120, kernel_name='python3',
        resources={'metadata': {'path': str(ROOT)}}).execute()
    for notebook in (saved, executed):
        code = [cell for cell in notebook.cells if cell.cell_type == 'code']
        assert all(cell.execution_count is not None for cell in code)
        outputs = [output for cell in code for output in cell.outputs]
        assert not any(output.output_type == 'error' for output in outputs)
        assert sum('image/png' in output.get('data', {}) for output in outputs) == 1
        assert any('text/html' in output.get('data', {}) for output in outputs)
        assert 'fixture_sha256' in str(outputs)
        assert 'not_reviewed' in str(outputs)
