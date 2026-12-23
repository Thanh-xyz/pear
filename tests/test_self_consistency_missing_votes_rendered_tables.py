"""AP659: reconcile saved and clean-kernel HTML, independently of JSON MIME."""
from collections import Counter
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
import re

import nbformat
from nbclient import NotebookClient
import pytest

from examples.self_consistency_vote_missingness_offline import run_example
from src.routers.cascade import _answer


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/self_consistency_vote_missingness_offline.ipynb'
GUARD = '''
import importlib.abc
import socket
import sys
def blocked(*args, **kwargs):
    raise AssertionError('AP659 forbids network/default model clients')
class OfflineOnly(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if (fullname.split('.')[0] in {'requests', 'httpx', 'openai', 'anthropic',
                                      'huggingface_hub', 'transformers'}
                or fullname in {'src.clients', 'src.llm_client', 'src.model_client'}):
            blocked()
sys.meta_path.insert(0, OfflineOnly())
for name in ('connect', 'connect_ex'):
    setattr(socket.socket, name, blocked)
for name in ('create_connection', 'getaddrinfo', 'gethostbyname',
             'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, name, blocked)
'''


class Table(HTMLParser):
    """Read actual cells; CSS IDs and pandas row indices are not identities."""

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
        if tag in ('th', 'td'):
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
        assert self.headers[0] == ''
        assert len(set(self.headers)) == len(self.headers)
        assert all(len(r) == len(self.headers) for r in self.rows)
        return [dict(zip(self.headers[1:], row[1:])) for row in self.rows]


def html_outputs(notebook):
    return [str(o.data['text/html']) for c in notebook.cells
            if c.cell_type == 'code' for o in c.outputs
            if 'text/html' in o.get('data', {})]


@pytest.fixture(scope='module')
def rendered():
    before = sha256(NOTEBOOK.read_bytes()).hexdigest()
    saved = nbformat.read(NOTEBOOK, as_version=4)
    clean = nbformat.read(NOTEBOOK, as_version=4)
    for cell in clean.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    clean.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    fresh = NotebookClient(clean, timeout=120, kernel_name='python3',
                           resources={'metadata': {'path': str(ROOT)}}).execute()
    code = [c for c in fresh.cells if c.cell_type == 'code']
    assert [c.execution_count for c in code] == list(range(1, len(code) + 1))
    assert not any(o.output_type == 'error' for c in code for o in c.outputs)
    assert sha256(NOTEBOOK.read_bytes()).hexdigest() == before
    result = {'saved': html_outputs(saved), 'fresh': html_outputs(fresh)}
    assert all(len(tables) == 3 for tables in result.values())
    return result


def indexed(rows, keys):
    result = {tuple(str(row[k]) for k in keys): row for row in rows}
    assert len(result) == len(rows), 'duplicate displayed identity'
    return result


def compare(shown, expected):
    assert shown.keys() == expected.keys()
    for column, value in expected.items():
        if isinstance(value, float):
            assert float(shown[column]) == pytest.approx(value, abs=5.1e-7), column
        else:
            assert shown[column] == str(value), column


def validate(html):
    assert len(html) == 3
    calls, tiers, selection = [Table(text).records() for text in html]
    harness = run_example()
    expected_calls = []
    for run in harness['runs']:
        positions = Counter()
        for step in run['result']['trace']:
            tier = step['tier']
            positions[tier] += 1
            position = positions[tier]
            latent = (harness['fixture']['latent_votes'][position - 1]
                      if run['id'] in ('drop_wrong', 'drop_correct') and tier == 'local'
                      else None)
            extracted = _answer(step['response'])
            expected_calls.append(dict(
                id=run['id'], tier=tier, call_in_tier=position,
                latent_answer_synthetic=latent,
                latent_correct_synthetic=None if latent is None else latent == '42',
                observed_text=step['response'], extracted_answer=extracted,
                missing=extracted is None, review_status='not_reviewed'))
    assert (len(calls), len(tiers), len(selection)) == (33, 11, 2)
    for shown_rows, expected_rows, keys in (
        (calls, expected_calls, ('id', 'tier', 'call_in_tier')),
        (tiers, harness['rows'], ('id', 'tier')),
        (selection, harness['selection'], ('schedule',)),
    ):
        actual, expected = indexed(shown_rows, keys), indexed(expected_rows, keys)
        assert actual.keys() == expected.keys()
        for key, row in actual.items():
            # Tiers deliberately display only the notebook's public subset.
            wanted = expected[key]
            if keys == ('id', 'tier'):
                assert set(row) == {'id', 'tier', 'observed_calls', 'extractable_votes',
                                    'missing_votes', 'matching_votes', 'agreement_denominator',
                                    'agreement_fraction', 'accepted', 'escalated', 'pro_fallback'}
                wanted = {column: wanted[column] for column in row}
            compare(row, wanted)

    local = indexed(tiers, ('id', 'tier'))
    for name, accepted, matching in [('drop_wrong', 'True', '2'),
                                     ('drop_correct', 'False', '1')]:
        row = local[name, 'local']
        assert [row[k] for k in ('observed_calls', 'extractable_votes', 'missing_votes',
                                 'agreement_denominator', 'matching_votes', 'accepted')] == [
                                     '3', '2', '1', '2', matching, accepted]
    for row in selection:
        assert row['latent_correct_votes'] == '2'
        assert row['latent_denominator'] == '3'
        assert row['observed_denominator'] == '2'
    # Link each displayed escalation/fallback to the actual runtime trace order.
    for run in harness['runs']:
        invoked = list(dict.fromkeys(s['tier'] for s in run['result']['trace']))
        for i, tier in enumerate(invoked):
            row = local[run['id'], tier]
            assert (row['escalated'] == 'True') == (i + 1 < len(invoked))
            if row['pro_fallback'] == 'True':
                assert tier == run['result']['final_tier'] == 'pro'
                assert row['accepted'] == 'False'
        if run['id'] == 'unextractable':
            assert invoked == ['local', 'flash', 'pro']
            assert local[run['id'], 'pro']['pro_fallback'] == 'True'


@pytest.mark.parametrize('kind', ['saved', 'fresh'])
def test_html_tables_match_trace_and_denominators(rendered, kind):
    validate(rendered[kind])


def mutate(html, column, replacement):
    """Change exactly one td in a copy of the first displayed row."""
    column_index = Table(html).headers[1:].index(column)
    body = re.search(r'<tbody>(.*?)</tbody>', html, re.S)
    row = re.search(r'<tr[^>]*>.*?</tr>', body.group(1), re.S)
    cell = list(re.finditer(r'(<td\b[^>]*>)(.*?)(</td>)', row.group(), re.S))[column_index]
    start = body.start(1) + row.start() + cell.start(2)
    end = body.start(1) + row.start() + cell.end(2)
    return html[:start] + replacement + html[end:]


@pytest.mark.parametrize('kind', ['saved', 'fresh'])
@pytest.mark.parametrize('table,column,value', [
    (0, 'missing', 'True'), (1, 'agreement_denominator', '3'),
])
def test_single_html_mutation_is_detected(rendered, kind, table, column, value):
    original = tuple(rendered[kind])
    changed = list(original)
    changed[table] = mutate(changed[table], column, value)
    assert tuple(changed) != original
    with pytest.raises(AssertionError):
        validate(changed)
    assert tuple(rendered[kind]) == original
    validate(rendered[kind])
