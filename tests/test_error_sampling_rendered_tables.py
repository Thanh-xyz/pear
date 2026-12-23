"""AP663: reconcile actual saved/fresh HTML cells, not just display markers.

The fixture/harness owns sampling rules. This oracle checks the bounded display
contract and independently counts source identities and seed-pair ID overlap.
"""
import copy
from html.parser import HTMLParser
from itertools import combinations
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

from examples.error_sampling_stability_offline import (
    ROUTES, SAMPLERS, SEEDS, compare_sampling,
)


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/error_sampling_stability_offline.ipynb'


class DisplayTable(HTMLParser):
    """Read decoded table cells without pandas NA/sentinel coercion."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.headers, self.rows = [], []
        self.section = self.tag = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag in ('thead', 'tbody'):
            self.section = tag
        if tag == 'tr':
            self.row = []
        if tag in ('td', 'th'):
            self.tag, self.text = tag, []

    def handle_data(self, data):
        if self.tag:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag in ('td', 'th'):
            if self.section == 'thead' or tag == 'td':
                self.row.append(''.join(self.text).strip())
            self.tag = None
        if tag == 'tr':
            if self.section == 'thead':
                self.headers = self.row[1:]  # pandas display index, not a key
            elif self.section == 'tbody':
                self.rows.append(self.row)
        if tag in ('thead', 'tbody'):
            self.section = None

    def frame(self):
        assert self.headers and all(len(r) == len(self.headers) for r in self.rows)
        return pd.DataFrame(self.rows, columns=self.headers)


def html_tables(nb):
    tables = []
    for cell in nb.cells:
        for output in cell.get('outputs', []):
            assert output.output_type != 'error'
            html = output.get('data', {}).get('text/html', '')
            if isinstance(html, list):
                html = ''.join(html)
            if '<table' in html:
                tables.append(html)
    assert len(tables) == 7
    return tables


@pytest.fixture(scope='module')
def rendered():
    saved = nbformat.read(NOTEBOOK, as_version=4)
    fresh = copy.deepcopy(saved)
    for cell in fresh.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    # Installed INSIDE the fresh kernel, not merely in the pytest parent.
    guard = nbformat.v4.new_code_cell('''
import socket
def _ap663_denied(*args, **kwargs):
    raise AssertionError('AP663 network blocked')
socket.create_connection = socket.getaddrinfo = _ap663_denied
socket.socket.connect = socket.socket.connect_ex = _ap663_denied
for _probe in (lambda: socket.getaddrinfo('example.invalid', 443),
               lambda: socket.create_connection(('127.0.0.1', 9)),
               lambda: socket.socket().connect(('127.0.0.1', 9)),
               lambda: socket.socket().connect_ex(('127.0.0.1', 9))):
    try:
        _probe()
    except AssertionError as _error:
        assert str(_error) == 'AP663 network blocked'
    else:
        raise AssertionError('network guard did not block probe')
''')
    fresh.cells.insert(0, guard)
    executed = NotebookClient(
        fresh, timeout=120, kernel_name='python3',
        resources={'metadata': {'path': str(ROOT)}},
    ).execute()
    assert [c.execution_count for c in executed.cells if c.cell_type == 'code'] == list(range(1, 7))
    return {'saved': html_tables(saved), 'fresh': html_tables(executed)}


def assert_display(actual, expected, keys):
    """Compare every displayed cell; float tolerance is HTML's six decimals."""
    assert actual.columns.tolist() == expected.columns.tolist()
    assert len(actual) == len(expected)
    assert not actual.duplicated(keys).any()
    # Keep row order locked too, especially for the head(10) membership preview.
    for column in expected:
        target = expected[column]
        observed = actual[column]
        if pd.api.types.is_bool_dtype(target):
            assert observed.tolist() == target.map(str).tolist(), column
        elif pd.api.types.is_integer_dtype(target):
            assert observed.tolist() == target.map(str).tolist(), column
        elif pd.api.types.is_float_dtype(target):
            assert pd.to_numeric(observed).tolist() == pytest.approx(
                target.tolist(), rel=0, abs=0.00000051), column
        else:
            assert observed.tolist() == [
                'None' if value is None else str(value) for value in target
            ], column


def reconcile(html):
    frames = [DisplayTable(text).frame() for text in html]
    tables = compare_sampling()
    summary, sources, selections = (tables[k] for k in ('summary', 'by_source', 'selections'))
    # Recalculate coverage using the full source identity, not the printable name.
    for index, row in summary.iterrows():
        chosen = selections.loc[
            selections.sampler.eq(row.sampler) & selections.seed.eq(row.seed)
            & selections.route.eq(row.route)]
        eligible = sources.loc[
            sources.sampler.eq(row.sampler) & sources.seed.eq(row.seed)
            & sources.route.eq(row.route) & sources.eligible]
        denominator = len(eligible[['source', 'source_missing']].drop_duplicates())
        covered = len(chosen[['source', 'source_missing']].drop_duplicates())
        assert denominator == {'under_route': 5, 'over_route': 4}[row.route]
        assert row.requested == row.selected == {'under_route': 30, 'over_route': 20}[row.route]
        summary.loc[index, 'source_coverage'] = covered / denominator
        assert row.covered_sources == covered
    assert len(summary) == 20
    assert_display(frames[1], summary, ['sampler', 'seed', 'route'])

    capacity = sources[['route', 'source', 'source_missing', 'available', 'eligible']].drop_duplicates().reset_index(drop=True)
    assert len(capacity) == 12
    assert_display(frames[2], capacity, ['route', 'source', 'source_missing'])
    ineligible = capacity.loc[~capacity.eligible].reset_index(drop=True)
    assert len(ineligible) == 3
    assert_display(frames[3], ineligible, ['route', 'source', 'source_missing'])
    # Explicitly protect None from being conflated with the literal '<missing>'.
    assert set(frames[2].loc[frames[2].source_missing.eq('True'), 'source']) == {'None'}
    assert set(frames[2].loc[frames[2].source.eq('<missing>'), 'source_missing']) == {'False'}

    overlaps = []
    for sampler in SAMPLERS:
        for route in ROUTES:
            for left_seed, right_seed in combinations(SEEDS, 2):
                ids = [set(selections.loc[
                    selections.sampler.eq(sampler) & selections.route.eq(route)
                    & selections.seed.eq(seed), 'id']) for seed in (left_seed, right_seed)]
                intersection, union = len(ids[0] & ids[1]), len(ids[0] | ids[1])
                overlaps.append(dict(sampler=sampler, route=route, left_seed=left_seed,
                                     right_seed=right_seed, intersection=intersection,
                                     union=union, jaccard=intersection / union))
    assert_display(frames[4], pd.DataFrame(overlaps), ['sampler', 'route', 'left_seed', 'right_seed'])

    preview = selections.loc[selections.sampler.eq('ordinary') & selections.seed.eq(SEEDS[0])].head(10).reset_index(drop=True)
    assert len(preview) == 10 < 50  # visible IDs only, not the full default packet
    assert_display(frames[5], preview, ['sampler', 'seed', 'route', 'source', 'source_missing', 'id'])
    assert selections.review_status.eq('not_reviewed').all()
    accounting = pd.DataFrame([dict(selection_rows_across_runs=len(selections),
        unique_fixture_ids_selected=selections.id.nunique(), human_review_completed=0,
        status='not_reviewed')])
    assert_display(frames[6], accounting, ['status'])


@pytest.mark.parametrize('version', ['saved', 'fresh'])
def test_rendered_tables_match_fixture(rendered, version):
    reconcile(rendered[version])


@pytest.mark.parametrize('version', ['saved', 'fresh'])
@pytest.mark.parametrize('table,column,replacement', [
    (1, 'eligible_sources', '6'),
    (1, 'source_coverage', '0.99'),
    (2, 'source_missing', 'True'),
    (4, 'jaccard', '0.999999'),
    (5, 'id', 'synthetic-not-displayed'),
    (6, 'human_review_completed', '50'),
])
def test_html_cell_mutation_is_detected(rendered, version, table, column, replacement):
    mutated = list(rendered[version])
    frame = DisplayTable(mutated[table]).frame()
    assert frame.loc[0, column] != replacement
    frame.loc[0, column] = replacement
    # Mutate an in-memory HTML copy; leave notebook and harness bytes untouched.
    mutated[table] = frame.to_html()
    with pytest.raises(AssertionError):
        reconcile(mutated)
