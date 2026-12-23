"""AP286: clean-kernel, blocked-network evidence for the cached pandas UI."""
import ast
import base64
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/llm_fewshot_count_offline.ipynb'

GUARD = '''
import socket
def forbidden(*args, **kwargs):
    raise AssertionError('AP286 forbids network and default model clients')
for name in ('connect', 'connect_ex'):
    setattr(socket.socket, name, forbidden)
for name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, name, forbidden)
from src.routers import llm_router
llm_router._default_client_factory = forbidden
from examples import llm_fewshot_count_offline as harness
original_run = harness.run_experiment
expected = original_run()
calls = []
def spy():
    calls.append(1)
    return original_run()
harness.run_experiment = spy
'''

CHECK = '''
import hashlib
assert calls == [1]
assert payload == expected
assert observations.to_dict('records') == payload['observations']
assert ledger.to_dict('records') == payload['ledger']
assert configs.to_dict('records') == payload['manifest']['configs']
assert records.to_dict('records') == payload['manifest']['train'] + payload['manifest']['eval']
assert summaries.to_dict('records') == payload['summaries']
assert len(observations) == len(ledger) == 12
assert observations.groupby('count').size().tolist() == [3]*4
assert missing.request_denominator.tolist() == [3]*4
assert missing.latency_s_missing_requests.tolist() == [1]*4
for field in telemetry_fields[1:]:
    assert missing[field + '_missing_requests'].tolist() == [3]*4
    assert all(value is None for value in observations[field])
for config in payload['manifest']['configs']:
    assert config['example_ids'] == [r['id'] for r in payload['manifest']['train'][:config['count']]]
    assert config['eval_ids'] == [r['id'] for r in payload['manifest']['eval']]
for row, trace in zip(payload['observations'], payload['ledger'], strict=True):
    assert (row['count'], row['id']) == (trace['count'], trace['id'])
    assert hashlib.sha256(trace['prompt'].encode()).hexdigest() == trace['prompt_sha256']
    assert row['prompt_bytes'] == len(trace['prompt'].encode())
assert sample.review_status.tolist() == ['not_reviewed']
before = deepcopy(payload)
for count in (None, 0, 2, 4, 6, -1):
    for question_id in (None, 'count-eval-red', 'count-eval-blue', 'count-eval-green', 'absent'):
        view = filter_cached(observations, count=count, question_id=question_id)
        expected_rows = [r for r in payload['observations'] if (count is None or r['count'] == count) and (question_id is None or r['id'] == question_id)]
        assert view.to_dict('records') == expected_rows
        assert view.columns.tolist() == observations.columns.tolist()
        if len(view):
            view.loc[view.index[0], 'tier'] = -1
trace = filter_cached(ledger, count=6, question_id='count-eval-green')
trace.iloc[0]['response']['text'] = 'mutated'
assert ledger.to_dict('records') == before['ledger']
assert payload == before and calls == [1]
assert observations.to_dict('records') == before['observations']
assert difficulty_counts.sum(axis=1).tolist() == [3]*4
assert tier_counts.sum(axis=1).tolist() == [3]*4
assert parse_counts.tolist() == [0]*4
assert [p.get_height() for p in axes[2].patches] == parse_counts.tolist()
assert [p.get_height() for p in axes[3].patches] == prompt_bytes.tolist()
assert [p.get_height() for p in axes[4].patches] == latency_ms.tolist()
for ax in axes:
    assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
    assert ax.get_ylim()[0] == 0
assert 'SIMULATED' in axes[4].get_title()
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


def test_clean_kernel_tables_ledger_filters_and_png(executed):
    outputs = [out for cell in executed.cells if cell.cell_type == 'code' for out in cell.outputs]
    assert not any(out.output_type == 'error' for out in outputs)
    assert all(c.execution_count is not None for c in executed.cells if c.cell_type == 'code')
    images = [base64.b64decode(o.data['image/png']) for o in outputs if 'image/png' in o.get('data', {})]
    assert len(images) == 1
    assert images[0].startswith(b'\x89PNG\r\n\x1a\n')
    assert sum('text/html' in o.get('data', {}) for o in outputs) >= 8
    text = json.dumps(outputs)
    assert 'not_reviewed' in text and 'simulated router seconds' in text


def test_one_harness_call_no_router_or_selection():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    tree = ast.parse('\n'.join(c.source for c in nb.cells if c.cell_type == 'code'))
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
    assert sum(isinstance(n.func, ast.Name) and n.func.id == 'run_experiment' for n in calls) == 1
    assert not any(isinstance(n.func, ast.Attribute) and n.func.attr in
                   {'route', 'route_with_telemetry', 'generate', 'idxmax', 'idxmin'} for n in calls)
