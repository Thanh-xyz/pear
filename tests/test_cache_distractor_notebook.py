"""AP293: run the actual UI in a clean kernel with network/encoder sentinels."""
import ast
import base64
from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/cache_distractor_offline.ipynb'

GUARD = '''
import socket
def _blocked(*args, **kwargs):
    raise AssertionError('AP293 forbids network and real encoder')
for _name in ('connect', 'connect_ex'):
    setattr(socket.socket, _name, _blocked)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _blocked)
from src.cache import SemanticCache
_init = SemanticCache.__init__
def _guarded_init(self, **kwargs):
    assert kwargs.get('encoder') is None
    _init(self, **{**kwargs, 'encoder': _blocked})
SemanticCache.__init__ = _guarded_init
from examples import cache_distractor_offline as _harness
_original = _harness.run_example
_expected = _original()
_calls = []
def _spy():
    _calls.append(1)
    return _original()
_harness.run_example = _spy
'''

CHECK = '''
assert _calls == [1]
assert cached == _expected
assert len(corpora) == 3 and len(queries) == 4 and len(details) == 12
assert corpora.entry_count.tolist() == [0, 2, 3]
assert all(set(CORPORA[i][1]) < set(CORPORA[i+1][1]) for i in range(2))
assert summary.theta.eq(.95).all() and summary.require_same_numbers.all()
assert summary.total_queries.tolist() == [4, 4, 4]
assert summary.hit_rate.tolist() == [0, .5, .5]
assert pd.isna(summary.correct_hit_precision.iloc[0])
assert summary.correct_hit_precision.iloc[1:].tolist() == [1, .5]
assert summary.correct_hit_precision_denominator.tolist() == [0, 2, 2]
raw = pd.DataFrame(_expected['rows'])
pd.testing.assert_frame_equal(summary[raw.columns].astype({'correct_hit_precision': 'float64'}), raw)
pd.testing.assert_frame_equal(details[pd.DataFrame(_expected['observations']).columns], pd.DataFrame(_expected['observations']))
assert crosscheck.matches.all() and reference == _expected['evaluator_crosscheck']
assert details.review_status.eq('not_reviewed').all()
before = details.copy(deep=True)
for c in [None, 'empty', 'baseline', 'with_distractor', 'unknown']:
    for q in [None, *(q.key for q in QUERIES), 'unknown']:
        view = filter_cached(details, corpus=c, query=q)
        expected = details
        if c is not None:
            expected = expected[expected.corpus.eq(c)]
        if q is not None:
            expected = expected[expected['query'].eq(q)]
        pd.testing.assert_frame_equal(view, expected)
        if len(view):
            view.loc[view.index[0], 'outcome'] = 'edited'
pd.testing.assert_frame_equal(details, before)
assert _calls == [1]
pd.testing.assert_frame_equal(plot_data, summary[plot_data.columns])
import numpy as np
np.testing.assert_allclose([p.get_height() for p in ax.containers[0]], [0, 50, 50])
np.testing.assert_allclose([p.get_height() for p in ax.containers[1]], [float('nan'), 100, 50], equal_nan=True)
assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
assert ax.get_ylim()[0] == 0 and 'SYNTHETIC' in ax.get_title()
assert any('null (0 hits)' == text.get_text() for text in ax.texts)
assert len(fixture_sha256) == 64 and provenance['latency_measured'] is False
'''


def test_clean_kernel_offline_parity_filters_and_figure():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell(CHECK))
    executed = NotebookClient(nb, timeout=120, kernel_name='python3',
        resources={'metadata': {'path': str(ROOT)}}).execute()
    outputs = [o for c in executed.cells if c.cell_type == 'code' for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    images = [base64.b64decode(o.data['image/png']) for o in outputs if 'image/png' in o.get('data', {})]
    assert len(images) == 1 and images[0].startswith(b'\x89PNG\r\n\x1a\n')
    assert sum('text/html' in o.get('data', {}) for o in outputs) >= 6


def test_single_harness_call_and_no_evaluator_clone():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    tree = ast.parse('\n'.join(c.source for c in nb.cells if c.cell_type == 'code'))
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
    assert sum(n.func.id == 'run_example' for n in calls) == 1
    assert not any(n.func.id in {'SemanticCache', 'evaluate_cache_thresholds'} for n in calls)
