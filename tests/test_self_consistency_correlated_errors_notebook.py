"""AP287: clean-kernel, network-denied semantic checks against AP202."""
import ast
import base64
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/self_consistency_correlated_errors_offline.ipynb'

GUARD = '''
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd().parent if Path.cwd().name == 'notebooks' else Path.cwd()))
import socket
def _denied(*args, **kwargs):
    raise AssertionError('AP287 forbids network and DNS')
for _name in ('connect', 'connect_ex'):
    setattr(socket.socket, _name, _denied)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _denied)
from examples import self_consistency_correlated_errors_offline as _harness
_original = _harness.run_example
_expected = _original()
_calls = []
def _spy():
    _calls.append(1)
    return _original()
_harness.run_example = _spy
'''

CHECK = '''
import hashlib
from copy import deepcopy
assert _calls == [1]
assert payload == _expected
assert seed is None
assert fixture_sha256 == hashlib.sha256(_harness.canonical_json(payload['fixture']).encode()).hexdigest()
assert provenance['model_inference_measured'] is False
assert positions.correct.tolist() == [2]*6
assert positions.denominator.tolist() == [8]*6
assert pairs.both_wrong.tolist() == [4]*3 + [6]*3
assert pairs.same_wrong.tolist() == [0]*3 + [4]*3
assert pairs.denominator.tolist() == [8]*6
for s in _expected['summaries']:
    r = s['regime']
    for metric in metrics.metric.unique():
        actual = metrics[metrics.regime.eq(r) & metrics.metric.eq(metric)].iloc[0]
        assert actual['count'] == s[metric]['count']
        assert actual.denominator == s[metric]['denominator']
        assert actual.rate == s[metric]['count'] / s[metric]['denominator']
    actual_resource = resources[resources.regime.eq(r)].iloc[0]
    for key in ('calls_count', 'cost_usd', 'latency_s'):
        assert abs(actual_resource[key] - s[key]) < 1e-12
    subset = ledger[ledger.regime.eq(r)]
    assert subset.calls.sum() == s['calls_count']
    for tier, count in s['calls_by_tier'].items():
        assert subset[subset.tier.eq(tier)].calls.sum() == count
    assert abs(subset.cost_usd.sum() - s['cost_usd']) < 1e-12
    assert abs(subset.latency_s.sum() - s['latency_s']) < 1e-12
    assert set(queries[queries.regime.eq(r)].id) == {'q'+str(i) for i in range(8)}
for row in _expected['rows']:
    q = filter_cached(queries, id=row['id'], regime=row['regime']).iloc[0]
    assert q.local_votes == [step['response'] for step in row['result']['trace'] if step['tier']=='local']
    assert q.answer == row['result']['answer']
    for key in ('gold', 'correct', 'accepted_correct', 'accepted_wrong', 'escalated', 'fallback'):
        assert q[key] == row[key]
    stages = filter_cached(ledger, id=row['id'], regime=row['regime'])
    for index, (_, stage) in enumerate(stages.iterrows()):
        raw = [step for step in row['result']['trace'] if step['tier'] == stage.tier]
        assert stage.calls == len(raw)
        assert abs(stage.cost_usd - sum(step['cost_usd'] for step in raw)) < 1e-12
        assert stage.latency_s == sum(step['latency_s'] for step in raw)
        assert stage.cumulative_calls == stages.calls.iloc[:index+1].sum()
        assert abs(stage.cumulative_cost_usd - stages.cost_usd.iloc[:index+1].sum()) < 1e-12
        assert stage.cumulative_latency_s == stages.latency_s.iloc[:index+1].sum()
rebuilt = queries.groupby(['regime', 'path', 'outcome'], sort=False, as_index=False).size().rename(columns={'size':'n_queries'})
pd.testing.assert_frame_equal(transitions, rebuilt)
assert transitions.groupby('regime').n_queries.sum().tolist() == [8,8]
assert sample.review_status.eq('not_reviewed').all() and len(sample) == 2
assert queries[queries.id.eq('q7')].fallback.all()
assert not queries[queries.id.eq('q7')].accepted_correct.any()
snapshot = deepcopy(queries.to_dict('records'))
for kwargs, n in (({},16), ({'id':'q0'},2), ({'regime':'dispersed'},8), ({'id':'q7','regime':'concentrated'},1), ({'id':'missing'},0), ({'regime':'missing'},0)):
    view = filter_cached(queries, **kwargs)
    assert len(view) == n and view.dtypes.equals(queries.dtypes)
    if n:
        view.iloc[0].local_votes[0] = 'changed'
assert queries.to_dict('records') == snapshot
assert _calls == [1]
assert [p.get_height() for p in axes[0].patches] == [25]*6
assert [p.get_height() for p in axes[1].patches] == [50]*3 + [0]*3 + [75]*3 + [50]*3
assert all(abs(a-b)<1e-10 for a,b in zip([p.get_height() for p in axes[2].patches], [0,50,0,400/7]))
for ax, key in zip(resource_axes, ('calls_count','latency_s','cost_usd')):
    assert [p.get_height() for p in ax.patches] == resources[key].tolist()
for ax in list(axes) + list(resource_axes):
    assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
    assert ax.get_ylim()[0] == 0
'''


@pytest.fixture(scope='module', params=[ROOT, ROOT / 'notebooks'], ids=['root', 'notebooks'])
def executed(request):
    import nbformat
    from nbclient import NotebookClient
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell(CHECK))
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(request.param)}}).execute()


def test_clean_kernel_tables_trace_filters_and_figure_data(executed):
    codes = [c for c in executed.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in codes)
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    images = [base64.b64decode(o.data['image/png']) for o in outputs
              if 'image/png' in o.get('data', {})]
    assert len(images) == 2
    assert all(image.startswith(b'\x89PNG\r\n\x1a\n') for image in images)
    assert sum('text/html' in o.get('data', {}) for o in outputs) >= 8
    text = json.dumps(outputs)
    for value in ('fixture_sha256', 'seed=null', 'not_reviewed', 'wrong_given_accepted'):
        assert value in text


def test_single_harness_call_and_local_documentation():
    nb = json.loads(NOTEBOOK.read_text())
    source = '\n'.join(''.join(c['source']) for c in nb['cells'] if c['cell_type'] == 'code')
    tree = ast.parse(source)
    assert sum(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
               and n.func.id == 'run_example' for n in ast.walk(tree)) == 1
    for path in ('tests/test_self_consistency_correlated_errors_notebook.py',
                 'examples/self_consistency_correlated_errors_notebook_README.md',
                 'examples/self_consistency_correlated_errors_README.md'):
        assert (ROOT / path).is_file()
