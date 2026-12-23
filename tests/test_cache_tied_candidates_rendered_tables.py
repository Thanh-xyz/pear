"""AP672: clean offline execution, reader-visible HTML and live plot artists.

No fixed tied winner: the unchanged harness is evaluated on this platform.
"""
from html.parser import HTMLParser
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import numpy as np
import pandas as pd
import pytest

from examples import cache_tied_candidates_offline as harness
from src.cache import SemanticCache

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/cache_tied_candidates_offline.ipynb"


class TableParser(HTMLParser):
    """Parse actual MIME table cells, retaining strings (especially answer/ID)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def parse_table(html):
    parser = TableParser()
    parser.feed(html)
    header, *rows = parser.rows
    assert header[0] == ""  # pandas index, not a data column
    assert all(len(row) == len(header) for row in rows), "truncated HTML table"
    return pd.DataFrame([row[1:] for row in rows], columns=header[1:])


def rendered_tables(nb):
    return [parse_table(o["data"]["text/html"])
            for c in nb.cells if c.cell_type == "code" for o in c.outputs
            if "text/html" in o.get("data", {})]


def assert_table(actual, expected, keys):
    """Compare by semantic keys, not pandas index or incidental display order."""
    assert list(actual.columns) == list(expected.columns)
    assert len(actual) == len(expected)
    assert not actual.duplicated(keys).any()
    assert set(map(tuple, actual[keys].values)) == set(map(tuple, expected[keys].values))
    actual = actual.set_index(keys).sort_index()
    expected = expected.set_index(keys).sort_index()
    for column in expected:
        if pd.api.types.is_numeric_dtype(expected[column]) and not pd.api.types.is_bool_dtype(expected[column]):
            values = actual[column].replace('NaN', np.nan)
            np.testing.assert_allclose(pd.to_numeric(values), expected[column],
                                       rtol=0, atol=5e-6, equal_nan=True)
        else:
            assert actual[column].tolist() == expected[column].map(str).tolist(), column


def expected_tables():
    fixture = harness.fixture_cases()
    result = harness.run_example()
    candidates = pd.DataFrame([
        dict(case=case['id'], entry_id=e['id'], text=e['text'], answer=e['answer'],
             vector=str(e['vector']),
             cosine=harness.reference_abstain([e], fixture['query'], 0)['similarity'],
             review_status='not_reviewed')
        for case in fixture['cases'] for e in case['entries']])
    obs = pd.DataFrame(result['observations'])
    obs['insertion_display'] = obs.insertion_order.map(' → '.join)
    obs = obs[['case', 'theta', 'insertion_display', 'selected_entry', 'answer',
               'similarity', 'match_type', 'hit', 'outcome']]
    order = obs[obs.case.eq('conflicting_tie')].drop(columns=['case', 'match_type', 'hit'])
    exact = []
    entries = fixture['cases'][0]['entries']
    for theta in fixture['thresholds']:
        for insertion in (entries, entries[::-1]):
            cache = SemanticCache(threshold=theta, require_same_numbers=True)
            for entry in insertion:
                cache.put(entry['text'], entry['answer'], 'local', embedding=entry['vector'],
                          metadata={'id': entry['id']})
            hit = cache.get(entries[0]['text'], embedding=entries[0]['vector'])
            assert hit.hit and hit.match_type == 'exact'
            assert hit.entry.metadata['id'] == 'sum' and hit.entry.answer == '11'
            exact.append(dict(theta=theta,
                              insertion_order='[' + ', '.join(e['id'] for e in insertion) + ']',
                              selected_entry=hit.entry.metadata['id'], answer=hit.entry.answer,
                              similarity=hit.similarity, match_type=hit.match_type, hit=hit.hit))
    return [candidates, obs, order, pd.DataFrame(result['rows']), pd.DataFrame(exact)]


KEYS = [('case', 'entry_id'), ('case', 'theta', 'insertion_display'),
        ('theta', 'insertion_display'), ('case', 'theta', 'policy'),
        ('theta', 'insertion_order')]


def check_tables(tables):
    expected = expected_tables()
    assert len(tables) == len(expected) == 5
    for actual, target, keys in zip(tables, expected, KEYS):
        actual = actual.copy()
        # Normalize theta keys numerically; HTML rounds 0.9 to 0.90.
        if 'theta' in actual:
            actual['theta'] = pd.to_numeric(actual.theta)
        assert_table(actual, target, list(keys))


@pytest.fixture(scope='module')
def clean_run(tmp_path_factory):
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    # Kernel-only guard: ZMQ startup has already completed. No external service
    # is needed. Fail fast even if a future cell accidentally adds network IO.
    nb.cells.insert(0, nbformat.v4.new_code_cell('''
import socket
def _ap672_no_network(*args, **kwargs):
    raise AssertionError("AP672 offline regression forbids network access")
socket.socket.connect = _ap672_no_network
socket.socket.connect_ex = _ap672_no_network
socket.create_connection = _ap672_no_network
socket.getaddrinfo = _ap672_no_network
'''))
    nb.cells.append(nbformat.v4.new_code_cell('''
# Inspect the actual artists left by the notebook, not intended input arrays.
artists = []
for ax in fig.axes:
    artists.append(dict(title=ax.get_title(), xlabel=ax.get_xlabel(),
        ylabel=ax.get_ylabel(), ylim=list(ax.get_ylim()),
        ticks=[t.get_text() for t in ax.get_xticklabels()],
        legend=[t.get_text() for t in ax.get_legend().get_texts()],
        bars=[dict(label=c.get_label(), heights=[float(p.get_height()) for p in c],
                   centers=[float(p.get_x()+p.get_width()/2) for p in c],
                   bottoms=[float(p.get_y()) for p in c]) for c in ax.containers]))
print('AP672_ARTISTS_JSON=' + json.dumps(artists, allow_nan=False))
'''))
    NotebookClient(nb, timeout=120, kernel_name='python3',
                   resources={'metadata': {'path': str(ROOT)}}).execute()
    nbformat.validate(nb)
    assert not any(o.output_type == 'error' for c in nb.cells if c.cell_type == 'code'
                   for o in c.outputs)
    path = tmp_path_factory.mktemp('AP672') / 'executed.ipynb'
    nbformat.write(nb, path)
    return nb


def test_clean_kernel_reader_visible_tables(clean_run):
    check_tables(rendered_tables(clean_run))


def test_saved_reader_visible_tables():
    check_tables(rendered_tables(nbformat.read(NOTEBOOK, as_version=4)))


def test_plot_artist_counts_match_reconciled_html(clean_run):
    tables = rendered_tables(clean_run)
    check_tables(tables)
    summary = tables[3]
    text = ''.join(o.get('text', '') for c in clean_run.cells if c.cell_type == 'code'
                   for o in c.outputs)
    line = next(line for line in text.splitlines() if line.startswith('AP672_ARTISTS_JSON='))
    artists = json.loads(line.split('=', 1)[1])
    assert len(artists) == 3
    for artist, case in zip(artists, harness.fixture_cases()['cases']):
        group = summary[(summary.case == case['id']) & (summary.policy == 'production_lookup')]
        assert len(group) == 3 and set(group.queries) == {'2'}
        assert artist['title'] == case['id'] + '\nn = 2 lookups / theta'
        assert artist['xlabel'] == 'Theta (dimensionless)'
        assert artist['ylim'][0] == 0 and artist['ylim'][1] >= 2
        assert artist['ticks'] == [f'{float(theta):.2f}' for theta in group.theta]
        assert artist['legend'] == ['Correct hit', 'Wrong hit']
        assert len(artist['bars']) == 2
        for bar, column, offset, label in zip(artist['bars'], ['correct_hits', 'wrong_hits'],
                                              [-.18, .18], artist['legend']):
            assert bar['label'] == label
            assert bar['heights'] == pd.to_numeric(group[column]).tolist()
            np.testing.assert_allclose(bar['centers'], np.arange(3) + offset)
            assert bar['bottoms'] == [0, 0, 0]
    assert artists[0]['ylabel'] == 'Synthetic lookups (count)'


@pytest.mark.parametrize('table_index,column', [(1, 'selected_entry'), (2, 'selected_entry'),
                                               (3, 'correct_hits'), (4, 'selected_entry')])
def test_mutated_html_winner_or_count_is_rejected(clean_run, table_index, column):
    html = [o['data']['text/html'] for c in clean_run.cells if c.cell_type == 'code'
            for o in c.outputs if 'text/html' in o.get('data', {})]
    table = parse_table(html[table_index])
    # Change a real MIME HTML td, then reparse: no JSON or dataframe-only mutant.
    old = table.iloc[0][column]
    replacement = '999' if column == 'correct_hits' else 'impossible_entry'
    headers = list(table.columns)
    import re
    tbody = html[table_index].index('<tbody>')
    cells = list(re.finditer(r'<td>.*?</td>', html[table_index][tbody:], re.DOTALL))
    match = cells[headers.index(column)]
    start, end = tbody + match.start(), tbody + match.end()
    assert old in html[table_index][start:end]
    html[table_index] = html[table_index][:start] + '<td>' + replacement + '</td>' + html[table_index][end:]
    with pytest.raises(AssertionError):
        check_tables([parse_table(value) for value in html])
