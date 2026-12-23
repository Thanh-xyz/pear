"""AP611: independently pin rendered denominators, not just namespace rates."""
import copy
from html.parser import HTMLParser
from pathlib import Path
import re

import pytest


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/error_review_selection_bias_offline.ipynb'
SCENARIOS = ('under_heavy', 'over_heavy', 'low_prevalence', 'shortage')
VALID = 'all_valid_prediction_label_pairs_including_label3'
PACKET = 'all_selected_packet_cases'
SOURCE = 'selected_cases_within_route_and_source'


class TableParser(HTMLParser):
    """Read data cells without pandas NA inference or optional HTML backends."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.headers, self.rows = [], []
        self.section = self.tag = None

    def handle_starttag(self, tag, attrs):
        if tag in ('thead', 'tbody'):
            self.section = tag
        if tag == 'tr':
            self.row = []
        if tag in ('td', 'th'):
            self.tag, self.text = tag, ''

    def handle_data(self, data):
        if self.tag:
            self.text += data

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.tag:
            if self.section == 'thead' or self.tag == 'td':
                self.row.append(self.text.strip())
            self.tag = None
        if tag == 'tr':
            if self.section == 'thead':
                self.headers = self.row[1:]  # pandas' unnamed row index
            elif self.section == 'tbody':
                self.rows.append(self.row)
        if tag in ('thead', 'tbody'):
            self.section = None


def parse_table(html):
    parser = TableParser()
    parser.feed(html)
    assert parser.headers and len(set(parser.headers)) == len(parser.headers)
    assert all(len(row) == len(parser.headers) for row in parser.rows)
    return [dict(zip(parser.headers, row)) for row in parser.rows]


def number(text):
    # Missing is not zero. Preserve even the distinction between NA spellings.
    if text in ('', 'None', 'null', 'NaN', 'nan', '<NA>'):
        return ('missing', text)
    return float(text)


def html_outputs(nb):
    return [''.join(o['data']['text/html']) for c in nb['cells']
            if c['cell_type'] == 'code' for o in c.get('outputs', [])
            if 'text/html' in o.get('data', {})]


def check_rows(html, keys, expected):
    rows = parse_table(html)
    actual = {tuple(row[k] for k in keys): row for row in rows}
    assert len(actual) == len(rows) == len(expected)
    assert actual.keys() == expected.keys()
    for key, values in expected.items():
        for column, value in values.items():
            observed = actual[key][column]
            if isinstance(value, (float, int)):
                assert number(observed) == pytest.approx(value, abs=5.1e-7), (key, column)
            else:
                assert observed == value, (key, column)


def assert_html_oracle(htmls):
    """Fixed fixture counts independent of production helper/notebook tables."""
    assert len(htmls) == 7
    rates, mixes, selected, completion, sources = {}, {}, {}, {}, {}
    counts = ((720, 80, 180, 20, 10), (80, 720, 180, 20, 10),
              (30, 20, 930, 20, 10), (7, 3, 8, 2, 1))
    # Seed-42 selected source composition: over unknown/known, under unknown/known.
    source_counts = ((5, 15, 14, 16), (11, 9, 16, 14),
                     (10, 10, 15, 15), (1, 2, 4, 3))
    for scenario, (under, over, exact, label3, unknown), source_n in zip(
            SCENARIOS, counts, source_counts):
        valid = under + over + exact + label3
        errors = under + over
        selected_n = min(30, under) + min(20, over)
        for metric, numerator in zip(
                ('under_route', 'over_route', 'exact', 'unsolvable_label3',
                 'unknown_excluded', 'under_or_over_route'),
                (under, over, exact, label3, unknown, errors)):
            denominator = valid + unknown if metric == 'unknown_excluded' else valid
            rates[scenario, metric] = dict(
                scope='synthetic_population', numerator=numerator, denominator=denominator,
                denominator_scope='all_input_rows' if metric == 'unknown_excluded' else VALID,
                rate=numerator / denominator)
        for route, available, requested in (('under_route', under, 30), ('over_route', over, 20)):
            n = min(available, requested)
            mixes[scenario, route] = dict(
                scope='synthetic_population_error_mix', numerator=available,
                denominator=errors, denominator_scope='all_population_under_plus_over_cases',
                rate=available / errors)
            selected[scenario, route] = dict(
                scope='selected_packet_only', numerator=n, denominator=selected_n,
                denominator_scope=PACKET, rate=n / selected_n, requested=requested,
                available=available, selected=n, shortfall=requested - n)
        completion[scenario,] = dict(
            n_input=valid + unknown, numerator=0, denominator=selected_n,
            denominator_scope=PACKET, reviewed_rate=0, n_not_reviewed=selected_n)
        for (route, source), n in zip(
                ((r, s) for r in ('over_route', 'under_route')
                 for s in ('<unknown>', 'synthetic')), source_n):
            sources[scenario, route, source] = dict(
                numerator=0, denominator=n, not_reviewed=n,
                reviewed_rate=0, denominator_scope=SOURCE)
    check_rows(htmls[1], ('scenario', 'metric'), rates)
    check_rows(htmls[2], ('scenario', 'metric'), mixes)
    check_rows(htmls[3], ('scenario', 'metric'), selected)
    check_rows(htmls[4], ('scenario',), completion)
    check_rows(htmls[5], ('scenario', 'route', 'source'), sources)
    view = parse_table(htmls[6])
    assert len(view) == 5
    assert all(row['review_status'] == 'not_reviewed' and row['source'] == '<unknown>'
               and row['route'] == 'under_route' for row in view)


@pytest.fixture(scope='module', params=('saved', 'clean_kernel'))
def rendered(request):
    import nbformat
    from nbclient import NotebookClient
    nb = nbformat.read(NOTEBOOK, as_version=4)
    if request.param == 'clean_kernel':
        nb = copy.deepcopy(nb)
        for cell in nb.cells:
            if cell.cell_type == 'code':
                cell.outputs, cell.execution_count = [], None
        guard = """import socket
def _ap611_denied(*args, **kwargs):
    raise AssertionError('AP611: network forbidden')
socket.socket.connect = _ap611_denied
socket.socket.connect_ex = _ap611_denied
socket.create_connection = _ap611_denied
socket.getaddrinfo = _ap611_denied
try:
    socket.create_connection(('127.0.0.1', 9))
except AssertionError:
    pass
else:
    raise AssertionError('network guard inactive')
"""
        nb.cells.insert(0, nbformat.v4.new_code_cell(guard))
        nb = NotebookClient(nb, timeout=120, kernel_name='python3',
                            resources={'metadata': {'path': str(ROOT)}}).execute()
        assert not any(o.output_type == 'error' for c in nb.cells
                       if c.cell_type == 'code' for o in c.outputs)
    return html_outputs(nb)


def test_rendered_population_packet_and_coverage(rendered):
    assert_html_oracle(rendered)


def change_first_cell(html, column, value):
    """Mutate HTML, not parsed records; keep all displayed rates untouched."""
    headers = list(parse_table(html)[0])
    position = headers.index(column)
    prefix, body = html.split('<tbody>', 1)
    seen = -1

    def replace(match):
        nonlocal seen
        seen += 1
        return '<td>' + str(value) + '</td>' if seen == position else match.group()

    return prefix + '<tbody>' + re.sub(r'<td>.*?</td>', replace, body, flags=re.S)


@pytest.mark.parametrize('table,column,value', [
    (1, 'denominator_scope', PACKET),
    (2, 'denominator_scope', PACKET),
    (3, 'denominator_scope', VALID),
    (4, 'denominator_scope', VALID),
    (5, 'denominator_scope', PACKET),
    (1, 'numerator', 30),
    (4, 'numerator', 'NaN'),
    (5, 'numerator', 'null'),
    (5, 'source', 'synthetic'),
])
def test_negative_controls_reject_corrupted_html(rendered, table, column, value):
    corrupted = list(rendered)
    corrupted[table] = change_first_cell(corrupted[table], column, value)
    with pytest.raises(AssertionError):
        assert_html_oracle(corrupted)


def test_swapped_population_packet_denominators_fail_with_unchanged_rates(rendered):
    corrupted = list(rendered)
    corrupted[1] = change_first_cell(corrupted[1], 'denominator', 50)
    corrupted[3] = change_first_cell(corrupted[3], 'denominator', 1000)
    for table in (1, 3):
        assert [r['rate'] for r in parse_table(corrupted[table])] == [
            r['rate'] for r in parse_table(rendered[table])]
    with pytest.raises(AssertionError):
        assert_html_oracle(corrupted)


@pytest.mark.parametrize('missing', ('', 'None', 'null', 'NaN', 'nan', '<NA>'))
def test_numeric_parser_never_coerces_missing_to_zero(missing):
    assert number(missing) == ('missing', missing)
    assert number(missing) != number('0')
