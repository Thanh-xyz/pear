"""AP389: notebook replay, independent ledger reconciliation and plotted data."""
import hashlib
import json
from pathlib import Path
import socket

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import nbformat
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/cache_overhead_break_even_offline.ipynb'


def test_replay_ledger_and_plot_data(tmp_path, monkeypatch):
    from examples import cache_overhead_break_even_offline as harness
    expected = harness.run_example()
    original = harness.run_example
    calls = []

    def spy():
        calls.append(True)
        return original()

    def denied(*args, **kwargs):
        raise AssertionError('AP389 network forbidden')

    monkeypatch.setattr(harness, 'run_example', spy)
    for name in ('connect', 'connect_ex', 'sendto', 'sendmsg', 'bind', 'listen'):
        monkeypatch.setattr(socket.socket, name, denied)
    for name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex'):
        monkeypatch.setattr(socket, name, denied)
    monkeypatch.chdir(tmp_path)
    ns = {'AP389_REPO_ROOT': ROOT}
    try:
        nb = nbformat.read(NOTEBOOK, 4)
        nbformat.validate(nb)
        for cell in nb.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
        assert calls == [True]
        assert ns['result'] == expected
        assert len(ns['paired_requests']) == 25
        assert ns['paired_requests'].answers_match_gold.all()
        expected_events = pd.DataFrame([{'schedule': p['schedule'], 'mode': m, **e}
            for p in expected['paired'] for m in ('off', 'on') for e in p[m]['event_ledger']])
        pd.testing.assert_frame_equal(ns['events'], expected_events)
        for pair in expected['paired']:
            for mode in ('off', 'on'):
                run = pair[mode]
                for component in ns['components']:
                    es = [e for e in run['event_ledger'] if e['event'] == component]
                    assert ns['counts'].loc[(pair['schedule'], mode), component] == len(es)
                    assert ns['component_ms'].loc[(pair['schedule'], mode), component] == sum(e['assumed_exclusive_ms'] for e in es)
                for record in run['records']:
                    es = [e for e in run['event_ledger'] if e['request_id'] == record['request_id']]
                    assert sum(e['assumed_exclusive_ms'] for e in es) == record['assumed_serial_ms']
                    assert record['answer'] == record['gold']
                assert run['real_cost_usd'] is run['real_token_usage'] is run['measured_end_to_end_ms'] is None
        assert ns['summary'][['off_ms', 'on_ms', 'saved_ms']].values.tolist() == [[525, 851, -326], [2100, 1001, 1099]]
        assert ns['summary'].generations_avoided.tolist() == [2, 17]
        for container, component in zip(ns['axes'][0].containers, ns['components']):
            assert [bar.get_height() for bar in container] == pytest.approx(ns['plot_ms'][component].tolist())
        for container, column in zip(ns['axes'][1].containers, ('hit_rate', 'break_even_hit_rate')):
            assert [bar.get_height() for bar in container] == pytest.approx(ns['summary'][column].tolist())
        for ax in ns['axes']:
            assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
            assert ax.get_ylim()[0] == 0
        assert ns['axes'][1].get_ylim() == (0, 1)
        assert not list(tmp_path.iterdir()), 'No implicit artifacts'
    finally:
        plt.close('all')


def test_saved_outputs_provenance_and_numeric_witness():
    from examples.cache_overhead_break_even_offline import run_example
    nb = nbformat.read(NOTEBOOK, 4)
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
    assert not any(o.output_type == 'error' for c in cells for o in c.outputs)
    assert sum('image/png' in o.get('data', {}) for c in cells for o in c.outputs) == 1
    text = ''.join(o.get('text', '') for o in cells[0].outputs if o.output_type == 'stream')
    p = json.loads(text)
    result = run_example()
    assert p['fixture_sha256'] == result['fixture_sha256']
    assert p['harness_sha256'] == hashlib.sha256((ROOT / p['source']).read_bytes()).hexdigest()
    assert p['result_sha256'] == hashlib.sha256(json.dumps(result, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()
    assert p['review_status'] == 'not_reviewed' and p['seed'] is None
    assert p['real_cost_usd'] is p['real_token_usage'] is p['measured_end_to_end_ms'] is None
    output = ''.join(o.get('text', '') for o in cells[-1].outputs if o.output_type == 'stream')
    assert '525/851' in output and '-326' in output and '2100/1001' in output and '1099' in output
