"""AP384: semantic notebook outputs, frozen input, offline fresh-kernel replay."""
import ast
import base64
from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/cascade_cross_tier_dependence_offline.ipynb'

GUARD = '''
import socket, sys, types
def denied(*a, **kw):
    raise AssertionError('offline: network/default client forbidden')
socket.socket.connect = denied
socket.socket.connect_ex = denied
socket.create_connection = denied
socket.getaddrinfo = denied
poison = types.ModuleType('src.llm_client')
poison.__getattr__ = denied
sys.modules['src.llm_client'] = poison
from copy import deepcopy
from examples import cascade_cross_tier_dependence_offline as harness
fixture = harness.fixed_fixture()
before = deepcopy(fixture)
original_run = harness.run_example
expected = original_run(fixture)
invocations = []
def spy():
    invocations.append(1)
    return original_run(fixture)
harness.run_example = spy
'''

CHECK = '''
assert payload == expected and invocations == [1]
assert fixture == before
assert len(rows) == 16 and len(ledger) == 78
assert summary.calls_count.tolist() == [36, 42]
assert summary.final_accuracy.tolist() == [.75, .5]
assert summary.flash_conditional_accuracy.tolist() == [1., 0.]
assert summary.pro_given_escalated.tolist() == ['unknown (0/0)', '2/2 = 100.0%']
assert summary.flash_potential.tolist() == ['4/8 = 50.0%'] * 2
assert summary.latency_s.tolist() == [48., 72.]
assert abs(summary.cost_usd.iloc[0] - .144) < 1e-12
assert abs(summary.cost_usd.iloc[1] - .744) < 1e-12
assert rate_text({'count':0, 'denominator':0, 'rate':None}) == 'unknown (0/0)'
assert marginals.drop(columns='regime').iloc[:3].reset_index(drop=True).equals(marginals.drop(columns='regime').iloc[3:].reset_index(drop=True))
assert votes.drop(columns='regime').iloc[:9].reset_index(drop=True).equals(votes.drop(columns='regime').iloc[9:].reset_index(drop=True))
assert call_counts.loc['complementary'].tolist() == [24, 12, 0]
assert call_counts.loc['overlapping'].tolist() == [24, 12, 6]
for source in (rows, ledger):
    for ident in ['all', *rows.id.unique(), 'missing']:
        for regime in ['all', 'complementary', 'overlapping', 'missing']:
            got = filter_table(source, ident=ident, regime=regime)
            wanted = [r for r in source.to_dict('records') if (ident == 'all' or r['id'] == ident) and (regime == 'all' or r['regime'] == regime)]
            assert got.to_dict('records') == wanted
assert selected_rows.id.tolist() == ['q04', 'q04']
assert len(selected_ledger) == 12 and rows.review_status.eq('not_reviewed').all()
for row in payload['rows']:
    got = filter_table(ledger, ident=row['id'], regime=row['regime'])
    assert got.drop(columns='regime').to_dict('records') == row['ledger']
for ax, field in zip(axes, ['flash_conditional_accuracy', 'final_accuracy', 'cost_usd', 'latency_s']):
    assert [p.get_height() for p in ax.patches] == summary[field].tolist()
    assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
    assert ax.get_ylim()[0] == 0
assert fixture == before and payload == expected
'''


def test_fresh_kernel_semantics_and_offline_guards():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell(CHECK))
    result = NotebookClient(nb, timeout=120, kernel_name='python3',
        resources={'metadata': {'path': str(ROOT)}}).execute()
    outputs = [o for c in result.cells if c.cell_type == 'code' for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    images = [base64.b64decode(o.data['image/png']) for o in outputs if 'image/png' in o.get('data', {})]
    assert len(images) == 1 and images[0].startswith(b'\x89PNG\r\n\x1a\n')


def test_saved_outputs_and_single_shared_replay():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    code = [c for c in nb.cells if c.cell_type == 'code']
    tree = ast.parse('\n'.join(c.source for c in code))
    assert sum(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
               and n.func.id == 'run_example' for n in ast.walk(tree)) == 1
    assert all(c.execution_count is not None for c in code)
    assert not any(o.output_type == 'error' for c in code for o in c.outputs)
    assert sum('image/png' in o.get('data', {}) for c in code for o in c.outputs) == 1
