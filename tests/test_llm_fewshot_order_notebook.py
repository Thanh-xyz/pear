"""AP280: actual helper, ID parity, cached UI, clean kernel and offline boundary."""
from copy import deepcopy
import json
from pathlib import Path
import socket

import nbformat
from nbclient import NotebookClient
import pytest

from examples import llm_fewshot_order_offline as harness

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/llm_fewshot_order_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    from test_llm_fewshot_order_output_regression import GUARD

    notebook = nbformat.read(NOTEBOOK, as_version=4)
    notebook.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    return NotebookClient(notebook, timeout=120,
                          kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_clean_kernel_and_saved_outputs(executed):
    for nb in (executed, nbformat.read(NOTEBOOK, as_version=4)):
        cells = [c for c in nb.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in cells)
        outputs = [o for c in cells for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert any('text/html' in o.get('data', {}) for o in outputs)
        assert any('image/png' in o.get('data', {}) for o in outputs)
        text = json.dumps(outputs)
        for marker in ('synthetic_only', 'not_reviewed', 'examples_sha256',
                       'queries_sha256', 'null', 'simulated', 'query_reversal_verified'):
            assert marker in text
        assert harness.digest(harness.EXAMPLES) in text
        assert harness.digest(harness.QUERIES) in text


@pytest.fixture
def namespace(monkeypatch):
    calls = []
    original = harness.run_experiment

    def spy(**kwargs):
        calls.append(kwargs)
        return original(**kwargs)

    def forbidden(*args, **kwargs):
        pytest.fail('network/default client forbidden')

    monkeypatch.setattr(harness, 'run_experiment', spy)
    monkeypatch.setattr('src.routers.llm_router._default_client_factory', forbidden)
    monkeypatch.setattr('src.chains.chain._default_client_factory', forbidden)
    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.chdir(ROOT / 'notebooks')
    ns = {}
    for cell in nbformat.read(NOTEBOOK, as_version=4).cells:
        if cell.cell_type == 'code':
            exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    ns['_calls'] = calls
    yield ns
    ns['plt'].close('all')


def test_helper_parity_id_pairing_members_and_unknowns(namespace):
    ns = namespace
    cached = ns['cached']
    assert ns['_calls'] == [{}, {'reverse_queries': True}]
    assert cached == ns['reversed_queries'] == harness.run_experiment()
    assert ns['observations'].to_dict('records') == cached['observations']
    assert ns['paired_rows'].to_dict('records') == cached['paired']
    assert len(ns['members']) == 6 and len(ns['orders']) == 18
    assert list(ns['members']['example_sha256']) == [harness.digest(e) for e in harness.EXAMPLES]
    assert set(ns['members']['review_status']) == {'not_reviewed'}
    assert len(ns['observations']) == 24 and len(ns['paired_rows']) == 16
    baseline = {(r['mode'], r['id']): r for r in cached['observations'] if r['order'] == 'original'}
    current = {(r['mode'], r['order'], r['id']): r for r in cached['observations']}
    for row in ns['transition_table'].to_dict('records'):
        assert row['baseline_tier'] == baseline[row['mode'], row['id']]['tier']
        assert row['tier'] == current[row['mode'], row['order'], row['id']]['tier']
        assert row['changed'] == (row['tier'] != row['baseline_tier'])
    for mode, expected in (('control', 0), ('sensitive', 4)):
        selected = ns['paired_rows'][ns['paired_rows']['mode'] == mode]
        assert len(selected) == 8 and sum(selected['changed']) == expected
    assert set(ns['summary']['n_pairs']) == {4}
    assert sum(ns['observations']['fallback']) == 12
    for key in ns['unknown_fields']:
        assert all(value is None for value in ns['observations'][key])
        assert all(r['overhead'][key] is None and r['baseline_overhead'][key] is None for r in cached['paired'])
    ax = ns['ax']
    assert ax.get_ylim()[0] == 0
    assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
    assert sorted(t.get_text() for t in ax.texts) == ['0/4', '0/4', '2/4', '2/4']


def test_cached_filters_are_isolated_and_never_rerun(namespace):
    ns = namespace
    before = deepcopy(ns['cached'])
    calls_before = list(ns['_calls'])
    for row in before['paired']:
        selected = ns['filter_cached'](row['id'], row['mode'], row['order'])
        assert len(selected) == 1
        assert selected.iloc[0]['tier'] == row['tier']
        assert selected.iloc[0]['review_status'] == 'not_reviewed'
        selected.loc[:, 'tier'] = -999
    for key in ('id', 'mode', 'order'):
        assert ns['filter_cached'](**{key: 'missing'}).empty
    assert len(ns['filter_cached']()) == 16
    assert ns['cached'] == before and ns['_calls'] == calls_before
