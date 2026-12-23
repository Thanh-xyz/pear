from copy import deepcopy
from hashlib import sha256
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
import re

import nbformat
from nbclient import NotebookClient
import pytest

from notebooks.cache_benchmark_isolation_view import collect, tables, verify, provenance

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/cache_benchmark_isolation_walkthrough_offline.ipynb'


class TableRows(HTMLParser):
    """Read actual HTML cells, preserving headers, row order and empty cells."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.rows, self.row, self.cell = [], None, None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        elif tag in ('td', 'th'):
            self.cell = []

    def handle_data(self, text):
        if self.cell is not None:
            self.cell.append(text)

    def handle_endtag(self, tag):
        if tag in ('td', 'th'):
            self.row.append(''.join(self.cell).strip())
            self.cell = None
        elif tag == 'tr':
            self.rows.append(self.row)
            self.row = None


def assert_html_matches(html, expected):
    rows = TableRows(html).rows
    assert rows[0] == [''] + list(expected.columns)
    assert len(rows) == len(expected) + 1
    for actual, (index, values) in zip(rows[1:], expected.iterrows()):
        assert actual[0] == str(index)
        assert len(actual) == len(expected.columns) + 1
        for text, value in zip(actual[1:], values):
            if isinstance(value, float):
                assert Decimal(text) == Decimal(str(value))
            else:
                assert text == str(value)


@pytest.fixture(scope='module')
def expected_tables():
    result, observations = collect()
    return [provenance(ROOT, result), *tables(result, observations)]


@pytest.mark.parametrize('mutation', ['labels', 'backend_calls', 'denominator'])
def test_negative_controls(mutation):
    result, obs = collect()
    result = deepcopy(result)
    if mutation == 'labels':
        for run in result['runs']:
            run['schedule'] = {'cold-start': 'warm-start', 'warm-start': 'cold-start'}[run['schedule']]
    elif mutation == 'backend_calls':
        result['runs'][0]['actual_generate_calls'] += 1
    else:
        result['runs'][0]['evaluation']['requests'] += 1
    with pytest.raises(AssertionError):
        verify(result, obs)


@pytest.fixture(scope='module')
def executed_html():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    guard = nbformat.v4.new_code_cell('''import socket
def denied(*args, **kwargs):
    raise AssertionError("AP690 test forbids network")
for name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    setattr(socket.socket, name, denied)
for name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex'):
    setattr(socket, name, denied)
''')
    nb.cells.insert(0, guard)
    # Capture the actual objects sent to notebook display, not marker strings.
    index = next(i for i, c in enumerate(nb.cells) if c.cell_type == 'code' and 'from IPython.display import display' in c.source)
    nb.cells[index].source = nb.cells[index].source.replace(
        'from IPython.display import display',
        'from IPython.display import display as original_display\n'
        'displayed = []\n'
        'def display(value):\n'
        '    displayed.append(value.copy(deep=True))\n'
        '    original_display(value)')
    nb.cells.append(nbformat.v4.new_code_cell('''
import pandas as pd
from hashlib import sha256
assert len(displayed) == 4
for shown, expected in zip(displayed, [provenance_table, states, ledger, summary]):
    pd.testing.assert_frame_equal(shown, expected)
assert len(states) == 8 and len(ledger) == 44 and len(summary) == 8
assert summary.evaluation_requests.eq(5).all()
assert summary.warmup_requests.sum() == 4
assert summary.evaluation_backend_calls.sum() == 30
assert summary.all_backend_calls.sum() == 34
assert summary.measured_latency_ms.isna().all() and summary.real_cost_usd.isna().all()
for row in provenance_table.iloc[:-1].itertuples():
    assert row.sha256 == sha256((ROOT / row.path).read_bytes()).hexdigest()
assert provenance_table.iloc[-1].sha256 == result['fixture_sha256']
'''))
    executed = NotebookClient(nb, timeout=120, kernel_name='python3',
                              resources={'metadata': {'path': str(ROOT)}}).execute()
    outputs = [o for c in executed.cells if c.cell_type == 'code' for o in c.outputs]
    html = [o.data['text/html'] for o in outputs if o.output_type == 'display_data' and 'text/html' in o.data]
    assert len(html) == 4
    assert not any(o.output_type == 'error' for o in outputs)
    return html


def test_clean_kernel_network_denied_displays_and_provenance(executed_html, expected_tables):
    for html, expected in zip(executed_html, expected_tables):
        assert_html_matches(html, expected)


def test_saved_html_matches_replay(expected_tables):
    nb = nbformat.read(NOTEBOOK, as_version=4)
    html = [o.data['text/html'] for c in nb.cells if c.cell_type == 'code'
            for o in c.outputs if o.output_type == 'display_data' and 'text/html' in o.data]
    assert len(html) == len(expected_tables) == 4
    for rendered, expected in zip(html, expected_tables):
        assert_html_matches(rendered, expected)


@pytest.mark.parametrize('table_index', range(4))
def test_every_rendered_data_cell_mutation_is_rejected(table_index, executed_html, expected_tables):
    html, expected = executed_html[table_index], expected_tables[table_index]
    # Mutate only output, never the replay or DataFrame: includes hashes, arm
    # labels, counters, denominators, costs and literal unknown/None cells.
    cells = list(re.finditer(r'<td>.*?</td>', html, flags=re.S))
    assert len(cells) == expected.size
    for cell in cells:
        mutated = html[:cell.start()] + '<td>999999</td>' + html[cell.end():]
        with pytest.raises(AssertionError):
            assert_html_matches(mutated, expected)


@pytest.mark.parametrize('table_index', range(4))
def test_rendered_row_loss_and_reordering_are_rejected(table_index, executed_html, expected_tables):
    html, expected = executed_html[table_index], expected_tables[table_index]
    body = re.search(r'<tbody>(.*?)</tbody>', html, flags=re.S)
    rows = re.findall(r'<tr>.*?</tr>', body[1], flags=re.S)
    for changed in (rows[:-1], [rows[1], rows[0], *rows[2:]]):
        mutated = html[:body.start(1)] + ''.join(changed) + html[body.end(1):]
        with pytest.raises(AssertionError):
            assert_html_matches(mutated, expected)


def test_observed_counters_and_denominators():
    result, observations = collect()
    states, ledger, summary = tables(result, observations)
    assert states.initial_hits.eq(0).all() and states.initial_misses.eq(0).all()
    assert len(ledger[ledger.phase == 'evaluation']) == summary.evaluation_requests.sum() == 40
    assert len(ledger[ledger.phase == 'warmup']) == summary.warmup_requests.sum() == 4
