"""AP265: shared-harness parity, request-level quantiles, cached UI and real outputs."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import socket

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/91_chain_tail_dependence_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    import nbformat
    from nbclient import NotebookClient
    return NotebookClient(nbformat.read(NOTEBOOK, as_version=4), timeout=120,
                          kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_clean_outputs(executed):
    codes = [c for c in executed.cells if c.cell_type == 'code']
    outputs = [o for c in codes for o in c.outputs]
    assert all(c.execution_count is not None for c in codes)
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    assert any('text/html' in o.get('data', {}) for o in outputs)
    text = json.dumps(outputs)
    assert 'not_reviewed' in text and 'schedule_sha256' in text


@pytest.fixture
def namespace(monkeypatch):
    import examples.chain_tail_latency_offline as harness
    calls = []
    original = harness.run_example

    def spy(*, missing=False):
        calls.append(missing)
        return original(missing=missing)

    def blocked(*args, **kwargs):
        raise AssertionError('network forbidden')

    monkeypatch.setattr(harness, 'run_example', spy)
    monkeypatch.setattr(socket, 'create_connection', blocked)
    monkeypatch.setattr(socket, 'getaddrinfo', blocked)
    monkeypatch.chdir(ROOT / 'notebooks')
    ns = {}
    for cell in json.loads(NOTEBOOK.read_text())['cells']:
        if cell['cell_type'] == 'code':
            exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
    ns['_calls'] = calls
    yield ns
    ns['plt'].close('all')


def test_harness_quantiles_hash_and_plot(namespace):
    from examples.chain_tail_latency_offline import run_example
    ns = namespace
    assert ns['_calls'] == [False, True]
    for index, (missing, data) in enumerate(ns['experiments'].items()):
        expected = run_example(missing=missing)
        for key in ('requests', 'traces', 'steps', 'summary'):
            pd.testing.assert_frame_equal(data[key], expected[key])
        assert [len(data[k]) for k in ('requests', 'traces', 'steps', 'summary')] == [200, 600, 6, 2]
        ax = ns['axes'][0, index]
        assert 'seconds' in ax.get_xlabel() and 'synthetic serial telemetry' in ax.get_xlabel()
        assert 'count' in ax.get_ylabel()
        assert len(ax.get_legend().texts) == 2
        assert ax.get_ylim()[0] == 0
        for line, (schedule, group) in zip(ax.lines, data['requests'].groupby('schedule', sort=False)):
            values = group.latency_s.dropna().astype(float)
            counts = values.value_counts().sort_index()
            assert list(line.get_xdata()) == counts.index.tolist()
            assert list(line.get_ydata()) == counts.tolist()
            row = data['summary'].set_index('schedule').loc[schedule]
            assert row.e2e_proxy_p95_known_s == values.quantile(.95, interpolation='linear')
            assert row.known_requests == (99 if missing else 100)
            assert row.coverage == (.99 if missing else 1.)
            assert row.sum_step_p95_known_s == 30.
        assert data['traces'].latency_s.isna().sum() == (2 if missing else 0)
        assert data['requests'].latency_s.isna().sum() == (2 if missing else 0)
    payload = {str(m): d['traces'].to_dict(orient='records') for m, d in ns['experiments'].items()}
    assert ns['schedule_sha256'] == hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
    assert ns['review_status'] == 'not_reviewed'


def test_filters_do_not_call_chain_or_mutate(namespace, monkeypatch):
    import src.chains.chain as chain
    import examples.chain_tail_latency_offline as harness
    ns = namespace

    def forbidden(*args, **kwargs):
        raise AssertionError('filter must use cached frames only')

    monkeypatch.setattr(chain, 'run_chain', forbidden)
    monkeypatch.setattr(harness, 'run_chain', forbidden)
    monkeypatch.setattr(harness, 'run_example', forbidden)
    frame = ns['experiments'][True]['traces']
    before = deepcopy(frame)
    for schedule in ('aligned', 'disjoint', 'absent'):
        for step in ('analyze', 'solve', 'verify', 'absent'):
            selected = ns['filter_cached'](frame, schedule=schedule, step=step)
            expected = frame.loc[frame.schedule.eq(schedule) & frame.step.eq(step)]
            pd.testing.assert_frame_equal(selected, expected)
            selected['latency_s'] = 0  # View edits must not change telemetry.
    pd.testing.assert_frame_equal(frame, before)
    with pytest.raises(ValueError, match='step filter'):
        ns['filter_cached'](ns['experiments'][True]['requests'], step='solve')
    assert ns['_calls'] == [False, True]
