"""AP608: keyed oracles for visible HTML, not notebook namespace/JSON markers."""
from collections import defaultdict
from copy import deepcopy
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
import re

import nbformat
from nbclient import NotebookClient
import pytest

from examples import llm_fewshot_order_offline as harness

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/llm_fewshot_order_offline.ipynb'

# Installed in the kernel, after ZMQ startup, before any notebook code. Parent
# monkeypatches do not protect a child kernel. AF_UNIX remains usable by runtime.
GUARD = '''
import socket
from unittest.mock import patch
from src.routers import llm_router
from src.chains import chain
def _ap608_forbidden(*args, **kwargs):
    raise AssertionError('AP608 network/default client forbidden')
_ap608_connect = socket.socket.connect
def _ap608_guarded_connect(sock, address):
    if sock.family in (socket.AF_INET, socket.AF_INET6):
        return _ap608_forbidden()
    return _ap608_connect(sock, address)
socket.socket.connect = _ap608_guarded_connect
socket.socket.connect_ex = _ap608_forbidden
socket.create_connection = _ap608_forbidden
socket.getaddrinfo = _ap608_forbidden
llm_router._default_client_factory = _ap608_forbidden
chain._default_client_factory = _ap608_forbidden
'''


class Table(HTMLParser):
    """Keep visible cells as strings, including the index and pivot header."""
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.head, self.body = [], []
        self.section = None
        self.cell = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag in ('thead', 'tbody'):
            self.section = tag
        elif tag == 'tr':
            self.row = []
        elif tag in ('td', 'th'):
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.cell is not None:
            self.row.append(''.join(self.cell).strip())
            self.cell = None
        elif tag == 'tr':
            (self.head if self.section == 'thead' else self.body).append(self.row)


def tables(nb):
    return [Table(''.join(o['data']['text/html']))
            for c in nb.cells if c.cell_type == 'code'
            for o in c.get('outputs', []) if 'text/html' in o.get('data', {})]


def keyed(table, keys):
    columns = table.head[0][1:]
    assert len(set(columns)) == len(columns)
    rows = []
    for cells in table.body:
        assert len(cells) == len(columns) + 1
        rows.append(dict(zip(columns, cells[1:], strict=True)))
    result = {tuple(r[k] for k in keys): r for r in rows}
    assert len(result) == len(rows), 'duplicate visible keys'
    return result


def assert_rows(table, expected, keys):
    actual = keyed(table, keys)
    expected = {tuple(str(r[k]) for k in keys): {k: str(v) for k, v in r.items()}
                for r in expected}
    assert actual == expected


def assert_html(nb, oracle):
    members, pivot, transitions, observations, summary, filtered = tables(nb)
    assert_rows(members, [{**e, 'example_sha256': harness.digest(e),
                           'review_status': 'not_reviewed'}
                          for e in harness.EXAMPLES], ('id',))
    assert pivot.head == [['order', *harness.ORDERS], ['position_1based', '', '', '']]
    assert pivot.body == [[str(i + 1), *[oracle['example_ids_by_order'][o][i]
                                      for o in harness.ORDERS]] for i in range(6)]
    paired = [{k: v for k, v in r.items() if k not in ('overhead', 'baseline_overhead')}
              | {'review_status': 'not_reviewed'} for r in oracle['paired']]
    assert_rows(transitions, paired, ('mode', 'order', 'id'))
    assert_rows(filtered, [r for r in paired if r['id'] == 'q-a'], ('mode', 'order', 'id'))
    columns = ('mode', 'order', 'id', 'difficulty', 'tier', 'fallback', 'parse_error', 'error')
    assert_rows(observations, [{k: r[k] for k in columns} for r in oracle['observations']],
                ('mode', 'order', 'id'))
    groups = defaultdict(list)
    for r in oracle['paired']:
        groups[r['mode'], r['order']].append(r)
    visible = keyed(summary, ('mode', 'order'))
    assert visible.keys() == groups.keys()
    for key, rows in groups.items():
        row = visible[key]
        changed = sum(r['changed'] for r in rows)
        assert row['changed'] == str(changed)
        assert row['n_pairs'] == str(len(rows))
        fraction = Decimal(row['changed_fraction'])
        # Half a unit in the last displayed decimal place; never relative tol.
        tolerance = Decimal(5).scaleb(fraction.as_tuple().exponent - 1)
        assert abs(fraction - Decimal(changed) / len(rows)) <= tolerance


@pytest.fixture(scope='module')
def oracle():
    return harness.run_experiment()


@pytest.fixture(scope='module')
def clean():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


@pytest.mark.parametrize('output', ['saved', 'clean'])
def test_html_oracle(output, request, oracle):
    nb = nbformat.read(NOTEBOOK, as_version=4) if output == 'saved' else request.getfixturevalue('clean')
    assert_html(nb, oracle)


@pytest.mark.parametrize('mutation', ['pivot_ids', 'fallback', 'baseline_fallback',
                                     'hash', 'changed', 'n_pairs', 'changed_fraction'])
def test_html_negative_controls(mutation, oracle):
    nb = nbformat.read(NOTEBOOK, as_version=4)
    before = deepcopy(nb)
    outputs = [o for c in nb.cells if c.cell_type == 'code'
               for o in c.get('outputs', []) if 'text/html' in o.get('data', {})]
    index = {'pivot_ids': 1, 'fallback': 2, 'baseline_fallback': 2,
             'hash': 0, 'changed': 4, 'n_pairs': 4, 'changed_fraction': 4}[mutation]
    html = ''.join(outputs[index]['data']['text/html'])
    if mutation == 'pivot_ids':
        html = html.replace('synthetic-train-1', 'SWAP').replace(
            'synthetic-train-2', 'synthetic-train-1').replace('SWAP', 'synthetic-train-2')
    else:
        table = Table(html)
        column = {'hash': 'example_sha256'}.get(mutation, mutation)
        col = table.head[0].index(column)
        old = table.body[0][col]
        new = {'hash': '0' * 64, 'changed_fraction': '0.5', 'n_pairs': '5',
               'changed': '1'}.get(mutation, 'True')
        # Change exactly the selected cell, leaving JSON/text/plain untouched.
        body_start = html.index('<tbody>')
        first_row_end = html.index('</tr>', body_start)
        row = html[body_start:first_row_end]
        positions = list(re.finditer(r'<td>.*?</td>', row, re.S))
        cell = positions[col - 1]
        assert row[cell.start():cell.end()] == f'<td>{old}</td>'
        html = (html[:body_start + cell.start()] + f'<td>{new}</td>'
                + html[body_start + cell.end():])
    outputs[index]['data']['text/html'] = html
    assert [len(t.body) for t in tables(nb)] == [len(t.body) for t in tables(before)]
    for orig, changed in zip(before.cells, nb.cells, strict=True):
        for a, b in zip(orig.get('outputs', []), changed.get('outputs', []), strict=True):
            assert {k: v for k, v in a.get('data', {}).items() if k != 'text/html'} == {
                k: v for k, v in b.get('data', {}).items() if k != 'text/html'}
    with pytest.raises(AssertionError):
        assert_html(nb, oracle)
