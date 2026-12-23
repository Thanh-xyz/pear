"""AP689: fresh-kernel request/backend/display reconciliation, without sockets."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/proxy_multiturn_sdk_walkthrough_offline.ipynb'

SETUP = '''
import os, socket, httpx, sys, json
os.environ = {}
def _deny(*a, **k):
    raise AssertionError('No network in clean kernel')
for _n in ('connect', 'connect_ex', 'bind', 'listen', 'sendto'):
    setattr(socket.socket, _n, _deny)
socket.getaddrinfo = socket.create_connection = _deny
httpx.HTTPTransport.handle_request = _deny
httpx.AsyncHTTPTransport.handle_async_request = _deny
sys.path.insert(0, str(__import__('pathlib').Path.cwd()))
import IPython.display as _d
import pandas as _pd
from examples.proxy_multiturn_sdk_offline import PipelineSpy as _Spy
_capture = {'wire': [], 'calls': [], 'frames': []}
_send = httpx.AsyncClient.send
async def _record_send(self, request, *a, **k):
    response = await _send(self, request, *a, **k)
    _capture['wire'].append({'request': json.loads(request.content), 'response': response.json()})
    return response
httpx.AsyncClient.send = _record_send
_answer = _Spy.answer
def _record_answer(self, question, **kwargs):
    _capture['calls'].append(dict(question=question, **kwargs))
    return _answer(self, question, **kwargs)
_Spy.answer = _record_answer
_display = _d.display
def _record_display(*objects, **kwargs):
    for obj in objects:
        if isinstance(obj, _pd.DataFrame):
            _capture['frames'].append(obj.to_dict(orient='records'))
    return _display(*objects, **kwargs)
_d.display = _record_display
'''


def json_outputs(nb):
    return [o['data']['application/json'] for c in nb.cells for o in c.get('outputs', [])
            if 'application/json' in o.get('data', {})]


@pytest.fixture(scope='module')
def executed():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for c in nb.cells:
        if c.cell_type == 'code':
            c.outputs, c.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(SETUP))
    nb.cells.append(nbformat.v4.new_code_cell("_display(_d.JSON({'capture': _capture}))"))
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def assert_parity(capture, detail):
    wire, calls, frames = capture['wire'], capture['calls'], capture['frames']
    assert len(wire) == len(calls) == 16
    assert len(detail['observations']) == 8
    assert len(frames) == 2
    expected_messages, expected_rows = [], []
    for i, obs in enumerate(detail['observations']):
        pair = wire[2*i:2*i+2]
        req, body = pair[0]['request'], pair[0]['response']
        assert req == pair[1]['request']
        stable = lambda b: {k: v for k, v in b.items() if k not in ('id', 'created')}
        assert stable(body) == stable(pair[1]['response']) == obs['completion']
        assert req == {k: obs['request'][k] for k in ('model', 'mode', 'messages')}
        last_user = next(m['content'].strip() for m in reversed(req['messages']) if m['role'] == 'user')
        force = None if req['model'] == 'auto' else req['model']
        call = dict(question=last_user, mode=req['mode'], force_tier=force)
        assert calls[2*i:2*i+2] == obs['calls'] == [call, call]
        case_id = obs['request']['case_id']
        expected_messages.extend(dict(case_id=case_id, position=j, **m) for j, m in enumerate(req['messages']))
        router = body['x_router']
        expected_rows.append(dict(case_id=case_id, requested_model=req['model'], mode=req['mode'],
            force_tier=force, last_user_used=last_user, assistant=body['choices'][0]['message']['content'],
            response_model=body['model'], cost_usd=router['cost_usd'],
            cost_status='unknown' if router['cost_usd'] is None else 'known',
            latency_ms=router['latency_ms'], latency_status='unknown' if router['latency_ms'] is None else 'known',
            router_ms=router['router_ms'], router_status='unknown' if router['router_ms'] is None else 'known',
            usage=json.dumps(body['usage'], sort_keys=True), x_router=json.dumps(router, sort_keys=True)))
    pd.testing.assert_frame_equal(pd.DataFrame(frames[0]), pd.DataFrame(expected_messages))
    pd.testing.assert_frame_equal(pd.DataFrame(frames[1]), pd.DataFrame(expected_rows))


def test_clean_kernel_display_matches_actual_wire_and_backend(executed):
    provenance, detail, capture = json_outputs(executed)
    assert_parity(capture['capture'], detail)
    cases = [o['request'] for o in detail['observations']]
    assert provenance['fixture_sha256'] == hashlib.sha256(json.dumps(cases, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    for p, digest in provenance['source_sha256'].items():
        assert hashlib.sha256((ROOT/p).read_bytes()).hexdigest() == digest
    assert provenance['denominator_cases'] == 8
    assert provenance['denominator_requests'] == 16
    assert detail['synthetic_only'] is True
    assert detail['review_status'] == provenance['review_status'] == 'not_reviewed'


@pytest.mark.parametrize('mutation', ['last_user', 'message_role', 'assistant', 'cost', 'mode', 'x_router'])
def test_display_negative_controls(executed, mutation):
    _, detail, payload = json_outputs(executed)
    capture = deepcopy(payload['capture'])
    if mutation == 'message_role':
        capture['frames'][0][3]['role'] = 'assistant'
    else:
        field, value = {'last_user': ('last_user_used', 'Wrong user'),
                        'assistant': ('assistant', 'Wrong answer'),
                        'cost': ('cost_status', 'known'),
                        'mode': ('mode', 'hint'),
                        'x_router': ('x_router', '{}')}[mutation]
        capture['frames'][1][0][field] = value
    with pytest.raises(AssertionError):
        assert_parity(capture, detail)


def test_hint_disclosure_uses_existing_proxy_contract(executed):
    # Exercise the existing regression rather than inventing a notebook redactor.
    from tests.test_proxy_hint_trace import test_hint_hides_internal_content_and_full_preserves_shared_trace
    test_hint_hides_internal_content_and_full_preserves_shared_trace()
    _, detail, _ = json_outputs(executed)
    for obs in detail['observations']:
        if obs['request']['mode'] == 'hint':
            assert obs['completion']['x_router']['trace'] == [dict(step='synthetic', tier=obs['completion']['model'])]


def test_saved_outputs_match_clean_execution(executed):
    saved = nbformat.read(NOTEBOOK, as_version=4)
    assert json_outputs(saved) == json_outputs(executed)[:2]
    for nb in (saved, executed):
        code = [c for c in nb.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in code)
        assert not any(o.output_type == 'error' for c in code for o in c.outputs)
    assert sum('text/html' in o.get('data', {}) for c in saved.cells for o in c.get('outputs', [])) == 2
