"""AP718 checks exact node roundtrip and both live/saved notebook outputs."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

from notebooks.slide_math_literal_roundtrip_view import (
    TextNodes, collect, escaped_source, fixtures, frame_html, negative_controls, tables,
)

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/slide_math_literal_roundtrip_offline.ipynb'


def test_exact_nodes_and_element_ledger():
    records = collect()
    assert len(records) == 7
    assert sum(len(r['expected']) for r in records) == 10
    assert all(r['expected'] == r['decoded'] for r in records)
    assert '\n' in records[1]['decoded'][0][1]
    assert r'\frac' in records[0]['decoded'][0][1]
    assert '&amp;lt;' in records[3]['decoded'][0][1]
    assert records[4]['decoded'][2][0] == 'td'
    assert r'x\|y; `a|b`' in records[4]['decoded'][2][1]
    for r in records:
        assert r['source_sha256'] == sha256(r['markdown'].encode()).hexdigest()
        assert {e['tag'] for e in r['elements']} <= {
            'pre', 'div', 'table', 'thead', 'tr', 'th', 'tbody', 'td'}
        assert not any(k.startswith('on') or k in ('src', 'href')
                       for e in r['elements'] for k in e['attrs'])
    assert set(tables(records)[0]['review_status']) == {'not_reviewed'}
    assert fixtures() == fixtures()


@pytest.mark.parametrize('mutation', ['text', 'missing', 'extra', 'tag'])
def test_full_equality_detects_drift(mutation):
    records = deepcopy(collect())
    target = records[0]['decoded']
    if mutation == 'text':
        target[0][1] = target[0][1].replace('\\', '')
    elif mutation == 'missing':
        target.clear()
    elif mutation == 'extra':
        target.append(['pre', 'unexpected'])
    else:
        target[0][0] = 'td'
    summary, comparison, _, _ = tables(records)
    assert not summary['roundtrip'].all()
    assert not comparison['roundtrip'].all()


def test_negative_controls_and_display_escaping():
    records = collect()
    before = deepcopy(records)
    controls = negative_controls(records)
    assert len(controls) == 2 and all(r['mismatch_detected'] for r in controls)
    assert records == before
    unsafe = '<script>alert("x")</script><img src="https://invalid.example/x"> &lt;'
    displayed = escaped_source(unsafe)
    assert TextNodes(displayed).nodes == [['pre', unsafe]]
    assert [r['tag'] for r in TextNodes(displayed).elements] == ['pre']
    assert '&lt;script&gt;' in displayed and '<script' not in displayed
    assert '&lt;script&gt;' in frame_html(tables(records)[1])


def check_outputs(nb):
    code = [c for c in nb.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in code)
    outputs = [o for c in code for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    text = ''.join(o.get('text', '') for o in outputs)
    payload = json.loads(text.split('AP718_PAYLOAD=')[1].splitlines()[0])
    assert payload == collect()
    html = [o.data['text/html'] for o in outputs if 'text/html' in o.get('data', {})]
    source = '\n\n'.join(r['html'] for r in payload)
    assert html == [escaped_source(source)] + [frame_html(f) for f in tables(payload)]
    assert [e['tag'] for e in TextNodes(html[0]).elements] == ['pre']
    assert 'AP718: 7/7 cases; 10/10 text nodes; 2/2 negative controls detected' in text
    assert all(r['roundtrip'] for r in payload)
    assert tables(payload)[3]['mismatch_detected'].all()
    assert not tables(payload)[2]['fixture_markup_became_element'].any()


def test_clean_kernel_actual_outputs():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    nb.cells.insert(0, nbformat.v4.new_code_cell('''import socket
def denied(*args, **kwargs):
    raise AssertionError('AP718 forbids network')
for name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    setattr(socket.socket, name, denied)
for name in ('create_connection', 'getaddrinfo', 'gethostbyname'):
    setattr(socket, name, denied)
'''))
    executed = NotebookClient(nb, timeout=180, kernel_name='python3',
                             resources={'metadata': {'path': str(ROOT)}}).execute()
    check_outputs(executed)


def test_saved_outputs():
    check_outputs(nbformat.read(NOTEBOOK, as_version=4))
