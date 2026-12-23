"""AP267: execute the actual pandas UI offline, including clean-kernel parity."""
from copy import deepcopy
import ast
import base64
import json
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/93_phobert_margin_sensitivity_offline.ipynb'

# Installed inside both the clean kernel and the in-process execution, before
# importing the harness. Guard backend methods AND imports, sockets AND DNS.
GUARD = '''
import importlib.abc
import socket
import sys
def _blocked(*args, **kwargs):
    raise AssertionError('AP267 forbids network, DNS and real model backends')
class _RejectBackends(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch', 'transformers', 'onnxruntime', 'openai', 'anthropic', 'requests', 'httpx'}:
            _blocked()
sys.meta_path.insert(0, _RejectBackends())
for _name in ('connect', 'connect_ex'):
    setattr(socket.socket, _name, _blocked)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _blocked)
from src.routers.phobert import PhoBERTRouter
for _name in ('_load_local_checkpoint', '_load_pytorch_logits_fn', '_load_onnx_logits_fn'):
    setattr(PhoBERTRouter, _name, _blocked)
from examples import phobert_margin_sensitivity_offline as _harness
_original = _harness.run_sensitivity
_expected = _original()
_calls = []
def _spy():
    _calls.append(1)
    return _original()
_harness.run_sensitivity = _spy
'''

CHECK = '''
for key in ('table', 'details', 'transitions'):
    pd.testing.assert_frame_equal(globals()[key], _expected[key])
assert _calls == [1]
assert len(details) == 384
assert table.decision_denominator.tolist() == [96] * 4
assert table.probability_denominator.tolist() == [288] * 4
assert table.route_changes.tolist() == [0, 24, 24, 24]
assert table.route_change_rate.tolist() == [0, .25, .25, .25]
assert provenance['model_inference_measured'] is False
assert provenance['measurement_kind'] == 'synthetic_logit_sensitivity'
assert seed == 206 and fixture_sha256 == _harness.fixture_hash()
assert sample.review_status.eq('not_reviewed').all()
assert selected_transitions['count'].sum() == len(selected) == 64
assert selected.changed.sum() == 16
for level in table.noise_level:
    trace = filter_cached(details, noise_level=level)
    rebuilt = trace.groupby(['noise_level', 'baseline_tier', 'perturbed_tier'], as_index=False).size().rename(columns={'size': 'count'})
    pd.testing.assert_frame_equal(rebuilt, filter_cached(transitions, noise_level=level))
assert [patch.get_height() for patch in axes[0].patches] == [0, 25, 25, 25]
for ax in axes:
    assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
    assert ax.get_ylim()[0] == 0
assert axes[1].lines[0].get_ydata().tolist() == table.max_abs_probability_delta.tolist()
assert axes[1].lines[1].get_ydata().tolist() == table.mean_abs_probability_delta.tolist()
'''


@pytest.fixture(scope='module')
def executed():
    import nbformat
    from nbclient import NotebookClient
    nb = nbformat.read(NOTEBOOK, as_version=4)
    # Never trust persisted outputs: execute every source cell in a new kernel.
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell(CHECK))
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_clean_kernel_numeric_parity_and_output(executed):
    codes = [c for c in executed.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in codes)
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    images = [base64.b64decode(o.data['image/png']) for o in outputs
              if 'image/png' in o.get('data', {})]
    assert images and all(image.startswith(b'\x89PNG\r\n\x1a\n') for image in images)
    assert sum('text/html' in o.get('data', {}) for o in outputs) >= 7
    text = json.dumps(outputs)
    for value in ('synthetic_logit_sensitivity', 'model_inference_measured=false', 'not_reviewed', 'fixture_sha256'):
        assert value in text


@pytest.fixture(scope='module')
def namespace():
    # monkeypatch context restores guards after this isolated in-process run.
    with pytest.MonkeyPatch.context() as mp:
        import socket
        import sys
        from src.routers.phobert import PhoBERTRouter
        from examples import phobert_margin_sensitivity_offline as helper
        mp.setattr(sys, 'meta_path', list(sys.meta_path))
        for obj, names in ((socket.socket, ('connect', 'connect_ex')),
                           (socket, ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr')),
                           (PhoBERTRouter, ('_load_local_checkpoint', '_load_pytorch_logits_fn', '_load_onnx_logits_fn')),
                           (helper, ('run_sensitivity',))):
            for name in names:
                mp.setattr(obj, name, getattr(obj, name))
        mp.chdir(ROOT / 'notebooks')
        ns = {}
        exec(GUARD, ns)
        for cell in json.loads(NOTEBOOK.read_text())['cells']:
            if cell['cell_type'] == 'code':
                exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
        exec(CHECK, ns)
    return ns


@pytest.mark.parametrize('filters,n', [({}, 384), ({'noise_level': 0}, 96),
    ({'baseline_tier': 0}, 256), ({'baseline_tier': 2}, 128),
    ({'noise_level': .00001, 'baseline_tier': 0}, 64),
    ({'noise_level': -1}, 0), ({'baseline_tier': 1}, 0),
    ({'noise_level': .01, 'baseline_tier': -1}, 0)])
def test_filters_cached_schema_and_nested_nonmutation(namespace, filters, n):
    ns = namespace
    original = deepcopy(ns['details'].to_dict('records'))
    cached = deepcopy(ns['cached']['details'].to_dict('records'))
    view = ns['filter_cached'](ns['details'], **filters)
    assert len(view) == n
    assert view.columns.tolist() == ns['details'].columns.tolist()
    assert view.dtypes.equals(ns['details'].dtypes)
    for name, value in filters.items():
        assert view[name].eq(value).all()
    if n:
        view.iloc[0]['baseline_probabilities'][0] = -123
        view.loc[view.index[0], 'baseline_tier'] = -1
    assert original == ns['details'].to_dict('records')
    assert cached == ns['cached']['details'].to_dict('records')
    assert ns['_calls'] == [1]


def test_exactly_one_harness_call_in_notebook():
    nb = json.loads(NOTEBOOK.read_text())
    tree = ast.parse('\n'.join(''.join(c['source']) for c in nb['cells'] if c['cell_type'] == 'code'))
    assert sum(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
               and n.func.id == 'run_sensitivity' for n in ast.walk(tree)) == 1
