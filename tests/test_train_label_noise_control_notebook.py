"""AP289: actual clean-kernel UI, offline guards, fit and figure parity."""
import ast
import base64
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/train_label_noise_control_offline.ipynb'

GUARD = '''
import importlib.abc
import socket
import sys
from pathlib import Path
_root = next(p for p in (Path.cwd(), *Path.cwd().parents)
             if (p / 'examples/train_label_noise_control_offline.py').is_file())
sys.path.insert(0, str(_root))
def _blocked(*args, **kwargs):
    raise AssertionError('AP289 forbids network, DNS and live model backends')
class _RejectBackends(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch', 'transformers', 'onnxruntime', 'openai', 'anthropic', 'requests', 'httpx'}:
            _blocked()
sys.meta_path.insert(0, _RejectBackends())
sys.modules['src.llm_client'] = None
for _name in ('connect', 'connect_ex'):
    setattr(socket.socket, _name, _blocked)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _blocked)
from examples import train_label_noise_control_offline as _harness
_expected = _harness.run_example()
_original_run = _harness.run_example
_original_fit = _harness.fit_classifier
_original_plan = _harness.build_plan
_calls, _fits, _models, _locked = [], [], [], []
def _spy_plan(*args, **kwargs):
    value = _original_plan(*args, **kwargs)
    _locked.append(_harness.digest(value))
    return value
def _spy_fit(matrix, targets, *, seed):
    assert _locked == [_expected['plan_sha256']]
    model = _original_fit(matrix, targets, seed=seed)
    _fits.append((matrix.copy(), targets.copy(), seed))
    _models.append(model)
    return model
def _spy_run(*args, **kwargs):
    _calls.append(1)
    return _original_run(*args, **kwargs)
_harness.build_plan = _spy_plan
_harness.fit_classifier = _spy_fit
_harness.run_example = _spy_run
'''

CHECK = '''
import numpy as np
from sklearn.linear_model import LogisticRegression
assert payload == _expected
assert _calls == [1] and payload['total_fit_calls'] == len(_fits) == len(_models) == 12
assert len({id(model) for model in _models}) == 12
assert all(isinstance(model[-1], LogisticRegression) for model in _models)
assert payload['usage'] is None and payload['cost_usd'] is None
assert len(payload['fixture']['train']) == 160 and len(payload['fixture']['eval']) == 48
assert payload['seed'] == 205
assert digest(plan) == payload['plan_sha256'] and digest(payload['fixture']) == payload['fixture_sha256']
assert membership.n_train.tolist() == [16, 40, 80, 160]
assert membership.train_pool_pct.tolist() == [10, 25, 50, 100]
assert membership.n_groups.tolist() == [2, 5, 10, 20]
assert membership.nested_from_previous.all() and membership.same_ordered_ids_all_noise.all()
assert membership.eval_group_overlap.eq(0).all()
assert set(plan['evaluation_ids']).isdisjoint(train_lookup)
previous = set()
for n in [16, 40, 80, 160]:
    cells = [c for c in plan['cells'] if c['n_train'] == n]
    groups = {r['group_id'] for r in cells[0]['fit_rows']}
    assert previous < groups
    previous = groups
    assert all(c['train_ids'] == cells[0]['train_ids'] for c in cells)
for i, (cell, result) in enumerate(zip(plan['cells'], payload['results'], strict=True)):
    frame = pd.DataFrame(cell['fit_rows'])
    np.testing.assert_array_equal(_fits[i][0], _harness.features(frame.question))
    np.testing.assert_array_equal(_fits[i][1], frame.target)
    assert _fits[i][2] == 205
    assert digest(cell['fit_rows']) == cell['fit_rows_sha256']
    changed = {r['id'] for r in cell['fit_rows'] if r['target'] != train_lookup[r['id']]['target']}
    assert changed == {c['id'] for c in cell['changes']}
    row = metrics.iloc[i]
    assert row.n_changed_labels == row.changed_labels_observed == row.plan_changed_labels == len(changed)
    assert row.actual_noise_rate == len(changed) / row.n_train
    assert row.actual_noise_pct == 100 * len(changed) / row.n_train
    assert row.accuracy == row.n_correct / row.n_eval and row.n_eval == 48
    view = filter_cached(predictions, n_train=cell['n_train'], noise_rate=cell['noise_rate'])
    assert view.eval_id.tolist() == plan['evaluation_ids']
    assert view.prediction.tolist() == result['predictions']
    assert view.probability_positive.tolist() == result['probabilities_positive']
    model = _models[i]
    eval_features = _harness.features(pd.DataFrame(payload['fixture']['eval']).question)
    assert model.predict(eval_features).tolist() == result['predictions']
assert metrics.n_changed_labels.tolist() == [0, 4, 8, 0, 10, 20, 0, 20, 40, 0, 40, 80]
assert len(predictions) == 576 and len(selected) == 1 and len(sample) == 5
assert sample.review_status.eq('not_reviewed').all()
before_metrics, before_predictions = metrics.copy(deep=True), predictions.copy(deep=True)
for frame in (metrics, predictions):
    for size in (None, 16, 40, 80, 160, -1):
        for rate in (None, 0., .25, .5, -1.):
            view = filter_cached(frame, n_train=size, noise_rate=rate)
            expected = frame
            if size is not None:
                expected = expected.loc[expected.n_train.eq(size)]
            if rate is not None:
                expected = expected.loc[expected.noise_rate.eq(rate)]
            pd.testing.assert_frame_equal(view, expected)
            assert view.dtypes.equals(frame.dtypes)
            if not view.empty:
                view.loc[view.index[0], 'n_train'] = -999
pd.testing.assert_frame_equal(metrics, before_metrics)
pd.testing.assert_frame_equal(predictions, before_predictions)
assert _calls == [1] and len(_fits) == 12
pd.testing.assert_frame_equal(plot_data, metrics[plot_data.columns])
assert len(axes[0].lines) == 3 and len(axes[1].lines) == 4
for line, (rate, curve) in zip(axes[0].lines, plot_data.groupby('noise_rate', sort=True), strict=True):
    np.testing.assert_array_equal(line.get_xdata(), curve.train_pool_pct)
    np.testing.assert_array_equal(line.get_ydata(), 100 * curve.accuracy)
    assert line.get_label() == f'{100 * rate:g}% requested noise'
for line, (size, curve) in zip(axes[1].lines, plot_data.groupby('n_train', sort=True), strict=True):
    np.testing.assert_array_equal(line.get_xdata(), curve.requested_noise_pct)
    np.testing.assert_array_equal(line.get_ydata(), curve.actual_noise_pct)
    assert line.get_label() == f'n_train={size} rows'
for ax in axes:
    assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
    assert ax.get_ylim()[0] == 0
assert '48' in axes[0].get_ylabel() and '160' in axes[0].get_xlabel()
print('AP289_CHECK: parity, nested membership, 12 fresh fits, cached filters and figure data PASS')
'''


@pytest.fixture(scope='module')
def executed():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    for cell in notebook.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    notebook.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    notebook.cells.append(nbformat.v4.new_code_cell(CHECK))
    return NotebookClient(notebook, timeout=180, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT / 'notebooks')}}).execute()


def test_clean_kernel_offline_parity_and_figures(executed):
    code_cells = [c for c in executed.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in code_cells)
    outputs = [o for c in code_cells for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    images = [base64.b64decode(o.data['image/png']) for o in outputs
              if 'image/png' in o.get('data', {})]
    assert len(images) == 1 and images[0].startswith(b'\x89PNG\r\n\x1a\n')
    assert sum('text/html' in o.get('data', {}) for o in outputs) >= 6
    text = json.dumps(outputs)
    for value in ('AP289_CHECK', 'fixture_sha256', 'plan_sha256', 'not_reviewed',
                  'null (unknown)', 'actual_noise_pct', 'fitted_state_sha256'):
        assert value in text


def test_single_shared_runner_call_no_ui_classifier():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    source = '\n'.join(c.source for c in notebook.cells if c.cell_type == 'code')
    calls = [node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Call)]
    assert sum(isinstance(c.func, ast.Name) and c.func.id == 'run_example' for c in calls) == 1
    assert not any(isinstance(c.func, ast.Attribute) and c.func.attr in
                   {'fit', 'fit_transform', 'predict', 'predict_proba'} for c in calls)
    assert 'LogisticRegression' not in source


def test_persisted_run_all_outputs():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    cells = [c for c in notebook.cells if c.cell_type == 'code']
    assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
    outputs = [o for c in cells for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
