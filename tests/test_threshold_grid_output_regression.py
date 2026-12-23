"""AP618: validate exported HTML and scatter at PNG serialization, offline.

The locked fixture's switching score is 0.2, not the brief's 0.25. Do not
change scores/thresholds to manufacture that requested (impossible) witness.
"""
import ast
from copy import deepcopy
import hashlib
from html.parser import HTMLParser
import math
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

from examples import threshold_grid_completeness_offline as harness

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/threshold_grid_completeness_offline.ipynb'
IDS = tuple(f'synthetic-{i:03d}' for i in range(4))
POLICIES = {(0, 0, 0, 0), (0, 0, 1, 0), (1, 0, 1, 0),
            (2, 0, 1, 0), (2, 2, 1, 0)}
SPARSE = {(0, 0, 0, 0), (2, 0, 1, 0), (2, 2, 1, 0)}

# Installed after kernel transport startup; no parent monkeypatch assumption.
BOOTSTRAP = r'''
import socket
def _deny(*args, **kwargs):
    raise AssertionError('AP618 network forbidden')
for _name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    setattr(socket.socket, _name, _deny)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex'):
    setattr(socket, _name, _deny)
try:
    socket.create_connection(('127.0.0.1', 9))
except AssertionError:
    pass
else:
    raise AssertionError('network guard inactive')
from matplotlib.figure import Figure
from IPython.core.pylabtools import print_figure
_exported_figures = []
def _png_at_export(fig):
    _exported_figures.append([
        dict(collections=[dict(label=c.get_label(), offsets=c.get_offsets().tolist())
                          for c in ax.collections],
             lines=[dict(label=l.get_label(), x=list(l.get_xdata()),
                         y=list(l.get_ydata())) for l in ax.lines],
             xlabel=ax.get_xlabel(), ylabel=ax.get_ylabel()) for ax in fig.axes])
    return print_figure(fig, fmt='png')
get_ipython().display_formatter.formatters['image/png'].for_type(Figure, _png_at_export)
'''


class TableParser(HTMLParser):
    """Single-header pandas HTML; preserve literal IDs, tuples, hex and nulls."""

    def __init__(self):
        super().__init__()
        self.headers, self.rows = [], []
        self.head = self.cell = False

    def handle_starttag(self, tag, attrs):
        if tag == 'thead':
            self.head = True
        if tag == 'tr':
            self.row = []
        if tag in ('th', 'td'):
            self.cell, self.text, self.kind = True, '', tag

    def handle_data(self, text):
        if self.cell:
            self.text += text

    def handle_endtag(self, tag):
        if tag in ('th', 'td'):
            if self.head or self.kind == 'td':
                self.row.append(self.text.strip())
            self.cell = False
        if tag == 'tr':
            if self.head:
                self.headers = self.row[1:]
            elif self.row:
                assert len(self.row) == len(self.headers), 'truncated HTML'
                self.rows.append(dict(zip(self.headers, self.row)))
        if tag == 'thead':
            self.head = False


def output_tables(nb):
    tables = []
    for cell in nb.cells:
        for output in cell.get('outputs', []):
            assert output.output_type != 'error'
            html = output.get('data', {}).get('text/html', '')
            if '<table' in html:
                parser = TableParser()
                parser.feed(html)
                tables.append(parser.rows)
    assert len(tables) == 4
    return tables


def table_with(tables, column):
    matches = [rows for rows in tables if rows and column in rows[0]]
    assert len(matches) == 1
    return matches[0]


def keyed(rows, keys):
    result = {tuple(r[k] for k in keys): r for r in rows}
    assert len(result) == len(rows), 'duplicate HTML key'
    return result


def metrics(vector):
    # Lookup by literal ID, independent of HTML order and selection helper.
    frame = harness.build_fixture().set_index('id')
    accuracy = sum(bool(frame.loc[i, f'correct_{harness.TIERS[t]}'])
                   for i, t in zip(IDS, vector)) / 4
    cost = sum(frame.loc[i, f'cost_usd_{harness.TIERS[t]}']
               for i, t in zip(IDS, vector)) / 4
    return accuracy, cost


def assert_metrics(row, vector):
    accuracy, cost = metrics(vector)
    assert float(row['accuracy']) == accuracy
    assert float(row['cost_mean_usd']) == pytest.approx(cost, abs=5e-7)
    assert float(row['cost_per_1k_usd']) == pytest.approx(cost * 1000)


def assert_html(tables):
    policies = next(
        rows for rows in tables if 'grid' in rows[0] and 'constraint' not in rows[0]
        and 'accuracy' in rows[0])
    dispatch = table_with(tables, IDS[0])
    by_policy = keyed(policies, ('grid', 'dispatch'))
    by_dispatch = keyed(dispatch, ('grid', 'dispatch'))
    assert by_policy.keys() == by_dispatch.keys()
    assert len(policies) == 8
    for grid, expected in (('reference', POLICIES), ('sparse', SPARSE)):
        actual = {ast.literal_eval(r['dispatch']) for r in policies if r['grid'] == grid}
        assert actual == expected
        for key, row in by_policy.items():
            if key[0] != grid:
                continue
            vector = ast.literal_eval(row['dispatch'])
            assert_metrics(row, vector)
            for sample_id, tier in zip(IDS, vector):
                assert by_dispatch[key][sample_id] == harness.TIERS[tier]
    assert SPARSE < POLICIES
    selected = keyed(table_with(tables, 'constraint'), ('grid', 'constraint'))
    assert set(selected) == {(g, c) for g in ('reference', 'sparse')
                             for c in ('budget', 'target')}
    for key, row in selected.items():
        feasible = key != ('sparse', 'target')
        assert row['feasible'] == str(feasible), 'feasible mismatch'
        assert int(row['policy_count']) == (5 if key[0] == 'reference' else 3)
        if feasible:
            vector = (1, 0, 1, 0) if key[0] == 'reference' else (2, 0, 1, 0)
            assert tuple(ast.literal_eval(row['dispatch'])) == vector
            assert_metrics(row, vector)
            assert float(row['cost_per_1k_usd']) <= 3
            if key[1] == 'target':
                assert float(row['accuracy']) >= .95
        else:
            assert row['dispatch'] == 'None'
            assert all(row[k] == 'NaN' for k in
                       ('accuracy', 'cost_mean_usd', 'cost_per_1k_usd'))
    boundaries = keyed(table_with(tables, 'threshold_hex'), ('threshold_hex', 'kind'))
    frame = harness.build_fixture().set_index('id')
    expected_keys = set()
    for score in set(frame.filter(like='score_').to_numpy().ravel()):
        for kind in ('score', 'nextafter') if score < 1 else ('score',):
            threshold = float(score) if kind == 'score' else math.nextafter(float(score), math.inf)
            key = (threshold.hex(), kind)
            expected_keys.add(key)
            row = boundaries[key]
            assert float(row['score']) == score
            assert float(row['threshold_repr']) == threshold
            vector = tuple(next((j for j, tier in enumerate(harness.TIERS)
                                 if frame.loc[i, f'score_{tier}'] >= threshold), 2)
                           for i in IDS)
            assert ast.literal_eval(row['dispatch']) == vector
            assert_metrics(row, vector)
    assert set(boundaries) == expected_keys and len(boundaries) == 15
    assert ast.literal_eval(boundaries[(.2.hex(), 'score')]['dispatch']) == (0, 0, 1, 0)
    assert ast.literal_eval(boundaries[(math.nextafter(.2, math.inf).hex(), 'nextafter')]['dispatch']) == (1, 0, 1, 0)


@pytest.fixture(scope='module')
def clean_export(tmp_path_factory):
    before = hashlib.sha256(NOTEBOOK.read_bytes()).hexdigest()
    nb = nbformat.read(NOTEBOOK, 4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(
        f'AP388_REPO_ROOT = {str(ROOT)!r}\n' + BOOTSTRAP))
    nb.cells.append(nbformat.v4.new_code_cell(
        "display({'application/json': _exported_figures}, raw=True)"))
    nb = NotebookClient(nb, timeout=120, kernel_name='python3', resources={
        'metadata': {'path': str(tmp_path_factory.mktemp('threshold-export'))}}).execute()
    assert hashlib.sha256(NOTEBOOK.read_bytes()).hexdigest() == before
    assert sum('image/png' in o.get('data', {}) for c in nb.cells
               for o in c.get('outputs', [])) == 1
    return output_tables(nb), nb.cells[-1].outputs[0].data['application/json']


def test_clean_kernel_html(clean_export):
    assert_html(clean_export[0])


def test_saved_html():
    assert_html(output_tables(nbformat.read(NOTEBOOK, 4)))


def test_html_oracle_is_row_order_independent(clean_export):
    assert_html([list(reversed(rows)) for rows in clean_export[0]])


def test_scatter_at_png_export_matches_html_by_policy(clean_export):
    tables, figures = clean_export
    assert len(figures) == len(figures[0]) == 1
    ax = figures[0][0]
    policies = next(rows for rows in tables if 'grid' in rows[0]
                    and 'accuracy' in rows[0] and 'constraint' not in rows[0])
    assert len(ax['collections']) == 2
    for collection in ax['collections']:
        grid = collection['label'].split(':')[0]
        rows = [r for r in policies if r['grid'] == grid]
        assert collection['label'] == f'{grid}: {len(rows)} policies'
        expected = sorted((float(r['cost_per_1k_usd']), float(r['accuracy'])) for r in rows)
        actual = sorted(map(tuple, collection['offsets']))
        assert len(actual) == len(expected)
        for point, oracle in zip(actual, expected):
            assert point == pytest.approx(oracle)
    assert len(ax['lines']) == 2
    budget, target = ax['lines']
    assert budget['x'] == [3, 3] and 'USD/1000' in budget['label']
    assert target['y'] == [.95, .95] and '0.95' in target['label']
    assert 'USD/1000' in ax['xlabel'] and '/ 4' in ax['ylabel']


@pytest.mark.parametrize('mutation', ['feasible', 'boundary_merge'])
def test_rendered_negative_controls(clean_export, mutation):
    tables = deepcopy(clean_export[0])
    if mutation == 'feasible':
        rows = table_with(tables, 'constraint')
        next(r for r in rows if r['feasible'] == 'False')['feasible'] = 'True'
    else:
        rows = table_with(tables, 'threshold_hex')
        rows.remove(next(r for r in rows if r['threshold_hex'] ==
                         math.nextafter(.2, math.inf).hex()))
    with pytest.raises((AssertionError, KeyError)):
        assert_html(tables)


def test_brief_point_025_is_not_a_fixture_boundary():
    frame = harness.build_fixture()
    router = harness.FixtureRouter(frame)
    assert router.route(frame.question, .25) == [1, 0, 1, 0]
    assert router.route(frame.question, math.nextafter(.25, math.inf)) == [1, 0, 1, 0]
