"""AP567: clean-kernel UI execution, shared-harness parity and offline guards."""
import ast
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/llm_difficulty_route_disagreement_offline.ipynb'

GUARD = '''
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
import socket
import subprocess
def forbidden(*args, **kwargs):
    raise AssertionError('AP567 forbids network, model loading, clients and subprocesses')
for name in ('connect', 'connect_ex'):
    setattr(socket.socket, name, forbidden)
for name in ('create_connection', 'getaddrinfo', 'gethostbyname'):
    setattr(socket, name, forbidden)
# Block heavyweight loaders before imports without importing their packages.
class NoModels:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'transformers', 'sentence_transformers', 'huggingface_hub', 'torch', 'datasets'}:
            forbidden()
sys.meta_path.insert(0, NoModels())
from src.routers import llm_router
llm_router._default_client_factory = forbidden
llm_router.LLMRouter.__init__ = forbidden
from examples import llm_difficulty_route_disagreement_offline as h
expected = h.run_example()
original_run, original_compare = h.run_example, h.compare_difficulties
calls = {'run': 0, 'compare': 0}
def traced_compare(*args, **kwargs):
    calls['compare'] += 1
    return original_compare(*args, **kwargs)
def traced_run():
    calls['run'] += 1
    return original_run()
h.run_example, h.compare_difficulties = traced_run, traced_compare
subprocess.Popen = forbidden
'''

CHECK = '''
assert calls == {'run': 1, 'compare': 3}
for condition in expected:
    for key in expected[condition]:
        pd.testing.assert_frame_equal(results[condition][key], expected[condition][key])
    shown = paired.loc[paired.condition.eq(condition)].drop(columns=['condition', 'review_status']).reset_index(drop=True)
    pd.testing.assert_frame_equal(shown, expected[condition]['paired'])
assert len(paired) == 12 and paired.review_status.eq('not_reviewed').all()
assert metadata['review_status'] == 'not_reviewed'
assert metadata['random_sampling'] is False and metadata['rng_seed'] is None
assert metadata['fixture_sha256'] == sha256(json.dumps({'reference': h.REFERENCE, 'within_tier': h.WITHIN_TIER, 'across_boundary': h.ACROSS_BOUNDARY}, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
assert metadata['harness_sha256'] == sha256((root / 'examples/llm_difficulty_route_disagreement_offline.py').read_bytes()).hexdigest()
assert metadata['mapping_source_sha256'] == sha256((root / 'src/routers/llm_router.py').read_bytes()).hexdigest()
assert all(metadata[k] is None for k in ('live_cost', 'live_latency', 'live_token_usage'))
assert summary.exact_agreement.tolist() == [4/6, 4/6]
assert summary.ordinal_mae.tolist() == [2/6, 2/6]
assert summary.tier_change_rate.tolist() == [0, 2/6]
assert witnesses.id.tolist() == ['s01', 's02']
assert witnesses.absolute_difference.tolist() == [1, 1]
assert witnesses.tier_changed.tolist() == [False, True]
assert len(axes.flat) == 4
for row, (condition, tables) in enumerate(results.items()):
    for col, key in enumerate(('difficulty_matrix', 'tier_matrix')):
        ax = axes[row, col]
        assert (ax.images[0].get_array() == tables[key].to_numpy()).all()
        assert ax.images[0].get_clim() == (0, 3)
        assert ax.get_xlabel().startswith('Candidate')
        assert ax.get_ylabel().startswith('Reference')
        assert 'n_ids=6' in ax.get_title()
        assert ax.images[0].colorbar.ax.get_ylabel() == 'ID count (total=6 per matrix)'
'''


@pytest.fixture(scope='module')
def executed():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell(CHECK))
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_clean_execution_semantics_and_figures(executed):
    outputs = [o for c in executed.cells if c.cell_type == 'code' for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    assert sum('text/html' in o.get('data', {}) for o in outputs) == 8


def test_ui_delegates_and_warns_without_mapping_copy():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    code = '\n'.join(c.source for c in nb.cells if c.cell_type == 'code')
    tree = ast.parse(code)
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
    for name in ('run_example', 'compare_difficulties'):
        assert sum(isinstance(n.func, ast.Name) and n.func.id == name for n in calls) == 1
    assert not any(isinstance(n, (ast.FunctionDef, ast.Lambda)) for n in ast.walk(tree))
    assert 'difficulty_to_tier' not in code and 'LLMRouter(' not in code
    text = '\n'.join(c.source for c in nb.cells if c.cell_type == 'markdown')
    for warning in ('SYNTHETIC', 'not_reviewed', 'no randomness', 'NOT gold routing', 'week04:34', 'OPEN'):
        assert warning in text


def test_saved_run_all_outputs():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    code = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in code] == list(range(1, len(code) + 1))
    outputs = [o for c in code for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    assert sum('text/html' in o.get('data', {}) for o in outputs) == 8
    visible = '\n'.join(o.get('data', {}).get('text/plain', '') + o.get('data', {}).get('text/markdown', '') for o in outputs)
    for value in ('fixture_sha256', 'difficulty_reference', 'tier_candidate', 'ordinal_mae', 'not_reviewed', 'n_ids=6'):
        assert value in visible
