"""AP292: actual clean-kernel execution, cached UI and figure data parity."""
import ast
import base64
from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/phobert_temperature_equivalence_offline.ipynb'

GUARD = '''
import importlib.abc
import socket
import sys
def blocked(*a, **kw):
    raise AssertionError('AP292 forbids network and heavy model backends')
class RejectBackends(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch', 'transformers', 'onnxruntime', 'pyvi', 'openai', 'anthropic', 'requests', 'httpx'}:
            blocked()
sys.meta_path.insert(0, RejectBackends())
for name in ('connect', 'connect_ex'):
    setattr(socket.socket, name, blocked)
for name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, name, blocked)
from src.routers.phobert import PhoBERTRouter
for name in ('_load_local_checkpoint', '_load_pytorch_logits_fn', '_load_onnx_logits_fn'):
    setattr(PhoBERTRouter, name, blocked)
from examples import phobert_temperature_equivalence_offline as helper
original = helper.run_equivalence
expected = original()
calls = []
def spy():
    calls.append(1)
    return original()
helper.run_equivalence = spy
'''

CHECK = '''
pd.testing.assert_frame_equal(table, expected['table'])
assert calls == [1]
assert config_sha256 == helper.fixture_hash() == expected['config_sha256']
assert provenance['model_inference_measured'] is False
assert len(table) == 192 and table.fixture_id.nunique() == 6
assert table.analytic_eligibility_matches.all()
assert len(equivalent) == 96 and equivalent.matches_reference.all()
assert summary.decisions.tolist() == [24] * 8
assert summary.route_changes.sum() > 0
assert len(view) == 8 and view.review_status.eq('not_reviewed').all()
assert {'p_local','p_flash','p_pro','logit_cutoff','eligible_heads','route','reference_route','matches_reference'} <= set(view)
assert len(filter_cached(table)) == 192
assert len(filter_cached(table, temperature=2, tau=.7, threshold_mode='fixed')) == 6
empty = filter_cached(table, fixture_id='missing')
assert empty.empty and empty.dtypes.equals(table.dtypes)
mutated = filter_cached(table)
mutated.loc[mutated.index[0], 'route'] = -100
pd.testing.assert_frame_equal(table, cached['table'])
for i, head in enumerate(HEADS):
    np.testing.assert_array_equal(axes[0].lines[i].get_ydata(), witnesses['p_' + head])
np.testing.assert_array_equal(axes[0].lines[3].get_ydata(), [.5, .5])
assert witnesses.loc[0, 'route'] == 0 and witnesses.loc[0, 'p_pro'] > witnesses.loc[0, 'p_local']
fallback = witnesses[witnesses.fixture_id.eq('fallback_pro')].iloc[0]
assert fallback.route == 2 and fallback.eligible_count == 0
expected_heights = []
for mode in ('fixed', 'equivalent'):
    expected_heights.extend(summary[summary.threshold_mode.eq(mode)].sort_values('temperature').route_changes)
assert [p.get_height() for p in axes[1].patches] == expected_heights
for ax in axes:
    assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
    assert ax.get_ylim()[0] == 0
assert calls == [1]
'''


def test_one_harness_call_and_clean_kernel_parity():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    tree = ast.parse('\n'.join(c.source for c in nb.cells if c.cell_type == 'code'))
    assert sum(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
               and n.func.id == 'run_equivalence' for n in ast.walk(tree)) == 1
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell(CHECK))
    executed = NotebookClient(nb, timeout=120, kernel_name='python3',
                             resources={'metadata': {'path': str(ROOT)}}).execute()
    codes = [c for c in executed.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in codes)
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    images = [base64.b64decode(o.data['image/png']) for o in outputs
              if 'image/png' in o.get('data', {})]
    assert len(images) == 1 and images[0].startswith(b'\x89PNG\r\n\x1a\n')
    assert sum('text/html' in o.get('data', {}) for o in outputs) >= 3
