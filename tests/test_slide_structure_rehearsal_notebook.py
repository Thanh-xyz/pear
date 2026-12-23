"""Independent fixture and real executed-output regression for AP702."""

from copy import deepcopy
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

from notebooks.slide_structure_rehearsal_view import (
    CONTROL, ORACLE, collect, escaped_source, fixtures, tables,
)
from scripts.check_offline_slide_accessibility import check_html

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/slide_structure_rehearsal_offline.ipynb'


def test_exact_oracle_and_mutation_isolation():
    cases = fixtures()
    assert len(cases) == 6
    assert cases['control'] == CONTROL
    assert cases['duplicate_id'].count('id="note"') == 2
    for case, html in cases.items():
        result = check_html(html)
        verdict, expected = ORACLE[case]
        assert result['verdict'] == verdict
        assert result['slide_count'] == 2
        assert [(f['code'], f['slide_id'], f['line']) for f in result['findings']] == expected
        assert len(html.splitlines()) == 17
    cases['control'] = 'unrelated change'
    assert fixtures()['control'] == CONTROL


@pytest.mark.parametrize('kind', ['count', 'line', 'slide', 'code', 'verdict', 'missing'])
def test_reconciliation_detects_drift(kind):
    payload = deepcopy(collect())
    target = payload['duplicate_id']
    if kind == 'count':
        target['slide_count'] += 1
    elif kind == 'verdict':
        target['verdict'] = 'PASS'
    elif kind == 'missing':
        target['findings'] = []
    else:
        key = 'slide_id' if kind == 'slide' else kind
        target['findings'][0][key] = 99 if kind == 'line' else 'unexpected'
    summary, _, _ = tables(payload)
    assert not summary['oracle_match'].all()


def test_source_is_only_escaped_text():
    unsafe = '<script>throw Error("executed")</script><img src="https://invalid.example/a">'
    rendered = escaped_source(unsafe)
    assert rendered.startswith('<pre>&lt;script&gt;')
    assert '<script' not in rendered and '<img' not in rendered
    assert '&quot;' in rendered


def test_clean_kernel_and_actual_rendered_outputs():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    nb.cells.insert(0, nbformat.v4.new_code_cell('''import socket
def denied(*args, **kwargs):
    raise AssertionError('AP702 forbids network')
for name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    setattr(socket.socket, name, denied)
for name in ('create_connection', 'getaddrinfo', 'gethostbyname'):
    setattr(socket, name, denied)
'''))
    executed = NotebookClient(nb, timeout=180, kernel_name='python3',
                             resources={'metadata': {'path': str(ROOT)}}).execute()
    _check_outputs(executed)


def _check_outputs(nb):
    outputs = [o for c in nb.cells if c.cell_type == 'code' for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    payload = collect()
    frames = tables(payload)
    html = [o.data['text/html'] for o in outputs if 'text/html' in o.get('data', {})]
    assert html == [escaped_source(CONTROL)] + [f._repr_html_() for f in frames]
    assert '<section' not in html[0] and '&lt;section' in html[0]
    text = ''.join(o.get('text', '') for o in outputs)
    actual = json.loads(text.split('AP702_PAYLOAD=')[1].splitlines()[0])
    assert actual == payload
    assert sum(p['slide_count'] for p in actual.values()) == 12
    assert sum(len(p['findings']) for p in actual.values()) == 5
    assert frames[0]['oracle_match'].all()
    assert frames[1]['oracle_match'].all()
    assert len(frames[2]) == 24
    assert set(frames[2]['review_status']) == {'not_reviewed'}


def test_saved_outputs():
    _check_outputs(nbformat.read(NOTEBOOK, as_version=4))
