"""AP616: clean-kernel rendered tables and figure data versus synthetic harness."""
from collections import Counter
from copy import deepcopy
from html.parser import HTMLParser
import json
from pathlib import Path
import socket

import nbformat
from nbclient import NotebookClient
import numpy as np
import pandas as pd
import pytest

from examples.feature_unseen_source_offline import run_example

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/92_feature_unseen_source_offline.ipynb'

# Guards must run IN the new kernel, after its transport is established.
GUARD = r'''
import socket, sys, importlib.abc, json
def _forbidden(*args, **kwargs):
    raise AssertionError('AP616 forbids network/model downloads')
socket.socket.connect = _forbidden
socket.socket.connect_ex = _forbidden
socket.create_connection = _forbidden
socket.getaddrinfo = _forbidden
class _NoExternalModels(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'transformers', 'sentence_transformers', 'huggingface_hub'}:
            _forbidden()
sys.meta_path.insert(0, _NoExternalModels())
for _probe in (lambda: socket.create_connection(('127.0.0.1', 9)),
               lambda: __import__('transformers')):
    try:
        _probe()
    except AssertionError:
        pass
    else:
        raise AssertionError('offline guard inactive')
import pandas as pd
pd.set_option('display.max_rows', None)
pd.set_option('display.max_columns', None)
pd.set_option('display.max_colwidth', None)
import matplotlib.pyplot as plt
_original_show = plt.show
def _capture_show(*args, **kwargs):
    # Capture the actual artists at export, not cached namespace arrays.
    for _number in plt.get_fignums():
        _fig = plt.figure(_number)
        _panels = []
        for _ax in _fig.axes:
            _panels.append(dict(title=_ax.get_title(), xlabel=_ax.get_xlabel(),
                ylabel=_ax.get_ylabel(), ylim=list(_ax.get_ylim()),
                ticks=[t.get_text() for t in _ax.get_xticklabels()],
                series=[dict(label=c.get_label(), heights=[float(p.get_height()) for p in c])
                        for c in _ax.containers]))
        print('AP616_FIGURE=' + json.dumps(_panels))
    return _original_show(*args, **kwargs)
plt.show = _capture_show
'''


class RenderedTable(HTMLParser):
    """Read full visible cells, expanding pandas' multi-index rowspans."""

    def __init__(self, html):
        super().__init__()
        self.headers, self.rows, self.spans = [], [], {}
        self.in_head = self.in_body = self.in_cell = False
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == 'thead':
            self.in_head = True
        elif tag == 'tbody':
            self.in_body = True
        elif tag == 'tr':
            self.cells = []
        elif tag in ('th', 'td'):
            self.in_cell, self.text = True, ''
            self.rowspan = int(dict(attrs).get('rowspan', 1))

    def handle_data(self, data):
        if self.in_cell:
            self.text += data

    def handle_endtag(self, tag):
        if tag in ('th', 'td'):
            self.cells.append((self.text.strip(), self.rowspan))
            self.in_cell = False
        elif tag == 'tr':
            if self.in_head:
                self.headers.append(tuple(t for t, _ in self.cells))
            elif self.in_body:
                row, pending = [], iter(self.cells)
                col = 0
                while True:
                    if col in self.spans:
                        text, remaining = self.spans.pop(col)
                        span = remaining
                    else:
                        try:
                            text, span = next(pending)
                        except StopIteration:
                            break
                    row.append(text)
                    if span > 1:
                        self.spans[col] = (text, span - 1)
                    col += 1
                self.rows.append(tuple(row))
        elif tag == 'thead':
            self.in_head = False
        elif tag == 'tbody':
            self.in_body = False


def expected_frames(run):
    report = run['report']
    cached = pd.DataFrame(report['metrics']).assign(review_status='not_reviewed')
    paired = pd.DataFrame(run['paired']).assign(review_status='not_reviewed')
    blocks = []
    for condition, result in run['results'].items():
        variant = result.variants['embedding_manual_source']
        columns = [i for i, name in enumerate(variant.feature_names) if name.startswith('source:')]
        block = pd.DataFrame(variant.eval_features[:, columns],
                             columns=[variant.feature_names[i] for i in columns])
        block.insert(0, 'id', run['conditions'][condition].id.tolist())
        block.insert(0, 'condition', condition)
        blocks.append(block)
    return [
        pd.DataFrame([dict(seed=report['seed'], fixture_sha256=report['fixture_sha256'],
            n_train=12, n_eval_per_condition=6, inputs_unchanged=True,
            review_status='not_reviewed', usage=None, cost_usd=None)]),
        pd.DataFrame({'source': report['source_vocabulary'], 'fit_scope': 'train-only'}),
        pd.DataFrame(report['evaluator_audits']),
        cached[['condition', 'n_known', 'n_unseen', 'n_eval']].drop_duplicates().reset_index(drop=True),
        cached[['condition', 'variant', 'same_fitted_head', 'same_train_features',
                'same_eval_features', 'changed_predictions', 'diagnostic_only', 'review_status']],
        pd.concat(blocks, ignore_index=True),
        paired.pivot(index=['variant', 'id'], columns='condition', values='prediction'),
        paired.loc[(paired.condition == 'known_control') &
                   (paired.variant == 'embedding_manual_source') & (paired.id == 'eval-0')],
    ]


def assert_tables(tables, run):
    """Compare by schema and row keys, never by HTML display order."""
    assert len(tables) == 8
    with pd.option_context('display.max_rows', None, 'display.max_columns', None,
                           'display.max_colwidth', None):
        for index, frame in enumerate(expected_frames(run)):
            expected = RenderedTable(frame._repr_html_())
            candidates = [t for t in tables if t.headers == expected.headers]
            assert len(candidates) == 1, f'missing/ambiguous schema {expected.headers}'
            # Ordinary frames have a cosmetic integer index; pivot has semantic
            # (variant, id) row keys, expanded from rowspan by the parser.
            trim = 0 if index == 6 else 1
            actual_rows = [r[trim:] for r in candidates[0].rows]
            expected_rows = [r[trim:] for r in expected.rows]
            assert Counter(actual_rows) == Counter(expected_rows), 'rendered HTML mismatch'


@pytest.fixture(scope='module')
def oracle():
    from unittest.mock import patch
    def forbidden(*args, **kwargs):
        raise AssertionError('AP616 oracle forbids network')
    with patch.object(socket.socket, 'connect', forbidden), \
         patch.object(socket, 'create_connection', forbidden), \
         patch.object(socket, 'getaddrinfo', forbidden):
        return run_example()


@pytest.fixture(scope='module')
def rendered():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    # No saved output is evidence for these tests.
    for cell in notebook.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    notebook.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    notebook = NotebookClient(notebook, timeout=120, kernel_name='python3',
        resources={'metadata': {'path': str(ROOT)}}).execute()
    tables, figures, streams = [], [], []
    for cell in notebook.cells:
        for output in cell.get('outputs', []):
            assert output.output_type != 'error'
            html = output.get('data', {}).get('text/html', '')
            if '<table' in html:
                tables.append(RenderedTable(html))
            if output.output_type == 'stream':
                streams.append(output.text)
                for line in output.text.splitlines():
                    if line.startswith('AP616_FIGURE='):
                        figures.append(json.loads(line.split('=', 1)[1]))
    return tables, figures, '\n'.join(streams)


def test_rendered_tables_and_train_only_scope(rendered, oracle):
    assert_tables(rendered[0], oracle)
    assert oracle['report']['source_vocabulary'] == ['known-0', 'known-1']
    assert len(oracle['report']['evaluator_audits']) == 12
    for audit in oracle['report']['evaluator_audits']:
        assert audit['fit_calls'] == 1
        assert len(set(audit['fit_ids'])) == 12
        assert len(set(audit['eval_ids'])) == 6
        assert set(audit['fit_ids']).isdisjoint(audit['eval_ids'])
    for row in oracle['report']['metrics']:
        assert row['n_eval'] == 6
        assert row['same_fitted_head'] and row['same_train_features']
        if row['condition'] == 'known_control':
            assert (row['n_known'], row['n_unseen']) == (1, 5)
            assert row['same_eval_features'] == (row['variant'] != 'embedding_manual_source')
        else:
            assert (row['n_known'], row['n_unseen']) == (0, 6)
            assert row['same_eval_features'] and row['changed_predictions'] == 0
    blocks = expected_frames(oracle)[5]
    for row in blocks.itertuples(index=False, name=None):
        assert row[2:] == ((0., 1.) if row[:2] == ('known_control', 'eval-0') else (0., 0.))


def test_exported_figure_data_and_visible_limitations(rendered, oracle):
    _, figures, streams = rendered
    assert len(figures) == 1 and len(figures[0]) == 2
    records = pd.DataFrame(oracle['report']['metrics'])
    for panel, metric, ymax in zip(figures[0],
            ['synthetic_target_accuracy', 'changed_predictions'], [1.05, 6.3]):
        assert panel['ylim'] == [0., ymax]
        assert '6 synthetic eval IDs' in panel['xlabel']
        assert 'n=6' in panel['ylabel'] or 'denominator=6' in panel['ylabel']
        assert set(panel['ticks']) == set(records.condition)
        assert len(panel['series']) == 3
        assert {s['label'] for s in panel['series']} == set(records.variant)
        expected = records.set_index(['condition', 'variant'])[metric]
        for series in panel['series']:
            assert len(series['heights']) == 4
            np.testing.assert_allclose(series['heights'],
                [expected.loc[c, series['label']] for c in panel['ticks']], rtol=0, atol=1e-12)
    assert 'not APGR / LOSO' in figures[0][0]['title']
    assert 'not APGR, LOSO or real-data generalization' in streams
    assert 'invariance does not establish absence of source shortcuts' in streams


@pytest.mark.parametrize('mutation', ['eval_vocabulary', 'condition_swap'])
def test_rendered_negative_controls(rendered, oracle, mutation):
    tables = deepcopy(rendered[0])
    if mutation == 'eval_vocabulary':
        table = next(t for t in tables if any('fit_scope' in h for h in t.headers))
        table.rows.append(('2', 'unseen-0', 'train-only'))
    else:
        table = next(t for t in tables if any('same_fitted_head' in h for h in t.headers))
        # Keep counts and all values, but attach known-control flags to baseline.
        table.rows = [tuple('known_control' if value == 'unseen_baseline' else
                            'unseen_baseline' if value == 'known_control' else value
                            for value in row) for row in table.rows]
    with pytest.raises(AssertionError, match='rendered HTML mismatch'):
        assert_tables(tables, oracle)


def test_rendered_row_order_is_irrelevant(rendered, oracle):
    tables = deepcopy(rendered[0])
    for table in tables:
        table.rows.reverse()
    assert_tables(tables, oracle)
