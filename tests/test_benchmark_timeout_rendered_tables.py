"""AP685: semantic oracles on actual clean-kernel synthetic HTML, not namespace.

Expected values are hand-calculated from the paired eight-ID fixture. No live
benchmark, network access, metric implementation changes or production logs.
"""
from html.parser import HTMLParser
from pathlib import Path
import re

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/benchmark_timeout_bias_offline.ipynb'


class TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        elif tag in ('th', 'td'):
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('th', 'td') and self.cell is not None:
            self.row.append(''.join(self.cell).strip())
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def parse_table(html):
    parser = TableParser()
    parser.feed(html)
    headers, *rows = parser.rows
    assert '...' not in headers, 'HTML must not truncate metric columns'
    assert len(headers) == len(set(headers)), 'duplicate HTML columns'
    assert all(len(row) == len(headers) for row in rows)
    records = [dict(zip(headers, row)) for row in rows]
    assert len({r['config_name'] for r in records}) == len(records)
    return {r['config_name']: r for r in records}


def number(row, key, expected):
    assert float(row[key]) == pytest.approx(expected, abs=1e-6)


def unknown(row, key):
    assert row[key].lower() in ('nan', 'none', 'unknown', '<na>'), (key, row[key])


def assert_contract(htmls):
    assert len(htmls) == 4
    coverage, latency, filtered, no_success = map(parse_table, htmls)
    assert all(set(t) == {'timeout_heavy', 'reliable'}
               for t in (coverage, latency, filtered, no_success))
    for config, completed, cost_n, success_n, success_q, observed_q in (
        ('timeout_heavy', 3, 4, 2, (15, 19.5), (1000, 1000)),
        ('reliable', 7, 8, 6, (150, 195), (140, 194)),
    ):
        c = coverage[config]
        number(c, 'n_attempted', 8)
        number(c, 'n_completed', completed)
        assert c['elapsed_known / attempts'] == '7/8'
        assert c['cost_known / attempts'] == f'{cost_n}/8'
        assert c['success_elapsed_known / successes'] == f'{success_n}/{completed}'
        assert c['correctness_unknown / attempts'] == f'{8-completed}/8'
        number(c, 'n_correctness_known', completed)
        number(c, 'n_correct', completed - 1)
        number(c, 'accuracy_graded_completed', (completed - 1) / completed)
        number(c, 'known_cost_subtotal_usd', .032 if config == 'timeout_heavy' else .072)
        if config == 'timeout_heavy':
            unknown(c, 'total_cost_usd')
            unknown(filtered[config], 'total_cost_usd')
        else:
            number(c, 'total_cost_usd', .072)
            number(filtered[config], 'total_cost_usd', .072)
        for table in (latency, filtered):
            row = table[config]
            number(row, 'n_attempted', 8)
            number(row, 'n_success_latency_known', success_n)
            number(row, 'n_latency_known', 7)
            for q, success, observed in zip(('50', '95'), success_q, observed_q):
                number(row, f'success_only_p{q}_ms', success)
                number(row, f'observed_attempt_elapsed_p{q}_ms', observed)
        f = filtered[config]
        number(f, 'n_completed', completed)
        number(f, 'completion_rate', completed / 8)
        number(f, 'n_cost_known', cost_n)
        n = no_success[config]
        number(n, 'n_attempted', 5 if config == 'timeout_heavy' else 1)
        number(n, 'n_completed', 0)
        number(n, 'n_correctness_known', 0)
        number(n, 'n_timeout', 4 if config == 'timeout_heavy' else 0)
        number(n, 'n_transport_error', 1)
        unknown(n, 'accuracy_graded_completed')
        for q in ('50', '95'):
            unknown(n, f'success_only_p{q}_ms')
            number(n, f'observed_attempt_elapsed_p{q}_ms',
                   1000 if config == 'timeout_heavy' else 5)


@pytest.fixture(scope='module')
def rendered():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    # Guard is installed in the child kernel, before any notebook code runs.
    guard = nbformat.v4.new_code_cell('''import socket, urllib.request
def denied(*args, **kwargs):
    raise AssertionError("AP685 forbids network/model/live logs")
socket.socket.connect = denied
socket.socket.connect_ex = denied
socket.create_connection = denied
socket.getaddrinfo = denied
urllib.request.urlopen = denied
''')
    nb.cells.insert(0, guard)
    NotebookClient(nb, timeout=120, kernel_name='python3',
                   resources={'metadata': {'path': str(ROOT)}}).execute()
    code = [c for c in nb.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in code)
    assert not [o for c in code for o in c.outputs if o.output_type == 'error']
    htmls = [o.data['text/html'] for c in code for o in c.outputs
             if 'text/html' in o.get('data', {})]
    return nb, htmls


def test_real_rendered_tables(rendered):
    nb, htmls = rendered
    assert_contract(htmls)
    prose = '\n'.join(c.source for c in nb.cells if c.cell_type == 'markdown')
    assert 'right-censored' in prose
    assert 'neither uncensored completion latency' in prose
    assert 'not completion latency' in prose
    assert 'not_reviewed' in prose
    # Failures stay ungraded: no invented routing-label column in rendered tables.
    assert not any(re.search(r'<th>[^<]*(?:routing|label)[^<]*</th>', h, re.I) for h in htmls)


def replace_cell(html, column, config, replacement):
    """Target a real HTML cell by row/column, preserving all other markup."""
    parser = TableParser()
    parser.feed(html)
    index = parser.rows[0].index(column)
    changed = 0

    def mutate(match):
        nonlocal changed
        row = match.group()
        if f'<td>{config}</td>' not in row:
            return row
        cells = list(re.finditer(r'<t[dh]\b[^>]*>.*?</t[dh]>', row, re.S))
        cell = cells[index]
        changed += 1
        return row[:cell.start()] + f'<td>{replacement}</td>' + row[cell.end():]

    result = re.sub(r'<tr\b[^>]*>.*?</tr>', mutate, html, flags=re.S)
    assert changed == 1
    return result


@pytest.mark.parametrize('table,column,config,value', [
    (1, 'success_only_p95_ms', 'timeout_heavy', '20'),
    (1, 'observed_attempt_elapsed_p95_ms', 'reliable', '195'),
    (0, 'elapsed_known / attempts', 'timeout_heavy', '7/7'),
    (0, 'cost_known / attempts', 'timeout_heavy', '4/4'),
    (0, 'total_cost_usd', 'timeout_heavy', '0'),
    (2, 'success_only_p50_ms', 'reliable', '0'),
    (3, 'accuracy_graded_completed', 'timeout_heavy', '0'),
    (3, 'success_only_p50_ms', 'reliable', '0'),
])
def test_html_mutations_are_rejected(rendered, table, column, config, value):
    htmls = list(rendered[1])
    htmls[table] = replace_cell(htmls[table], column, config, value)
    with pytest.raises(AssertionError):
        assert_contract(htmls)
