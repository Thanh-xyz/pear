"""AP657: reconcile actual HTML, not kernel variables or heatmap pixels.

Synthetic agreement is not accuracy against real routing labels. Execution is
in memory only; the authored notebook and its saved outputs are never written.
"""
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path
import re

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

from examples.llm_difficulty_route_disagreement_offline import run_example


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/llm_difficulty_route_disagreement_offline.ipynb'
GUARD = '''
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
import socket
def forbidden(*args, **kwargs):
    raise AssertionError('AP657: network, default client and model loading forbidden')
for name in ('connect', 'connect_ex'):
    setattr(socket.socket, name, forbidden)
for name in ('create_connection', 'getaddrinfo', 'gethostbyname'):
    setattr(socket, name, forbidden)
class NoModels:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch', 'transformers', 'sentence_transformers', 'huggingface_hub', 'datasets'}:
            forbidden()
sys.meta_path.insert(0, NoModels())
from src.routers import llm_router
llm_router._default_client_factory = forbidden
llm_router.LLMRouter.__init__ = forbidden
'''


class TableParser(HTMLParser):
    """Read visible header/index/data text, retaining matrix axis headers."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.head, self.body = [], []
        self.section = self.row = self.cell = None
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
        if tag in ('th', 'td'):
            self.row.append(''.join(self.cell).strip())
            self.cell = None
        elif tag == 'tr':
            (self.head if self.section == 'thead' else self.body).append(self.row)
        elif tag in ('thead', 'tbody'):
            self.section = None


def html_outputs(nb):
    """Associate matrices with their actual displayed Markdown captions."""
    caption = ''
    for cell in nb.cells:
        for output in cell.get('outputs', []):
            data = output.get('data', {})
            if 'text/markdown' in data:
                caption = data['text/markdown']
            if 'text/html' in data:
                yield caption, data['text/html']


def records(table):
    columns = table.head[0][1:]  # pandas row index is presentation, not ID
    assert len(columns) == len(set(columns))
    assert all(len(row) == len(columns) + 1 for row in table.body)
    return pd.DataFrame([row[1:] for row in table.body], columns=columns)


def assert_records(shown, expected, keys):
    """Compare every visible column by semantic keys, allowing 6dp display."""
    assert set(shown.columns) == set(expected.columns)
    assert not shown.duplicated(keys).any()
    shown = shown.set_index(keys).sort_index()
    expected = expected.set_index(keys).sort_index()
    assert shown.index.tolist() == expected.index.tolist()
    for column in expected:
        for actual, value in zip(shown[column], expected[column]):
            if isinstance(value, float):
                assert float(actual) == pytest.approx(value, abs=0.0000005, rel=0)
            else:
                assert actual == str(value), (column, actual, value)


def reconcile(nb):
    expected = run_example()  # shared production mapping, no copied thresholds
    summary = pd.concat([t['summary'].assign(condition=c) for c, t in expected.items()])
    paired = pd.concat([t['paired'].assign(condition=c, review_status='not_reviewed')
                        for c, t in expected.items()], ignore_index=True)
    tables = [(caption, TableParser(html)) for caption, html in html_outputs(nb)]
    summaries, pairs, witnesses, matrices = [], [], [], {}
    for caption, table in tables:
        columns = table.head[0]
        if 'n_ids' in columns:
            summaries.append(records(table))
        elif 'id' in columns:
            (pairs if len(table.body) == 12 else witnesses).append(records(table))
        elif columns[0] in ('difficulty_candidate', 'tier_candidate'):
            field = columns[0].removesuffix('_candidate')
            conditions = [c for c in expected if c in caption]
            assert len(conditions) == 1
            condition = conditions[0]
            assert f'{field}_matrix' in caption and 'n_ids=6' in caption
            assert table.head[1] == [f'{field}_reference'] + [''] * (len(columns) - 1)
            key = (condition, field)
            assert key not in matrices
            matrices[key] = pd.DataFrame(
                [[int(v) for v in row[1:]] for row in table.body],
                index=[row[0] for row in table.body], columns=columns[1:])
    assert len(summaries) == len(pairs) == len(witnesses) == 1
    assert_records(summaries[0], summary, ['condition'])
    assert_records(pairs[0], paired, ['condition', 'id'])
    witness_keys = [('within_tier', 's01'), ('across_boundary', 's02')]
    selected = paired.set_index(['condition', 'id']).loc[witness_keys].reset_index()
    assert_records(witnesses[0], selected, ['condition', 'id'])
    assert len(matrices) == 4
    for condition, changed in [('within_tier', 0), ('across_boundary', 2)]:
        s = summaries[0].set_index('condition').loc[condition]
        assert [int(s[k]) for k in ('n_ids', 'exact_count', 'absolute_error_sum',
                                   'tier_change_count')] == [6, 4, 2, changed]
        visible = pairs[0].loc[pairs[0].condition.eq(condition)]
        assert set(visible.id) == {f's{i:02}' for i in range(1, 7)}
        for field in ('difficulty', 'tier'):
            actual = matrices[(condition, field)]
            assert actual.to_numpy().sum() == 6
            # Reconstruct ALL cells (including zeros) from rendered paired rows.
            counts = pd.crosstab(visible[f'{field}_reference'], visible[f'{field}_candidate'])
            oracle = expected[condition][f'{field}_matrix'].copy()
            oracle.index = oracle.index.map(str)
            oracle.columns = oracle.columns.map(str)
            counts = counts.reindex(index=oracle.index, columns=oracle.columns, fill_value=0)
            assert actual.index.is_unique and actual.columns.is_unique
            pd.testing.assert_frame_equal(actual, counts, check_names=False)
            pd.testing.assert_frame_equal(actual, oracle, check_names=False)


@pytest.fixture(scope='module', params=['saved', 'clean_kernel'])
def rendered(request):
    nb = nbformat.read(NOTEBOOK, as_version=4)
    if request.param == 'clean_kernel':
        for cell in nb.cells:
            if cell.cell_type == 'code':
                cell.outputs, cell.execution_count = [], None
        nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
        nb = NotebookClient(nb, timeout=120, kernel_name='python3',
                            resources={'metadata': {'path': str(ROOT)}}).execute()
    return nb


def test_rendered_values_reconcile(rendered):
    reconcile(rendered)


@pytest.mark.parametrize('column,replacement', [
    ('tier_candidate', 'pro'), ('exact_denominator', '7'),
    ('mae_denominator', '7'), ('tier_change_denominator', '7'),
])
def test_corrupted_visible_cell_is_rejected(rendered, column, replacement):
    corrupted = deepcopy(rendered)
    modified = False
    for cell in corrupted.cells:
        for output in cell.get('outputs', []):
            data = output.get('data', {})
            if 'text/html' not in data:
                continue
            html = data['text/html']
            table = TableParser(html)
            if column not in table.head[0] or len(table.head) != 1:
                continue
            position = table.head[0].index(column) - 1
            body_start = html.index('<tbody>')
            cells = list(re.finditer(r'<td>(.*?)</td>', html[body_start:], re.S))
            target = cells[position]
            assert target.group(1) != replacement
            start, end = body_start + target.start(1), body_start + target.end(1)
            data['text/html'] = html[:start] + replacement + html[end:]
            modified = True
            break
        if modified:
            break
    assert modified, 'negative control must modify actual text/html'
    with pytest.raises(AssertionError):
        reconcile(corrupted)
