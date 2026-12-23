"""AP661: reconcile actual saved/fresh HTML cells, never just table presence.

The notebook/harness are unchanged. All fresh exports are redirected in-memory;
this module deliberately does not import the older side-effecting notebook suite.
"""
from contextlib import ExitStack
from copy import deepcopy
from html.parser import HTMLParser
import math
from pathlib import Path
import re
from unittest.mock import patch

import nbformat
from nbclient import NotebookClient
import pytest

from examples import chain_retry_sweep_offline as sweep


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/verify_retry_budget_offline.ipynb'
KEYS = {'rows': ('id', 'config', 'budget'), 'summary': ('config', 'budget'),
        'paired': ('id', 'config', 'from_budget', 'to_budget')}
METRICS = ('correct', 'verify_loops', 'total_calls', 'cost_usd', 'latency_s')


class TableParser(HTMLParser):
    """Read visible cells without pandas' dtype/NA inference hiding regressions."""

    def __init__(self):
        super().__init__()
        self.grid = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        elif tag in ('th', 'td'):
            self.cell = []

    def handle_data(self, text):
        if self.cell is not None:
            self.cell.append(text)

    def handle_endtag(self, tag):
        if tag in ('th', 'td') and self.cell is not None:
            self.row.append(''.join(self.cell).strip())
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.grid.append(self.row)
            self.row = None


def parse_table(html):
    parser = TableParser()
    parser.feed(html)
    header, *body = parser.grid
    assert len(set(header)) == len(header)
    assert all(len(row) == len(header) for row in body)
    return [{k: v for k, v in zip(header, row) if k} for row in body]


def assert_cells(html, expected, keys):
    actual = parse_table(html)
    assert len(actual) == len(expected)
    key = lambda r: tuple(str(r[k]) for k in keys)
    indexed = {key(r): r for r in actual}
    assert len(indexed) == len(actual), 'duplicate visible key'
    assert set(indexed) == {key(r) for r in expected}
    for record in expected:
        shown = indexed[key(record)]
        assert set(shown) == set(record)
        for column, value in record.items():
            text = shown[column]
            context = (key(record), column, text, value)
            if value is None:
                assert text in ('None', 'unknown'), context
            elif isinstance(value, bool):
                assert text == str(value), context
            elif isinstance(value, (float, int)):
                # Notebook display uses six decimals; exports use the same
                # precision. A null, subtotal, sign flip or changed count fails.
                assert math.isclose(float(text), value, rel_tol=0, abs_tol=0.00000051), context
            elif isinstance(value, list):
                # pandas' HTML formatter omits quotes around list strings.
                assert text == '[' + ', '.join(map(str, value)) + ']', context
            else:
                assert text == str(value), context


def expected_pairs(rows):
    lookup = {(r['id'], r['config'], r['budget']): r for r in rows}
    pairs = []
    for case_id, config in sorted({(r['id'], r['config']) for r in rows}):
        for lo, hi in zip(sweep.BUDGETS, sweep.BUDGETS[1:]):
            a, b = (lookup[case_id, config, budget] for budget in (lo, hi))
            pair = dict(id=case_id, config=config, from_budget=lo, to_budget=hi,
                        review_status='not_reviewed')
            for metric in METRICS:
                pair['delta_' + metric] = (None if a[metric] is None or b[metric] is None
                                           else float(b[metric]) - float(a[metric]))
            pairs.append(pair)
    return pairs


def deny(*args, **kwargs):
    raise RuntimeError('AP661 offline guard')


@pytest.fixture(scope='module')
def reference():
    with ExitStack() as stack:
        for target in ('socket.socket.connect', 'socket.getaddrinfo',
                       'socket.create_connection', 'src.chains.chain._default_client_factory'):
            stack.enter_context(patch(target, deny))
        payload = sweep.run_example()
    # Reconcile each reference row with its own tape, not another config/ID.
    for row, run in zip(payload['rows'], payload['runs']):
        assert all(row[k] == run[k] for k in KEYS['rows'])
        ledger = run['ledger']
        assert row['total_calls'] == len(ledger)
        assert row['verify_loops'] == sum(c['step'] == 'verify' for c in ledger)
        for metric in sweep.METRICS:
            values = [c['response'][metric] for c in ledger]
            value = None if any(v is None for v in values) else sum(values)
            assert row[metric] == value
        correct = (None if row['errors'] or run['result']['final_text'] is None else
                   run['result']['final_text'] == 'Đáp án: ' + sweep.GOLD[row['id']])
        assert row['correct'] is correct
    return payload


def html_outputs(nb):
    return [o['data']['text/html'] for c in nb.cells if c.cell_type == 'code'
            for o in c.outputs if 'text/html' in o.get('data', {})]


@pytest.fixture(scope='module')
def fresh(tmp_path_factory):
    output = tmp_path_factory.mktemp('AP661')
    nb = nbformat.read(NOTEBOOK, as_version=4)
    destination = "ROOT / 'data/processed/autopilot/20261222-sol2/artifacts/AP283' / new_report_run('verify-retry-budget').run_id"
    assert sum(destination in c.source for c in nb.cells) == 1
    for c in nb.cells:
        if c.cell_type == 'code':
            c.source = c.source.replace(destination, repr(str(output / 'exports')))
            # Preserve Path type and avoid the original ROOT-relative print.
            c.source = c.source.replace('artifact = ' + repr(str(output / 'exports')),
                                        'artifact = Path(' + repr(str(output / 'exports')) + ')')
            c.source = c.source.replace('artifact.relative_to(ROOT)', 'artifact')
            c.outputs = []
            c.execution_count = None
    bootstrap = f"""
import sys, socket
from contextlib import ExitStack
from unittest.mock import patch
sys.path.insert(0, {str(ROOT)!r})
def ap661_deny(*a, **kw):
    raise RuntimeError('AP661 offline guard')
ap661_guards = ExitStack()
for target in ('socket.socket.connect', 'socket.getaddrinfo', 'socket.create_connection',
               'src.chains.chain._default_client_factory'):
    ap661_guards.enter_context(patch(target, ap661_deny))
"""
    nb.cells.insert(0, nbformat.v4.new_code_cell(bootstrap))
    nb.cells.append(nbformat.v4.new_code_cell("""
# Exercise all four outer guards in this actual kernel, after notebook patches exit.
import src.chains.chain as ap661_chain
with socket.socket() as ap661_socket:
    probes = [lambda: ap661_socket.connect(('127.0.0.1', 1)),
              lambda: socket.getaddrinfo('localhost', 1),
              lambda: socket.create_connection(('127.0.0.1', 1)),
              lambda: ap661_chain._default_client_factory('pro')]
    for probe in probes:
        try:
            probe()
        except RuntimeError as exc:
            assert str(exc) == 'AP661 offline guard'
        else:
            raise AssertionError('offline guard did not block')
# Counterfactual presentation only: never change tape, scoring or retry budget.
ap661_decreasing = rows.copy(deep=True)
mask = (ap661_decreasing['id'] == 'repair') & (ap661_decreasing['config'] == 'C2')
ap661_decreasing.loc[mask, 'correct'] = False
ap661_decreasing.loc[mask & (ap661_decreasing['budget'] == 0), 'correct'] = True
display(paired_deltas(ap661_decreasing))
"""))
    result = NotebookClient(nb, timeout=120, kernel_name='python3',
                            resources={'metadata': {'path': str(ROOT)}}).execute()
    assert all(c.execution_count is not None for c in result.cells if c.cell_type == 'code')
    assert not any(o.output_type == 'error' for c in result.cells if c.cell_type == 'code'
                   for o in c.outputs)
    return result, output / 'exports'


@pytest.mark.parametrize('version', ['saved', 'fresh'])
def test_visible_tables_match_every_tape(version, fresh, reference):
    nb = nbformat.read(NOTEBOOK, as_version=4) if version == 'saved' else fresh[0]
    tables = html_outputs(nb)
    assert len(tables) == (5 if version == 'saved' else 6)
    rows = [dict(**{k: v for k, v in r.items() if k != 'errors'},
                 review_status='not_reviewed') for r in reference['rows']]
    assert len(rows) == 42
    assert_cells(tables[0], reference['summaries'], KEYS['summary'])
    assert_cells(tables[1], rows, KEYS['rows'])
    assert_cells(tables[2], expected_pairs(reference['rows']), KEYS['paired'])
    for html, case_id in zip(tables[3:5], ('stubborn', 'false_accept')):
        assert_cells(html, [r for r in rows if r['id'] == case_id], KEYS['rows'])
    if version == 'fresh':
        for name, expected in (('rows', reference['rows']), ('summary', reference['summaries']),
                               ('paired', expected_pairs(reference['rows']))):
            assert_cells((fresh[1] / (name + '.html')).read_text(), expected, KEYS[name])


def test_coverage_unknowns_and_witnesses(fresh, reference):
    for summary in reference['summaries']:
        assert (summary['n'], summary['scored'], summary['latency_known']) == (7, 5, 5)
        assert summary['accuracy'] == (summary['budget'] + 1) / 5
        assert all(summary[m] is None for m in ('cost_usd', 'cost_per_question', 'latency_s'))
    pairs = expected_pairs(reference['rows'])
    assert len(pairs) == 28
    for config in sweep.CONFIGS:
        for lo, hi in zip(sweep.BUDGETS, sweep.BUDGETS[1:]):
            group = [p for p in pairs if (p['config'], p['from_budget'], p['to_budget']) == (config, lo, hi)]
            assert len(group) == 7
            for metric in ('correct', 'cost_usd', 'latency_s'):
                assert sum(p['delta_' + metric] is not None for p in group) == 5
    for p in pairs:
        if p['id'] == 'stubborn':
            assert (p['delta_correct'], p['delta_total_calls'], p['delta_verify_loops']) == (0, 2, 1)
    for r in reference['rows']:
        if r['id'] == 'false_accept':
            assert r['verify_passed'] is True and r['correct'] is False
    decreasing = deepcopy(reference['rows'])
    for row in decreasing:
        if (row['id'], row['config']) == ('repair', 'C2'):
            row['correct'] = row['budget'] == 0
    expected = expected_pairs(decreasing)
    assert next(p for p in expected if (p['id'], p['config'], p['from_budget']) == ('repair', 'C2', 0))['delta_correct'] == -1
    assert_cells(html_outputs(fresh[0])[-1], expected, KEYS['paired'])


def corrupt_cell(html, column, value):
    """Mutate one actual HTML td, preserving headers and all other cells."""
    headers = list(parse_table(html)[0])
    index = headers.index(column)
    # Display HTML includes a row-index th; count only td cells.
    start = html.index('<tbody>')
    end = html.index('</tr>', start)
    part = html[start:end]
    cells = list(re.finditer(r'<td>.*?</td>', part, re.S))
    cell = cells[index]
    return html[:start] + part[:cell.start()] + f'<td>{value}</td>' + part[cell.end():] + html[end:]


@pytest.mark.parametrize('version', ['saved', 'fresh'])
@pytest.mark.parametrize('kind', ['delta', 'coverage', 'unknown_cost', 'unknown_latency'])
def test_single_visible_cell_mutation_is_detected(version, kind, fresh, reference):
    nb = nbformat.read(NOTEBOOK, as_version=4) if version == 'saved' else fresh[0]
    tables = html_outputs(nb)
    if kind == 'delta':
        html, expected, keys = tables[2], expected_pairs(reference['rows']), KEYS['paired']
        changed = corrupt_cell(html, 'delta_total_calls', '999')
    elif kind == 'coverage':
        html, expected, keys = tables[0], reference['summaries'], KEYS['summary']
        changed = corrupt_cell(html, 'scored', '7')
    else:
        html, expected, keys = tables[0], reference['summaries'], KEYS['summary']
        changed = corrupt_cell(html, 'cost_usd' if kind == 'unknown_cost' else 'latency_s', '0')
    assert changed != html
    with pytest.raises(AssertionError):
        assert_cells(changed, expected, keys)
