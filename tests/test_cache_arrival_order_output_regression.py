"""AP610: compare rendered HTML, not merely the notebook's Python namespace."""
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

from examples import cache_arrival_order_offline as helper

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/cache_arrival_order_offline.ipynb'

# Enter inside the kernel (a parent-process monkeypatch cannot protect it).
# Kernel transport is already established before execution of this cell.
NETWORK_GUARD = """
from examples import cache_arrival_order_offline as _guard_helper
_network_guard = _guard_helper.offline_only()
_network_guard.__enter__()
import socket as _socket
try:
    _socket.create_connection(('127.0.0.1', 9))
except AssertionError:
    pass
else:
    raise AssertionError('kernel network guard is inactive')
"""


class TableParser(HTMLParser):
    """Parse pandas' single-header tables, preserving literal IDs and nulls."""

    def __init__(self):
        super().__init__()
        self.headers = []
        self.rows = []
        self.in_head = False
        self.in_cell = False

    def handle_starttag(self, tag, attrs):
        if tag == 'thead':
            self.in_head = True
        if tag == 'tr':
            self.row = []
        if tag in ('td', 'th'):
            self.in_cell = True
            self.text = ''
            self.kind = tag

    def handle_data(self, data):
        if self.in_cell:
            self.text += data

    def handle_endtag(self, tag):
        if tag in ('td', 'th'):
            if self.in_head or self.kind == 'td':
                self.row.append(self.text.strip())
            self.in_cell = False
        if tag == 'tr':
            if self.in_head:
                self.headers = self.row[1:]  # blank index header
            elif self.row:
                assert len(self.row) == len(self.headers), 'truncated HTML table'
                self.rows.append(dict(zip(self.headers, self.row)))
        if tag == 'thead':
            self.in_head = False


def parse_table(html):
    parser = TableParser()
    parser.feed(html)
    return parser.headers, parser.rows


def output_tables(notebook):
    tables = []
    for cell in notebook.cells:
        for output in cell.get('outputs', []):
            assert output.output_type != 'error'
            html = output.get('data', {}).get('text/html', '')
            if '<table' in html:
                tables.append(parse_table(html))
    return tables


def expected_frames(report):
    """Independent dict lookup by (schedule, ID), never a positional zip."""
    baselines = {(run['order'], row['id']): row
                 for run in report['runs'] if not run['cache_enabled']
                 for row in run['records']}
    summary, comparison, sequence, ledger = [], [], [], []
    for run in report['runs']:
        changed = 0
        for row in run['records']:
            base = baselines[run['order'], row['id']]
            changed += row['answer'] != base['answer']
            sequence.append({k: ({'order': run['order'],
                                  'cache_enabled': run['cache_enabled'], **row})[k]
                             for k in ('order', 'cache_enabled', 'position', 'id',
                                       'cached', 'source_entry_id', 'match_type', 'answer')})
            if run['cache_enabled']:
                comparison.append({'order': run['order'], 'id': row['id'],
                                   'position': row['position'], 'answer': row['answer'],
                                   'baseline_answer': base['answer'],
                                   'answer_changed': row['answer'] != base['answer'],
                                   'entry_correct': row['entry_correct'],
                                   'answer_correct': row['answer_correct']})
        summary.append({'order': run['order'], 'cache_enabled': run['cache_enabled'],
                        **run['summary'], 'changed_answers_vs_baseline': changed})
        ledger.extend({'order': run['order'], 'cache_enabled': run['cache_enabled'], **call}
                      for call in run['call_ledger'])
    return [pd.DataFrame(rows) for rows in (summary, comparison, sequence, ledger)]


KEYS = [('order', 'cache_enabled'), ('order', 'id'),
        ('order', 'cache_enabled', 'id'), ('order', 'cache_enabled', 'request_id')]


def keyed(rows, keys):
    result = {tuple(row[k] for k in keys): row for row in rows}
    assert len(result) == len(rows), 'duplicate request/run key'
    return result


def assert_oracle(tables, report):
    for frame, keys, count in zip(expected_frames(report), KEYS, (6, 12, 24, 17)):
        # Match tables by their schema, not output/cell position. Render expected
        # strings identically, including pandas' visible hash abbreviation.
        headers, expected = parse_table(frame._repr_html_())
        candidates = [rows for columns, rows in tables if columns == headers]
        assert len(candidates) == 1, f'missing/ambiguous HTML schema: {headers}'
        actual = candidates[0]
        assert len(actual) == count
        assert keyed(actual, keys) == keyed(expected, keys), f'HTML mismatch: {headers}'


@pytest.fixture(scope='module')
def replay():
    return helper.run_example()


@pytest.fixture(scope='module', params=['saved', 'clean_kernel'])
def tables(request):
    nb = nbformat.read(NOTEBOOK, as_version=4)
    if request.param == 'clean_kernel':
        nb.cells.insert(0, nbformat.v4.new_code_cell(NETWORK_GUARD))
        nb = NotebookClient(nb, timeout=120, kernel_name='python3',
                            resources={'metadata': {'path': str(ROOT)}}).execute()
    return output_tables(nb)


def test_html_matches_request_keyed_replay(tables, replay):
    assert_oracle(tables, replay)


@pytest.mark.parametrize('mutation', ['lineage', 'baseline', 'miss_null', 'ledger', 'summary'])
def test_html_corruption_detected_without_changing_aggregate_counts(tables, replay, mutation):
    corrupt = deepcopy(tables)
    original_summary = deepcopy(next(rows for cols, rows in tables if 'hits' in cols))
    if mutation == 'lineage':
        rows = next(rows for cols, rows in corrupt if 'source_entry_id' in cols and 'order' in cols)
        a = next(r for r in rows if r['order'] == 'sum_first' and r['cached'] == 'True')
        b = next(r for r in rows if r['order'] == 'product_first' and r['cached'] == 'True')
        assert a['source_entry_id'] != b['source_entry_id']
        a['source_entry_id'], b['source_entry_id'] = b['source_entry_id'], a['source_entry_id']
    elif mutation == 'baseline':
        rows = next(rows for cols, rows in corrupt if 'baseline_answer' in cols)
        a = next(r for r in rows if r['order'] == 'product_first' and r['id'] == 'product')
        b = next(r for r in rows if r['order'] == 'product_first' and r['id'] == 'sum')
        assert a['baseline_answer'] != b['baseline_answer']
        a['baseline_answer'], b['baseline_answer'] = b['baseline_answer'], a['baseline_answer']
    elif mutation == 'miss_null':
        rows = next(rows for cols, rows in corrupt if 'source_entry_id' in cols and 'order' in cols)
        next(r for r in rows if r['cached'] == 'False')['source_entry_id'] = 'sum'
    elif mutation == 'ledger':
        rows = next(rows for cols, rows in corrupt if 'request_id' in cols)
        rows[0]['request_id'], rows[3]['request_id'] = rows[3]['request_id'], rows[0]['request_id']
    else:
        rows = next(rows for cols, rows in corrupt if 'hits' in cols)
        rows[-1]['changed_answers_vs_baseline'] = '99'
    if mutation != 'summary':
        assert next(rows for cols, rows in corrupt if 'hits' in cols) == original_summary
    with pytest.raises(AssertionError, match='HTML mismatch'):
        assert_oracle(corrupt, replay)


def test_oracle_ignores_rendered_row_order(tables, replay):
    assert_oracle([(cols, list(reversed(rows))) for cols, rows in tables], replay)
