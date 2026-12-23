"""AP310: fresh offline kernel, paired ledger, plot and serial override guards."""
import ast
import base64
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

from examples import cascade_local_contribution_offline as demo

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/cascade_local_contribution_offline.ipynb'

GUARD = '''
import socket
import sys
import types
def forbidden(*a, **kw):
    raise AssertionError('offline: network/model client forbidden')
socket.socket.connect = forbidden
socket.socket.connect_ex = forbidden
socket.create_connection = forbidden
socket.getaddrinfo = forbidden
poison = types.ModuleType('src.llm_client')
poison.__getattr__ = forbidden
sys.modules['src.llm_client'] = poison
from examples import cascade_local_contribution_offline as harness
original_run = harness.run_example
expected = original_run()
calls = []
def spy():
    calls.append(1)
    return original_run()
harness.run_example = spy
'''

CHECK = '''
assert payload == expected and calls == [1]
assert len(rows) == 10 and len(paired) == 5 and len(ledger) == 45
assert summaries.calls_count.tolist() == [27, 18]
assert summaries.cost_usd.tolist() == [None, None]
assert summaries.latency_s.tolist() == [None, None]
assert reconciliation.ledger_matches_row.all() and reconciliation.ledger_matches_trace.all()
assert rows.groupby('config').correct.sum().to_dict() == {'three_tier': 4, 'two_tier': 5}
for run in payload['runs']:
    view = filter_table(ledger, ident=run['id'], config=run['config'])
    assert view.vote.tolist() == [c['vote'] for c in run['ledger']]
    assert view.tier.tolist() == [c['tier'] for c in run['ledger']]
    for field in ('cost_usd', 'latency_s'):
        assert view[field].tolist() == [c['meta'].get(field) for c in run['ledger']]
assert counts.calls_count.sum() == 45
assert counts.groupby(['config','tier']).calls_count.sum().to_dict() == {
 ('three_tier','local'):15, ('three_tier','flash'):9, ('three_tier','pro'):3,
 ('two_tier','local'):0, ('two_tier','flash'):15, ('two_tier','pro'):3}
for ax, metric in zip(axes, ('cost_usd','latency_s','correctness')):
    values = deltas['delta_two_minus_three_' + metric].dropna().astype(float).tolist()
    assert [p.get_height() for p in ax.patches] == values
    assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
    assert sum(t.get_text() == 'unknown' for t in ax.texts) == (metric != 'correctness')
for ident in ['all', *paired.id, 'missing']:
    for config in ['all', 'three_tier', 'two_tier', 'missing']:
        source = selector.replace("selected_id = 'local_wrong'", 'selected_id = ' + repr(ident))
        source = source.replace("selected_config = 'all'", 'selected_config = ' + repr(config))
        # Exercise the actual selector, including displayed tables and plot, without output explosion.
        old_display, old_show = display, plt.show
        display, plt.show = lambda *a: None, lambda: None
        try:
            exec(source, globals())
        finally:
            display, plt.show = old_display, old_show
            plt.close('all')
        expected_rows = [r for r in payload['rows'] if (ident == 'all' or r['id'] == ident)
                         and (config == 'all' or r['config'] == config)]
        assert selected_rows.to_dict('records') == expected_rows
        assert selected_counts.calls_count.sum() == len(selected_ledger)
        assert len(selected_pairs) == (5 if ident == 'all' else 0 if ident == 'missing' else 1)
        assert sample.review_status.eq('not_reviewed').all()
        for ax, metric in zip(selected_axes, ('cost_usd','latency_s','correctness')):
            assert [p.get_height() for p in ax.patches] == selected_deltas[
                'delta_two_minus_three_' + metric].dropna().astype(float).tolist()
assert payload == expected and calls == [1]
'''


def test_clean_kernel_ledger_filters_and_plot():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    selector = next(c.source for c in nb.cells if c.cell_type == 'code'
                    and c.source.startswith('selected_id ='))
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell('selector = ' + repr(selector) + '\n' + CHECK))
    result = NotebookClient(nb, timeout=120, kernel_name='python3',
                            resources={'metadata': {'path': str(ROOT)}}).execute()
    outputs = [o for c in result.cells if c.cell_type == 'code' for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    images = [base64.b64decode(o.data['image/png']) for o in outputs
              if 'image/png' in o.get('data', {})]
    assert len(images) == 2
    assert all(image.startswith(b'\x89PNG\r\n\x1a\n') for image in images)


@pytest.mark.parametrize('fail_config', ['three_tier', 'two_tier'])
def test_override_restored_on_each_branch_failure(monkeypatch, fail_config):
    original_tiers = demo.cascade.TIERS
    original_runtime = demo.cascade.run_self_consistency_cascade
    seen = []

    def fail(*args, **kwargs):
        seen.append(tuple(demo.cascade.TIERS))
        if tuple(demo.cascade.TIERS) == demo.CONFIGS[fail_config]:
            raise RuntimeError('injected harness failure')
        return original_runtime(*args, **kwargs)

    monkeypatch.setattr(demo.cascade, 'run_self_consistency_cascade', fail)
    with pytest.raises(RuntimeError, match='injected harness failure'):
        demo.run_example()
    assert demo.cascade.TIERS is original_tiers
    assert seen[-1] == demo.CONFIGS[fail_config]


def test_shared_harness_once_and_saved_outputs():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    codes = [c for c in nb.cells if c.cell_type == 'code']
    source = '\n'.join(c.source for c in codes if not c.source.startswith('from pathlib'))
    tree = ast.parse(source)
    for name in ('run_example', 'comparison_tables'):
        assert sum(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                   and n.func.id == name for n in ast.walk(tree)) == 1
    assert all(c.execution_count is not None for c in codes)
    assert not any(o.output_type == 'error' for c in codes for o in c.outputs)
    assert sum('image/png' in o.get('data', {}) for c in codes for o in c.outputs) == 2
