"""AP290: actual notebook, clean kernel, denied network and independent fit spies."""
import ast
import base64
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/source_shortcut_control_offline.ipynb'

GUARD = '''
import sys
import socket
import importlib.abc
def _blocked(*args, **kwargs):
    raise AssertionError('AP290 forbids network and real model backends')
class _RejectBackends(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch', 'transformers', 'onnxruntime', 'openai', 'anthropic', 'requests', 'httpx'}:
            _blocked()
sys.meta_path.insert(0, _RejectBackends())
for _name in ('connect', 'connect_ex'):
    setattr(socket.socket, _name, _blocked)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _blocked)
from examples import source_shortcut_control_offline as _harness
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
_original_run = _harness.run_example
_expected = _original_run()
_run_calls, _head_fits, _scaler_fits = [], [], []
_original_fit = LogisticRegression.fit
_original_scaler_fit = StandardScaler.fit
def _fit_spy(self, X, y, **kwargs):
    _head_fits.append((id(self), X.shape[0], list(y)))
    return _original_fit(self, X, y, **kwargs)
def _scaler_spy(self, X, *args, **kwargs):
    _scaler_fits.append(X.shape[0])
    return _original_scaler_fit(self, X, *args, **kwargs)
def _run_spy(**kwargs):
    _run_calls.append(kwargs)
    return _original_run(**kwargs)
LogisticRegression.fit = _fit_spy
StandardScaler.fit = _scaler_spy
_harness.run_example = _run_spy
'''

CHECK = '''
import numpy as np
from itertools import product
pd.testing.assert_frame_equal(paired, _expected['paired'])
assert report == _expected['report']
assert _run_calls == [{'seed': 165}]
assert len(_head_fits) == 3 and len({row[0] for row in _head_fits}) == 3
assert all(row[1] == 24 for row in _head_fits)
assert _scaler_fits == [24]
assert all(row[2] == [r['target'] for r in cached['fixture']['train']] for row in _head_fits)
assert len(paired) == 24 and report['n_train'] == 24 and report['n_eval'] == 8
assert metrics.variant.tolist() == list(cached['ablation'].variants)
assert metrics.variant.iloc[-1] == 'embedding_manual_source'
assert metrics.changed_predictions.tolist() == [0, 0, 8]
assert metrics.accuracy_before.tolist() == [.5, .5, 1.]
assert metrics.accuracy_after.tolist() == [.5, .5, 0.]
assert metrics.delta_accuracy.tolist() == [0., 0., -1.]
assert metrics.n_eval.tolist() == [8, 8, 8]
assert membership.same_id.all() and len(membership) == 8
assert report['eval_ids_before'] == report['eval_ids_after']
assert report['eval_invariants_sha256'] == report['permuted_eval_invariants_sha256']
assert provenance.fitted_state_unchanged.all()
assert provenance.fitted_state_sha256.iloc[0] == state_sha256
assert provenance.state_sha256_after_views.iloc[0] == state_sha256
assert report['fixture_sha256'] == _harness.digest(cached['fixture'])
assert report['paired_sha256'] == _harness.digest(paired.to_dict('records'))
assert report['usage'] is None and report['cost_usd'] is None
pd.testing.assert_frame_equal(pd.DataFrame(cached['fixture']['eval']).drop(columns='source'), cached['permuted_eval'].drop(columns='source'))
for name, v in cached['ablation'].variants.items():
    X = cached['intervened_features'][name]
    if v.diagnostic_only:
        np.testing.assert_array_equal(X[:, :-2], v.eval_features[:, :-2])
    else:
        np.testing.assert_array_equal(X, v.eval_features)
assert by_source.n_eval.tolist() == [4] * 6
# groupby sorts variant labels by default, not by the ablation insertion order.
# Check every source transition by its identity rather than its display position.
assert not by_source.duplicated(['variant', 'source_before', 'source_after']).any()
assert by_source.set_index(['variant', 'source_before', 'source_after']).changed_predictions.to_dict() == {
    (name, f'toy_source_{source}', f'toy_source_{1 - source}'):
        (4 if name == 'embedding_manual_source' else 0)
    for name in cached['ablation'].variants
    for source in (0, 1)
}
assert by_source.n_eval.sum() == 24
assert sample.review_status.eq('not_reviewed').all() and len(sample) == 8
_before = paired.copy(deep=True)
for _variant, _source, _after, _changed in product([None, *metrics.variant, 'absent'], [None, 'toy_source_0', 'toy_source_1', 'absent'], [None, 'toy_source_0', 'toy_source_1', 'absent'], [None, False, True]):
    _kw = dict(variant=_variant, source_before=_source, source_after=_after, changed=_changed)
    _view = filter_cached(paired, **_kw)
    _mask = pd.Series(True, index=paired.index)
    for _key, _value in _kw.items():
        if _value is not None:
            _mask &= paired[_key].eq(_value)
    pd.testing.assert_frame_equal(_view, paired.loc[_mask])
    if len(_view):
        _view.loc[_view.index[0], 'prediction_before'] = 'mutated view'
pd.testing.assert_frame_equal(paired, _before)
pd.testing.assert_frame_equal(cached['paired'], _before)
assert len(_head_fits) == 3 and _scaler_fits == [24] and len(_run_calls) == 1
assert hashlib.sha256(pickle.dumps(cached['ablation'])).hexdigest() == state_sha256
assert [p.get_height() for p in axes[0].patches] == [50, 50, 100, 50, 50, 0]
assert [p.get_height() for p in axes[1].patches] == [0, 0, -100]
for _ax in axes:
    assert _ax.get_xlabel() and _ax.get_ylabel() and _ax.get_legend()
    assert all(p.get_y() == 0 for p in _ax.patches)
assert axes[0].get_ylim()[0] == 0
assert axes[1].get_ylim()[0] <= -100 and axes[1].get_ylim()[1] >= 0
'''


@pytest.fixture(scope='module')
def executed():
    import nbformat
    from nbclient import NotebookClient
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell(CHECK))
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_clean_kernel_parity_fit_spies_and_filters(executed):
    codes = [c for c in executed.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in codes)
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('text/html' in o.get('data', {}) for o in outputs) >= 8
    images = [base64.b64decode(o.data['image/png']) for o in outputs
              if 'image/png' in o.get('data', {})]
    assert len(images) == 1 and images[0].startswith(b'\x89PNG\r\n\x1a\n')
    for text in ('fitted_state_unchanged', 'fitted_state_sha256', 'eval_invariants_sha256', 'not_reviewed'):
        assert text in json.dumps(outputs)


def test_notebook_has_one_harness_call_and_no_fit_calls():
    nb = json.loads(NOTEBOOK.read_text())
    tree = ast.parse('\n'.join(''.join(c['source']) for c in nb['cells'] if c['cell_type'] == 'code'))
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
    assert sum(isinstance(n.func, ast.Name) and n.func.id == 'run_example' for n in calls) == 1
    assert not any(isinstance(n.func, ast.Attribute) and n.func.attr in {'fit', 'fit_transform', 'partial_fit'} for n in calls)


def test_saved_outputs_are_executed_and_scoped():
    nb = json.loads(NOTEBOOK.read_text())
    codes = [c for c in nb['cells'] if c['cell_type'] == 'code']
    assert all(c['execution_count'] is not None for c in codes)
    assert not any(o['output_type'] == 'error' for c in codes for o in c['outputs'])
    assert sum('image/png' in o.get('data', {}) for c in codes for o in c['outputs']) == 1
    markdown = '\n'.join(''.join(c['source']) for c in nb['cells'] if c['cell_type'] == 'markdown')
    for text in ('week07:25,28', 'LOSO', 'unseen-source', 'real router', 'remain open'):
        assert text in markdown
