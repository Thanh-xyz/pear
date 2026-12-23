"""AP665: semantic checks of saved and freshly rendered synthetic HTML only.

No notebook rewrite, fitting, real data, or best-bin selection. Numeric
tolerances reflect pandas' six-decimal HTML, not production metric tolerance.
"""
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re

import nbformat
from nbclient import NotebookClient
import pytest

from examples.calibration_binning_sensitivity_offline import run_control


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/calibration_binning_sensitivity_offline.ipynb'
SUMMARY_COLUMNS = {
    'n_bins', 'n_total', 'n_valid', 'n_skipped', 'ece', 'mce', 'brier',
    'input_sha256', 'count_sum', 'coverage_valid_over_total', 'nonempty_bins',
    'prediction_sha256',
}
BIN_COLUMNS = {
    'n_bins', 'bin_index', 'lower', 'upper', 'count', 'mean_pred', 'frac_pos', 'abs_gap',
}
INPUT_HASH = 'abb8830f62112383ad6a2682f9058a6cca820cb520471f3bb193636011351437'
PREDICTION_HASH = sha256(json.dumps(
    [0.0, 0.25, 0.5, 0.75, 1.0, 0.375], separators=(',', ':'),
    allow_nan=False).encode()).hexdigest()


class Table(HTMLParser):
    """Extract labeled pandas cells, without CSS IDs or output positions."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.headers, self.rows = [], []
        self.section = self.cell = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag in ('thead', 'tbody'):
            self.section = tag
        elif tag == 'tr':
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
        elif tag == 'tr':
            if self.section == 'thead':
                self.headers = self.row
            elif self.section == 'tbody':
                self.rows.append(self.row)
        elif tag in ('thead', 'tbody'):
            self.section = None

    def records(self):
        assert self.headers and self.headers[0] == ''
        columns = self.headers[1:]
        assert len(set(columns)) == len(columns)
        assert self.rows and all(len(row) == len(self.headers) for row in self.rows)
        return [dict(zip(columns, row[1:])) for row in self.rows]


def extract(notebook):
    code = [cell for cell in notebook.cells if cell.cell_type == 'code']
    assert all(cell.execution_count is not None for cell in code)
    assert not any(o.output_type == 'error' for c in code for o in c.outputs)
    html = [o.data['text/html'] for c in code for o in c.outputs
            if 'text/html' in o.get('data', {})]
    provenance = json.loads(''.join(
        o.text for c in code for o in c.outputs if o.output_type == 'stream'))
    return html, provenance


@pytest.fixture(scope='module')
def notebook_outputs(tmp_path_factory):
    before = NOTEBOOK.read_bytes()
    saved = nbformat.reads(before.decode(), as_version=4)
    fresh = nbformat.reads(before.decode(), as_version=4)
    for cell in fresh.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    # Network denial runs INSIDE the new kernel, leaving nbclient's local
    # kernel transport alone. No state/outputs are inherited from saved cells.
    guard = f"""import socket
def denied(*args, **kwargs):
    raise AssertionError('Network forbidden in AP665 synthetic regression')
socket.socket.connect = denied
socket.socket.connect_ex = denied
socket.create_connection = denied
socket.getaddrinfo = denied
AP300_REPO_ROOT = {str(ROOT)!r}
"""
    fresh.cells.insert(0, nbformat.v4.new_code_cell(guard))
    workdir = tmp_path_factory.mktemp('ap665-clean-kernel')
    try:
        executed = NotebookClient(
            fresh, timeout=120, kernel_name='python3',
            resources={'metadata': {'path': str(workdir)}},
        ).execute()
        assert not list(workdir.iterdir()), 'Notebook must not export artifacts'
        return {'saved': extract(saved), 'fresh': extract(executed)}
    finally:
        assert NOTEBOOK.read_bytes() == before, 'Never rewrite the notebook'


@pytest.fixture(params=['saved', 'fresh'])
def rendered(request, notebook_outputs):
    return notebook_outputs[request.param]


def indexed(rows, keys):
    result = {tuple(int(row[k]) for k in keys): row for row in rows}
    assert len(result) == len(rows), 'Duplicate displayed identity'
    return result


def displayed_hash(shown, expected):
    # pandas intentionally abbreviates strings; full digests are also checked
    # against the untruncated JSON provenance emitted by this same execution.
    if shown.endswith('...'):
        assert len(shown[:-3]) >= 40 and expected.startswith(shown[:-3])
    else:
        assert shown == expected


def validate_tables(html, provenance):
    tables = {}
    for text in html:
        table = Table(text)
        schema = frozenset(table.headers[1:])
        assert schema in (SUMMARY_COLUMNS, BIN_COLUMNS), 'Unexpected table schema'
        assert schema not in tables, 'Duplicate table schema'
        tables[schema] = table.records()
    assert set(tables) == {frozenset(SUMMARY_COLUMNS), frozenset(BIN_COLUMNS)}, 'Missing table'
    assert provenance['input_sha256'] == INPUT_HASH
    assert provenance['prediction_sha256'] == PREDICTION_HASH
    assert provenance['synthetic_only'] is True
    assert provenance['review_status'] == 'not_reviewed'
    reference = run_control()
    assert provenance['fixture'] == reference['manifest']['fixture']
    summary = indexed(tables[frozenset(SUMMARY_COLUMNS)], ('n_bins',))
    bins = indexed(tables[frozenset(BIN_COLUMNS)], ('n_bins', 'bin_index'))
    assert set(summary) == {(1,), (2,), (4,), (8,)}
    assert set(bins) == {(n, i) for n in (1, 2, 4, 8) for i in range(n)}
    empty = []
    for run, ece in zip(reference['runs'], (.1, .2, .3, .3)):
        n = run['n_bins']
        row = summary[n,]
        for key, expected in dict(n_total=6, n_valid=5, n_skipped=1, count_sum=5).items():
            assert int(row[key]) == expected, (n, key)
        assert float(row['coverage_valid_over_total']) == pytest.approx(5 / 6, abs=5e-7)
        assert float(row['ece']) == pytest.approx(ece, abs=5e-7)
        assert float(row['brier']) == pytest.approx(.175, abs=5e-7)
        assert float(row['mce']) == pytest.approx(run['mce'], abs=5e-7)
        displayed_hash(row['input_sha256'], INPUT_HASH)
        displayed_hash(row['prediction_sha256'], PREDICTION_HASH)
        count_sum, occupied, weighted_gap = 0, 0, 0.0
        for i, expected in enumerate(run['bins']):
            shown = bins[n, i]
            count = int(shown['count'])
            assert count == expected['count'], (n, i, 'count')
            count_sum += count
            for key in ('lower', 'upper'):
                assert float(shown[key]) == pytest.approx(expected[key], abs=5e-7)
            if count == 0:
                empty.append((n, i))
                assert [shown[k] for k in ('mean_pred', 'frac_pos', 'abs_gap')] == ['null'] * 3
            else:
                occupied += 1
                for key in ('mean_pred', 'frac_pos', 'abs_gap'):
                    assert float(shown[key]) == pytest.approx(expected[key], abs=5e-7)
                # Independent ECE reconstruction from HTML, not run['ece'].
                gap = abs(float(shown['mean_pred']) - float(shown['frac_pos']))
                assert float(shown['abs_gap']) == pytest.approx(gap, abs=1e-6)
                weighted_gap += count * gap
        assert count_sum == int(row['count_sum']) == int(row['n_valid'])
        assert occupied == int(row['nonempty_bins'])
        assert weighted_gap / count_sum == pytest.approx(float(row['ece']), abs=1e-6)
    assert empty == [(8, 1), (8, 3), (8, 5)]


def test_saved_and_new_html_semantics(rendered):
    validate_tables(*rendered)


def test_table_output_order_is_not_identity(rendered):
    html, provenance = rendered
    validate_tables(list(reversed(html)), provenance)


def corrupt_cell(html, column, value, row_number=0):
    table = Table(html)
    column_number = table.headers[1:].index(column)
    body = re.search(r'<tbody>(.*?)</tbody>', html, re.S)
    row = list(re.finditer(r'<tr\b[^>]*>.*?</tr>', body.group(1), re.S))[row_number]
    cell = list(re.finditer(r'<td\b[^>]*>(.*?)</td>', row.group(), re.S))[column_number]
    start = body.start(1) + row.start() + cell.start(1)
    end = body.start(1) + row.start() + cell.end(1)
    return html[:start] + value + html[end:]


@pytest.mark.parametrize('column,value,row_number', [
    ('count', '99', 0), ('ece', '0.9', 0), ('mean_pred', '0', 8),
    ('prediction_sha256', 'wrong', 0),
])
def test_one_corrupt_html_cell_fails(rendered, column, value, row_number):
    html, provenance = rendered
    mutated = list(html)
    target = next(i for i, text in enumerate(html) if column in Table(text).headers)
    mutated[target] = corrupt_cell(html[target], column, value, row_number)
    assert mutated != html
    with pytest.raises(AssertionError):
        validate_tables(mutated, provenance)


@pytest.mark.parametrize('missing_schema', [SUMMARY_COLUMNS, BIN_COLUMNS])
def test_missing_table_fails(rendered, missing_schema):
    html, provenance = rendered
    incomplete = [text for text in html if set(Table(text).headers[1:]) != missing_schema]
    with pytest.raises(AssertionError, match='Missing table'):
        validate_tables(incomplete, provenance)
