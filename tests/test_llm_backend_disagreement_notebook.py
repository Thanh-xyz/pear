"""AP273: helper parity, read-only cached filters, and clean-kernel output QA."""
from copy import deepcopy
import json
from pathlib import Path
import socket

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/llm_backend_disagreement_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    import nbformat
    from nbclient import NotebookClient
    nb = nbformat.read(NOTEBOOK, as_version=4)
    # Guard application networking inside the fresh kernel, not Jupyter's IPC.
    guard = nbformat.v4.new_code_cell("""
import socket
import src.routers.llm_router as runtime
def denied(*args, **kwargs):
    raise AssertionError('network/default client forbidden')
socket.socket.connect = denied
socket.socket.connect_ex = denied
socket.create_connection = denied
socket.getaddrinfo = denied
runtime._default_client_factory = denied
""")
    # Notebook startup establishes sys.path before installing the guard.
    guard.source = "import sys\nfrom pathlib import Path\nsys.path.insert(0, str(Path.cwd()))\n" + guard.source
    nb.cells.insert(0, guard)
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


@pytest.fixture
def namespace(monkeypatch):
    from examples import llm_judge_backend_disagreement_offline as helper
    import src.routers.llm_router as runtime
    calls = []
    generate = helper.ScheduledClient.generate

    def spy(self, prompt):
        calls.append(prompt)
        return generate(self, prompt)

    def denied(*args, **kwargs):
        raise AssertionError('network/default client forbidden')

    monkeypatch.setattr(helper.ScheduledClient, 'generate', spy)
    monkeypatch.setattr(runtime, '_default_client_factory', denied)
    for method in ('connect', 'connect_ex'):
        monkeypatch.setattr(socket.socket, method, denied)
    monkeypatch.setattr(socket, 'create_connection', denied)
    monkeypatch.setattr(socket, 'getaddrinfo', denied)
    monkeypatch.chdir(ROOT / 'notebooks')
    ns = {}
    for cell in json.loads(NOTEBOOK.read_text())['cells']:
        if cell['cell_type'] == 'code':
            exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
    ns['_calls'] = calls
    yield ns
    ns['plt'].close('all')


def test_clean_run_all_and_saved_outputs(executed):
    import nbformat
    saved = nbformat.read(NOTEBOOK, as_version=4)
    for nb in (executed, saved):
        code = [c for c in nb.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in code)
        outputs = [o for c in code for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
        assert sum('text/html' in o.get('data', {}) for o in outputs) >= 4
        text = json.dumps(outputs, ensure_ascii=False)
        for expected in ('fixture_sha256', 'not_reviewed', 'not_observed', 'CHƯA CÓ VAL THẬT'):
            assert expected in text


def test_helper_parity_per_id_overhead_and_nulls(namespace):
    from examples import llm_judge_backend_disagreement_offline as helper
    ns = namespace
    assert ns['result'] == helper.run_experiment()
    table = ns['paired_table'].set_index('id')
    assert table.index.is_unique and len(table) == 6
    for pair in ns['result']['paired']:
        for side, backend in [('left', 'local'), ('right', 'flash')]:
            for key, expected in pair[side].items():
                assert table.loc[pair['id'], f'{backend}_{key}'] == expected
    assert set(table.review_status) == {'not_reviewed'}
    assert set(table.correctness) == {'not_observed'}
    for backend, summary in ns['result']['overhead_by_backend'].items():
        row = ns['overhead_table'].set_index('backend').loc[backend]
        for key, expected in summary.items():
            assert row[key] == expected
        assert row.total_router_cost_usd is None
        assert row.metadata_latency_known_calls == 5
    assert ns['fixture_sha256'] == helper.digest(ns['result']['manifest'])
    assert ns['result']['manifest']['real_prices'] is None
    assert ns['result']['manifest']['real_latency'] is None


def test_cached_filters_do_not_call_client_or_mutate(namespace):
    ns = namespace
    original = deepcopy(ns['result'])
    table = ns['paired_table'].copy(deep=True)
    calls = len(ns['_calls'])
    assert calls == 12
    expected = {'all': sorted(table.id), 'tier_disagreement': ['different-tier'],
                'difficulty_disagreement': ['different-tier', 'same-tier'],
                'parse_error': ['both-parse', 'one-parse']}
    for mode, ids in expected.items():
        chosen = ns['select_pairs'](mode)
        assert sorted(chosen.id) == ids
        chosen.loc[:, 'id'] = 'view-only'
        chosen.loc[:, 'local_difficulty'] = 99
    with pytest.raises(ValueError):
        ns['select_pairs']('missing')
    assert len(ns['_calls']) == calls
    assert ns['result'] == original
    pd.testing.assert_frame_equal(ns['paired_table'], table)


def test_denominators_and_plot_semantics(namespace):
    ns = namespace
    metrics = ns['metric_table'].set_index('metric')
    assert metrics.loc['tier_disagreement_all', 'n_pairs'] == 1
    assert metrics.loc['tier_disagreement_all', 'denominator_pairs'] == 6
    assert metrics.loc['tier_disagreement_valid', 'denominator_pairs'] == 4
    assert metrics.loc['difficulty_agreement_valid', 'n_pairs'] == 2
    for ax, (key, matrix) in zip(ns['axes'], ns['matrices'].items()):
        expected = ns['comparison'][key]
        assert matrix.values.tolist() == expected['counts']
        assert matrix.values.sum() == expected['denominator']
        assert 'Local-judge' in ax.get_ylabel() and 'Flash-judge' in ax.get_xlabel()
        assert f"denominator={expected['denominator']}" in ax.get_title()
        assert len(ax.texts) == 9
        assert ax.images[0].get_clim() == (0, 6)
        assert ax.images[0].colorbar.ax.get_ylabel() == 'Number of ID pairs [count]'
