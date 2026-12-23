"""AP288: actual UI sources, clean-kernel offline parity and chart provenance."""
import ast
import base64
from copy import deepcopy
import json
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/verify_oracle_control_offline.ipynb'
GUARD = '''
import socket
from unittest.mock import patch
def _blocked(*args, **kwargs):
    raise AssertionError('AP288 forbids network, DNS and default model clients')
for _name in ('connect', 'connect_ex'):
    setattr(socket.socket, _name, _blocked)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _blocked)
from src.chains import chain as _chain
_chain._default_client_factory = _blocked
from examples import verify_oracle_control_offline as _harness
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
pd.testing.assert_frame_equal(rows, pd.DataFrame(deepcopy(_expected['rows']), dtype=object))
pd.testing.assert_frame_equal(pairs, pd.json_normalize(deepcopy(_expected['pairs'])))
assert runs == _expected['runs']
assert seed == 203 and len(rows) == 28 and len(pairs) == 14
assert fixture_sha256 == _harness.digest(cached['fixture'])
assert scoring_sha256 == _harness.digest(cached['fixture']['scoring'])
assert rows.cost_usd.isna().all() and pairs.delta_cost_usd.isna().all()
assert summary.cost_usd.isna().all()
assert summary.n_runs.tolist() == [7] * 4
assert trace_table.review_status.eq('not_reviewed').all()
assert selected.review_status.eq('not_reviewed').all()
assert len(selected) == 10 and len(selected_events) == 3
assert selected.shared_ledger_equal.dropna().eq(True).all()
assert 'retry Solve' in selected.next_action.values
assert len(trace_table) == sum(rows.calls)
assert len(events) == sum(rows.verify_rounds)
for run in runs:
    trace = filter_cached(trace_table, run['id'], run['config'], run['arm'])
    assert trace.step.tolist() == [t['step'] for t in run['result']['traces']]
    assert trace.attempt.tolist() == [t['attempt'] for t in run['result']['traces']]
    for record, call, source in zip(trace.to_dict('records'), run['ledger'], run['result']['traces']):
        assert record['parsed_json'] == source.get('parsed_json')
        assert record['error'] == source.get('error')
        assert record['prompt'] == call['prompt']
        assert record['response'] == call['response']['text']
for row in cached['rows']:
    event_view = filter_cached(events, row['id'], row['config'], row['arm'])
    assert event_view.drop(columns=['id', 'config', 'arm', 'review_status']).to_dict('records') == row['events']
for ax, (metric, unit) in zip(axes.flat, metrics):
    assert ax.lines[0].get_ydata().tolist() == pairs[metric].tolist()
    assert ax.get_xlabel() and ax.get_ylabel() == unit and ax.get_legend()
    assert 'observed' in ax.get_title() and 'oracle' in ax.get_title()
    assert len(ax.lines[0].get_ydata()) == 14
assert accuracy_ax.get_ylim()[0] == 0
assert accuracy_ax.get_xlabel() and accuracy_ax.get_ylabel() and accuracy_ax.get_legend()
assert [p.get_height() for p in accuracy_ax.patches] == (summary.final_solve_correct_true.tolist() + summary.delivered_correct_true.tolist())
for _, s in summary.iterrows():
    group = rows[(rows.config == s.config) & (rows.arm == s.arm)]
    for col in ('final_solve_correct', 'delivered_correct'):
        assert s[col + '_n'] == group[col].notna().sum()
        assert s[col + '_true'] == group[col].eq(True).sum()
        assert s[col + '_accuracy'] == s[col + '_true'] / s[col + '_n']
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


def test_clean_run_all_offline_and_visible_outputs(executed):
    codes = [c for c in executed.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in codes)
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    images = [base64.b64decode(o.data['image/png']) for o in outputs
              if 'image/png' in o.get('data', {})]
    assert len(images) == 2
    assert all(img.startswith(b'\x89PNG\r\n\x1a\n') for img in images)
    text = json.dumps(outputs)
    for value in ('not_reviewed', 'fixture_sha256', 'scoring_sha256', 'unknown',
                  'observed minus oracle', 'synthetic_locked_solve_tape'):
        assert value in text


@pytest.fixture(scope='module')
def namespace():
    import socket
    from src.chains import chain
    from examples import verify_oracle_control_offline as helper
    with pytest.MonkeyPatch.context() as mp:
        for obj, names in ((socket.socket, ('connect', 'connect_ex')),
                           (socket, ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr')),
                           (chain, ('_default_client_factory',)), (helper, ('run_example',))):
            for name in names:
                mp.setattr(obj, name, getattr(obj, name))
        mp.chdir(ROOT / 'notebooks')
        ns = {}
        exec(GUARD, ns)
        for cell in json.loads(NOTEBOOK.read_text())['cells']:
            if cell['cell_type'] == 'code':
                exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
        exec(CHECK, ns)
        yield ns
        ns['plt'].close('all')


@pytest.mark.parametrize('filters', [{}, {'id': 'repair'}, {'config': 'C3'},
    {'arm': 'observed'}, {'id': 'false_reject_harm', 'config': 'C3'},
    {'id': 'unknown', 'config': 'C2', 'arm': 'observed'},
    {'id': 'missing_solve'}, {'id': 'verify_error'}, {'id': 'reject_exhausted'},
    {'id': 'absent'}, {'config': 'C1'}, {'arm': 'absent'}])
def test_filters_exact_schema_nested_nonmutation_and_no_rerun(namespace, filters):
    ns = namespace
    for name in ('rows', 'pairs', 'events', 'trace_table'):
        table = ns[name]
        original = deepcopy(table.to_dict('records'))
        available = {k: v for k, v in filters.items() if k in table.columns}
        view = ns['filter_cached'](table, **available)
        expected = table
        for key, value in available.items():
            expected = expected[expected[key].eq(value)]
        pd.testing.assert_frame_equal(view, expected)
        assert view.dtypes.equals(table.dtypes)
        if not view.empty:
            view.iloc[0, view.columns.get_loc('id')] = 'MUTATED'
            for column in view.columns:
                for item in view[column]:
                    if isinstance(item, dict):
                        item['POISON'] = True
                    elif isinstance(item, list):
                        item.append('POISON')
        assert table.to_dict('records') == original
    assert ns['cached'] == ns['_expected']
    assert ns['_calls'] == [1]


def test_exactly_one_call_and_no_gold_or_chain_reimplementation():
    nb = json.loads(NOTEBOOK.read_text())
    source = '\n'.join(''.join(c['source']) for c in nb['cells'] if c['cell_type'] == 'code')
    tree = ast.parse(source)
    assert sum(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
               and n.func.attr == 'run_example' for n in ast.walk(tree)) == 1
    assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                   and n.func.id in {'run_chain', 'score_run', 'ScheduleFactory'} for n in ast.walk(tree))
