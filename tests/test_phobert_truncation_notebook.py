"""AP261: cached UI delegates to AP219; no real inference or network."""
from copy import deepcopy
import importlib.abc
import json
from pathlib import Path
import socket
import sys

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/87_phobert_truncation_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    import nbformat
    from nbclient import NotebookClient
    return NotebookClient(nbformat.read(NOTEBOOK, as_version=4), timeout=120,
                          kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_clean_kernel_tables_and_image(executed):
    cells = [c for c in executed.cells if c.cell_type == 'code']
    outputs = [o for c in cells for o in c.outputs]
    assert all(c.execution_count is not None for c in cells)
    assert not any(o.output_type == 'error' for o in outputs)
    assert any('image/png' in o.get('data', {}) for o in outputs)
    tables = [o.data['text/html'] for o in outputs if 'text/html' in o.get('data', {})]
    assert len(tables) >= 5
    assert any('question_sha256' in text and 'routing_tier' in text for text in tables)
    assert any('agreement' in text and 'pytorch' in text and 'onnx' in text for text in tables)
    text = json.dumps(outputs)
    assert 'synthetic_tokenizer_truncation' in text and 'not_reviewed' in text


@pytest.fixture
def namespace(monkeypatch):
    import examples.phobert_truncation_offline as helper
    expected = helper.run_truncation()
    calls = []
    original = helper.run_truncation

    def spy():
        calls.append(1)
        return original()

    def blocked(*args, **kwargs):
        raise AssertionError('network/production client forbidden')

    class RejectClients(importlib.abc.MetaPathFinder):
        def find_spec(self, fullname, path=None, target=None):
            if (fullname.split('.')[0] in {'openai', 'anthropic', 'httpx', 'requests'}
                    or fullname.startswith(('google.genai', 'google.generativeai'))
                    or (fullname.startswith('src.') and 'client' in fullname.lower())):
                blocked()

    monkeypatch.setattr(helper, 'run_truncation', spy)
    for name in ('connect', 'connect_ex'):
        monkeypatch.setattr(socket.socket, name, blocked)
    for name in ('create_connection', 'getaddrinfo'):
        monkeypatch.setattr(socket, name, blocked)
    # Poison already-loaded clients too; finders alone do not cover sys.modules.
    for name in list(sys.modules):
        if name.split('.')[0] in {'openai', 'anthropic', 'httpx', 'requests'} or (
                name.startswith('src.') and 'client' in name.lower()):
            monkeypatch.setitem(sys.modules, name, None)
    monkeypatch.setattr(sys, 'meta_path', [RejectClients(), *sys.meta_path])
    monkeypatch.chdir(ROOT / 'notebooks')
    ns = {}
    for cell in json.loads(NOTEBOOK.read_text())['cells']:
        if cell['cell_type'] == 'code':
            exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
    ns['_calls'], ns['_expected'] = calls, expected
    return ns


def test_harness_parity_provenance_and_figure(namespace):
    ns = namespace
    pd.testing.assert_frame_equal(ns['details'].drop(columns='review_status'),
                                  ns['_expected']['details'])
    assert len(ns['details']) == 24 and len(ns['parity']) == 12
    assert ns['parity']['agreement'].all().all()
    assert ns['details']['review_status'].eq('not_reviewed').all()
    assert len(ns['fixture_sha256']) == 64
    assert ns['provenance']['measurement_kind'] == 'synthetic_tokenizer_truncation'
    assert ns['provenance']['real_model_measured'] is False
    assert ns['provenance']['real_accuracy'] is ns['provenance']['real_latency_ms'] is None
    assert ns['counts'].sum().sum() == 24
    for ax in ns['axes']:
        assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
        assert ax.get_ylim()[0] == 0
        assert sum(p.get_height() for p in ax.patches) == 12
    assert ns['_calls'] == [1]


@pytest.mark.parametrize('filters,n', [({}, 24), ({'backend': 'onnx'}, 12),
    ({'max_length': 8}, 12), ({'case': 'after'}, 8),
    ({'backend': 'onnx', 'max_length': 8, 'case': 'after'}, 2),
    ({'backend': 'absent'}, 0), ({'max_length': -1}, 0), ({'case': ''}, 0)])
def test_cached_filters_nonmutating(namespace, filters, n):
    ns = namespace
    frame = ns['details'].copy(deep=True)
    cached_records = deepcopy(ns['cached']['details'].to_dict('records'))
    traces = deepcopy(ns['cached']['traces'])
    selected = ns['filter_cached'](ns['details'], **filters)
    assert len(selected) == n
    assert selected.columns.tolist() == ns['columns']
    for key, value in filters.items():
        assert selected['position' if key == 'case' else key].eq(value).all()
    selected['review_status'] = 'view-only'
    pd.testing.assert_frame_equal(frame, ns['details'])
    assert cached_records == ns['cached']['details'].to_dict('records')
    assert traces == ns['cached']['traces'] and ns['_calls'] == [1]
