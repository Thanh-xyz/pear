"""AP617: rendered entry lineage, separate denominators and display-time artists.

Only execute an in-memory notebook copy; this is not production invalidation.
"""
from copy import deepcopy
from html.parser import HTMLParser
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

from examples.cache_embedding_drift_offline import run_example

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/96_cache_embedding_drift_offline.ipynb'
MARKER = 'AP617_ARTISTS='

# Installed in the new kernel, not in the parent pytest process. Kernel ZMQ
# transport is already established. Deny model imports before any client/key use.
GUARD = r'''
import sys, json, socket, importlib.abc
from unittest.mock import patch
import src.reporting as _reporting
def _deny(*args, **kwargs):
    raise AssertionError('AP617 offline: forbidden side effect')
class _NoModels(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname in ('src.llm_client', 'openai', 'ollama', 'google.genai', 'groq'):
            _deny()
assert 'src.llm_client' not in sys.modules
sys.meta_path.insert(0, _NoModels())
_guards = [patch(target, _deny) for target in (
    'socket.socket.connect', 'socket.socket.connect_ex',
    'socket.create_connection', 'socket.getaddrinfo',
    'src.reporting.new_report_run')]
for _guard in _guards:
    _guard.start()
for _probe in (lambda: socket.create_connection(('127.0.0.1', 9)),
               lambda: __import__('src.llm_client'),
               lambda: _reporting.new_report_run('ap617')):
    try:
        _probe()
    except AssertionError:
        pass
    else:
        raise AssertionError('AP617 guard inactive')
import IPython.display as _display_module
from matplotlib.figure import Figure as _Figure
_real_display = _display_module.display
def _capture_display(*objects, **kwargs):
    for obj in objects:
        if isinstance(obj, _Figure):
            snapshot = []
            for ax in obj.axes:
                snapshot.append({
                    'labels': [t.get_text() for t in ax.get_xticklabels()],
                    'containers': [{'label': c.get_label(),
                        'heights': [float(p.get_height()) for p in c.patches],
                        'bottoms': [float(p.get_y()) for p in c.patches]}
                        for c in ax.containers],
                    'texts': [{'x': float(t.get_position()[0]), 'text': t.get_text()}
                              for t in ax.texts]})
            print('AP617_ARTISTS=' + json.dumps(snapshot, allow_nan=False))
    return _real_display(*objects, **kwargs)
_display_module.display = _capture_display
'''


class Rows(HTMLParser):
    """Pandas single-header HTML, retaining IDs literally, not inferred types."""

    def __init__(self, html):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None
        self.feed(html)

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


def records(html):
    rows = Rows(html).rows
    assert rows and all(len(r) == len(rows[0]) for r in rows)
    headers = rows[0][1:]
    return headers, [dict(zip(headers, r[1:])) for r in rows[1:]]


def keyed(rows, keys):
    result = {tuple(row[k] for k in keys): row for row in rows}
    assert len(result) == len(rows), 'duplicate rendered identity'
    return result


def check_html(tables, report):
    for key, keys in (('rows', ('scenario',)),
                      ('observations', ('scenario', 'query_id')),
                      ('exact_controls', ('scenario', 'oracle_entry_id'))):
        frame = pd.DataFrame(report[key], dtype=object)
        frame['review_status'] = 'not_reviewed'
        headers, expected = records(frame._repr_html_())
        candidates = [rows for cols, rows in tables if cols == headers]
        if key == 'observations':
            # All three displayed views must retain identity, even the single
            # wrong-entry view, which an aggregate-only assertion would miss.
            assert len(candidates) == 3
            expected_views = [expected,
                [r for r in expected if r['outcome'] == 'wrong_entry_hits'],
                [r for r in expected if r['scenario'] == 'query_only_rotated']]
        else:
            assert len(candidates) == 1
            expected_views = [expected]
        for actual, wanted in zip(candidates, expected_views):
            assert keyed(actual, keys) == keyed(wanted, keys), 'HTML mismatch: ' + key

    summary = next(rows for cols, rows in tables if 'evaluated_hits' in cols)
    denominators = next(rows for cols, rows in tables if 'exact_control_denominator' in cols)
    assert len(summary) == len(denominators) == 3
    for row in summary:
        observations = [r for r in report['observations'] if r['scenario'] == row['scenario']]
        counts = [sum(r['outcome'] == outcome for r in observations)
                  for outcome in ('correct_entry_hits', 'wrong_entry_hits', 'misses')]
        assert sum(counts) == int(row['total_queries']) == 2
        hits = counts[0] + counts[1]
        assert int(row['evaluated_hits']) == int(row['correct_hit_precision_denominator']) == hits
        assert float(row['correct_hit_precision']) == pytest.approx(counts[0] / hits)
    assert {r['scenario'] for r in denominators} == {r['scenario'] for r in summary}
    for row in denominators:
        assert int(row['exact_control_denominator']) == int(row['semantic_query_denominator']) == 2
        controls = [r for r in report['exact_controls'] if r['scenario'] == row['scenario']]
        assert len(controls) == 2 and all(r['hit'] and r['match_type'] == 'exact' for r in controls)
    provenance = next(rows for cols, rows in tables if 'encoder_revision_validation_implemented' in cols)
    assert len(provenance) == 1
    assert provenance[0]['encoder_revision_validation_implemented'] == 'False'
    assert provenance[0]['synthetic'] == 'True'


def check_artists(artists, report):
    assert len(artists) == 2
    labels = [r['scenario'] for r in report['rows']]
    for axis in artists:
        assert axis['labels'] == labels
    stack, precision = artists
    assert len(stack['containers']) == 3
    bottom = [0, 0, 0]
    for container, outcome in zip(stack['containers'], ('correct_entry_hits', 'wrong_entry_hits', 'misses')):
        values = [sum(o['scenario'] == s and o['outcome'] == outcome
                      for o in report['observations']) for s in labels]
        assert container['label'] == outcome
        assert container['heights'] == pytest.approx(values)
        assert container['bottoms'] == pytest.approx(bottom)
        bottom = [a + b for a, b in zip(bottom, values)]
    assert bottom == [2, 2, 2]
    assert len(precision['containers']) == 1
    hits = [sum(o['scenario'] == s and o['outcome'] != 'misses'
                for o in report['observations']) for s in labels]
    correct = stack['containers'][0]['heights']
    assert precision['containers'][0]['heights'] == pytest.approx([c / h for c, h in zip(correct, hits)])
    assert precision['containers'][0]['bottoms'] == [0, 0, 0]
    assert precision['texts'] == [{'x': i, 'text': f'hits n={h}'} for i, h in enumerate(hits)]


@pytest.fixture(scope='module')
def rendered():
    original = NOTEBOOK.read_bytes()
    notebook = nbformat.reads(original.decode(), as_version=4)
    # Never trust saved outputs or inherited execution counters.
    for cell in notebook.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    notebook.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    try:
        executed = NotebookClient(notebook, timeout=120, kernel_name='python3',
            resources={'metadata': {'path': str(ROOT)}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == original, 'source notebook was modified'
    tables, snapshots = [], []
    pngs = 0
    for cell in executed.cells:
        for output in cell.get('outputs', []):
            assert output.output_type != 'error'
            data = output.get('data', {})
            if '<table' in data.get('text/html', ''):
                tables.append(records(data['text/html']))
            pngs += 'image/png' in data
            for line in output.get('text', '').splitlines():
                if line.startswith(MARKER):
                    snapshots.append(json.loads(line[len(MARKER):]))
    assert pngs == len(snapshots) == 1
    return tables, snapshots[0]


def test_clean_kernel_rendered_semantic_exact_and_lineage(rendered):
    check_html(rendered[0], run_example())


def test_display_time_stacked_precision_and_hit_annotations(rendered):
    check_artists(rendered[1], run_example())


@pytest.mark.parametrize('mutation', ['exact_denominator', 'returned_entry_id', 'denominator_table', 'provenance'])
def test_html_negative_controls(rendered, mutation):
    tables = deepcopy(rendered[0])
    if mutation == 'exact_denominator':
        rows = next(rows for cols, rows in tables if 'evaluated_hits' in cols)
        for row in rows:
            row['evaluated_hits'] = row['correct_hit_precision_denominator'] = str(int(row['evaluated_hits']) + 2)
            row['correct_hit_precision'] = str(int(row['correct_entry_hits']) / int(row['evaluated_hits']))
    elif mutation == 'returned_entry_id':
        rows = next(rows for cols, rows in tables if 'query_id' in cols and len(rows) == 1)
        assert rows[0]['query_id'] == 'sum_paraphrase'
        assert rows[0]['oracle_entry_id'] == 'sum' and rows[0]['returned_entry_id'] == 'product'
        rows[0]['returned_entry_id'] = 'sum'
    elif mutation == 'denominator_table':
        next(rows for cols, rows in tables if 'exact_control_denominator' in cols)[0]['semantic_query_denominator'] = '4'
    else:
        next(rows for cols, rows in tables if 'synthetic' in cols)[0]['encoder_revision_validation_implemented'] = 'True'
    with pytest.raises(AssertionError):
        check_html(tables, run_example())


@pytest.mark.parametrize('mutation', ['stack', 'precision', 'annotation'])
def test_artist_negative_controls(rendered, mutation):
    artists = deepcopy(rendered[1])
    if mutation == 'stack':
        artists[0]['containers'][1]['heights'][1] = 0
    elif mutation == 'precision':
        artists[1]['containers'][0]['heights'][0] = 0.5  # 2 / (2 semantic + 2 exact)
    else:
        artists[1]['texts'][1]['text'] = 'hits n=3'
    with pytest.raises(AssertionError):
        check_artists(artists, run_example())
