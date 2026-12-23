"""AP291: actual notebook, fresh offline kernel, ledger and chart parity."""
import ast
import base64
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/hybrid_cascade_comparison_offline.ipynb'

GUARD = '''
import socket
import sys
import types
def _forbidden(*args, **kwargs):
    raise AssertionError('AP291 forbids network, DNS and default model clients')
for _name in ('connect', 'connect_ex'):
    setattr(socket.socket, _name, _forbidden)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _forbidden)
_poison = types.ModuleType('src.llm_client')
_poison.__getattr__ = _forbidden
sys.modules['src.llm_client'] = _poison
from examples import hybrid_cascade_comparison_offline as _harness
_original = _harness.run_example
_expected = _original()
_calls = []
def _spy():
    _calls.append(1)
    return _original()
_harness.run_example = _spy
'''

CHECK = '''
from copy import deepcopy
assert payload == _expected and _calls == [1]
expected_pairs, expected_summary = _harness.comparison_tables(_expected)
pd.testing.assert_frame_equal(paired, expected_pairs)
pd.testing.assert_frame_equal(policy_summaries, expected_summary)
assert fixture_sha256 == _harness.content_hash(payload['fixture'])
assert len(paired) == 5 and len(cached['rows']) == 10
assert len(cached['dispatch']) == 25 and sum(cached['routers'].calls_count) == 5
assert cached['reconciliation'].ledger_matches.all()
assert sample.review_status.eq('not_reviewed').all()
assert selected.calls_local.tolist() == [0] and selected.calls_flash.tolist() == [0]
assert selected.calls_pro.tolist() == [1] and selected_dispatch.tier.tolist() == ['pro']
for ledger in payload['dispatch_ledgers']:
    selected_calls = filter_cached(cached['dispatch'], policy=ledger['policy'], ident=ledger['id'])
    assert selected_calls.tier.tolist() == [c['tier'] for c in ledger['calls']]
    for field in ('cost_usd', 'latency_s'):
        assert selected_calls[field].tolist() == [c['meta'].get(field) for c in ledger['calls']]
    selected_row = filter_cached(cached['rows'], policy=ledger['policy'], ident=ledger['id']).iloc[0]
    assert selected_row.calls_count == len(ledger['calls'])
    for tier in ('local', 'flash', 'pro'):
        assert selected_row['calls_' + tier] == sum(c['tier'] == tier for c in ledger['calls'])
for _, pair in paired.iterrows():
    assert pair.calls_avoided == pair.cascade_calls_count - pair.hybrid_calls_count
    for field in ('total_cost_usd', 'model_latency_s', 'accounted_latency_s'):
        a, b = pair['cascade_' + field], pair['hybrid_' + field]
        delta = pair['hybrid_minus_cascade_' + field]
        assert delta is None if a is None or b is None else abs(delta - (b-a)) < 1e-12
unknown = filter_cached(cached['rows'], ident='unknown_0')
for field in ('model_cost_usd', 'total_cost_usd', 'model_latency_s', 'accounted_latency_s'):
    assert unknown[field].tolist() == [None, None]
    assert policy_summaries[field].tolist() == [None, None]
assert payload['calls_avoided'] == 5
assert policy_summaries.calls_count.tolist() == [15, 10]
assert policy_summaries.router_latency_s.tolist() == [0., .625]
assert policy_summaries.router_cost_usd.tolist() == [0., .0025]
assert provenance['seed'] is None and provenance['main_router_selected'] is False
assert provenance['live_api_cost_usd'] is None
pd.testing.assert_frame_equal(plot_data['counts'], policy_summaries[plot_data['counts'].columns])
pd.testing.assert_frame_equal(plot_data['avoided'], paired[['id', 'calls_avoided']])
pd.testing.assert_frame_equal(plot_data['telemetry'], cached['rows'][plot_data['telemetry'].columns])
assert [p.get_height() for p in axes[0].patches] == [10, 4, 1, 6, 2, 2]
assert [p.get_height() for p in axes[1].patches] == paired.calls_avoided.tolist()
for ax, field, router_field in ((axes[2], 'model_latency_s', 'router_latency_s'),
                                (axes[3], 'model_cost_usd', 'router_cost_usd')):
    expected_model = [v for v in cached['rows'][field] if v is not None]
    assert [p.get_height() for p in ax.patches] == expected_model + cached['rows'][router_field].tolist()
    assert len([t for t in ax.texts if t.get_text() == 'total null']) == 2
for ax in axes:
    assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
    assert ax.get_ylim()[0] == 0
snapshot = deepcopy(payload)
for policy in ('all', 'cascade', 'hybrid', 'missing'):
    for ident in ('all', *paired.id, 'missing'):
        result = filter_cached(cached['rows'], policy=policy, ident=ident)
        expected = [r for r in payload['rows'] if (policy == 'all' or r['policy'] == policy)
                    and (ident == 'all' or r['id'] == ident)]
        assert result.to_dict('records') == expected
        assert result.columns.tolist() == cached['rows'].columns.tolist()
        assert result.dtypes.equals(cached['rows'].dtypes)
        if len(result):
            result.iloc[0, result.columns.get_loc('branch')] = 'tampered'
assert payload == snapshot and _calls == [1]
assert filter_cached(cached['rows']).to_dict('records') == payload['rows']
# Rerun the real selector cell, not just a separately constructed filter.
exec(_selector_source, globals())
assert _calls == [1] and sample.review_status.eq('not_reviewed').all()
'''


@pytest.fixture(scope='module')
def executed():
    import nbformat
    from nbclient import NotebookClient
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    selector = next(c.source for c in nb.cells if c.cell_type == 'code'
                    and c.source.startswith("selected_policy ="))
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell('_selector_source = ' + repr(selector) + '\n' + CHECK))
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_clean_kernel_offline_payload_ledgers_and_charts(executed):
    codes = [c for c in executed.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in codes)
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    images = [base64.b64decode(o.data['image/png']) for o in outputs
              if 'image/png' in o.get('data', {})]
    assert len(images) == 2
    assert all(image.startswith(b'\x89PNG\r\n\x1a\n') for image in images)
    assert sum('text/html' in o.get('data', {}) for o in outputs) >= 9
    text = json.dumps(outputs)
    for value in ('not_reviewed', 'fixture_sha256', 'direct_pro', 'hard_direct_2', 'None'):
        assert value in text


def test_one_harness_execution_and_shared_tables():
    nb = json.loads(NOTEBOOK.read_text())
    source = '\n'.join(''.join(c['source']) for c in nb['cells'] if c['cell_type'] == 'code')
    tree = ast.parse(source)
    for name in ('run_example', 'comparison_tables'):
        assert sum(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                   and n.func.id == name for n in ast.walk(tree)) == 1
    assert 'run_hybrid_cascade(' not in source and 'run_self_verify_cascade(' not in source


def test_presentation_owned_by_notebook_not_external_ap291_helper():
    """AP7013: FIX scope by owning presentation here; keep accounting shared."""
    nb = json.loads(NOTEBOOK.read_text())
    source = '\n'.join(''.join(c['source']) for c in nb['cells'] if c['cell_type'] == 'code')
    tree = ast.parse(source)
    assert 'hybrid_cascade_comparison_view' not in source
    definitions = {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
    assert {'build_views', 'filter_cached', 'draw_charts'} <= definitions
    assert not {'reconcile', 'ledger_totals', 'total', 'run_example', 'comparison_tables'} & definitions
    imported = {alias.name for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
                and node.module == 'examples.hybrid_cascade_comparison_offline'
                for alias in node.names}
    assert {'reconcile', 'ledger_totals', 'total', 'run_example', 'comparison_tables'} <= imported
