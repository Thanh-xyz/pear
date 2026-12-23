"""AP363: offline notebook/harness/reference and saved-output parity."""
import json
from pathlib import Path
import runpy
import socket

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import nbformat
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/cache_capacity_replay_offline.ipynb'


def test_notebook_tables_plots_reference_offline(tmp_path, monkeypatch):
    from examples import cache_capacity_replay_offline as harness
    expected = harness.run_example()
    original = harness.run_example
    calls = []

    def spy():
        calls.append(True)
        return original()

    def denied(*args, **kwargs):
        raise AssertionError('AP363 network forbidden')

    monkeypatch.setattr(harness, 'run_example', spy)
    monkeypatch.chdir(tmp_path)
    for name in ('connect', 'connect_ex', 'sendto', 'sendmsg', 'bind', 'listen'):
        monkeypatch.setattr(socket.socket, name, denied)
    for name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex'):
        monkeypatch.setattr(socket, name, denied)
    reference = runpy.run_path(str(ROOT / 'tests/test_cache_capacity_replay_offline.py'))['reference']
    ns = {'AP363_REPO_ROOT': ROOT}
    try:
        nb = nbformat.read(NOTEBOOK, 4)
        nbformat.validate(nb)
        for cell in nb.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
        assert calls == [True]
        assert ns['result'] == expected
        table = ns['summary']
        expected_summary = pd.DataFrame([{'schedule': r['schedule'], **r['summary']} for r in expected['runs']])
        pd.testing.assert_frame_equal(table[expected_summary.columns], expected_summary)
        expected_events = pd.DataFrame([{'schedule': r['schedule'], 'capacity': r['summary']['capacity'],
            'policy': r['summary']['policy'], **e} for r in expected['runs'] for e in r['events']])
        pd.testing.assert_frame_equal(ns['events'], expected_events)
        for run in expected['runs']:
            s = run['summary']
            observed = [(e['hit'], e['evicted'], e['residents'], e['reuse_distance']) for e in run['events']]
            assert observed == reference(harness.SCHEDULES[run['schedule']], s['capacity'], s['policy'])
        for ax, schedule in zip(ns['axes'], harness.SCHEDULES):
            for line, policy in zip(ax.lines, ('FIFO', 'LRU')):
                rows = table.loc[(table.schedule == schedule) & (table.policy == policy)].sort_values('capacity')
                assert list(line.get_xdata()) == [1, 2, 3]
                assert list(line.get_ydata()) == pytest.approx((rows.hits / rows.requests).tolist())
            assert ax.get_ylim() == (0, 1)
            assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
        for ax, schedule in zip(ns['trace_axes'], harness.SCHEDULES):
            rows = ns['schedule_table'].loc[ns['schedule_table'].schedule == schedule]
            pd.testing.assert_series_equal(pd.Series(ax.lines[0].get_ydata()), rows.reuse_distance.reset_index(drop=True), check_names=False)
            assert list(ax.lines[0].get_xdata()) == rows.position.tolist()
            assert ax.collections[0].get_offsets()[:, 0].tolist() == rows.loc[rows.compulsory, 'position'].tolist()
            assert [t.get_text() for t in ax.texts] == list(harness.SCHEDULES[schedule])
            assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
        assert not list(tmp_path.iterdir()), 'Notebook must not write artifacts implicitly'
    finally:
        plt.close('all')


def test_saved_clean_outputs_and_provenance():
    from examples.cache_capacity_replay_offline import run_example
    nb = nbformat.read(NOTEBOOK, 4)
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
    assert not any(o.output_type == 'error' for c in cells for o in c.outputs)
    assert sum('image/png' in o.get('data', {}) for c in cells for o in c.outputs) == 2
    text = ''.join(o.get('text', '') for o in cells[0].outputs if o.output_type == 'stream')
    provenance = json.loads(text)
    expected = run_example()
    assert provenance['fixture_sha256'] == expected['fixture_sha256']
    assert provenance['review_status'] == 'not_reviewed'
    assert provenance['seed'] is None
    assert provenance['provider_cost_usd'] is provenance['token_usage'] is provenance['wall_clock_latency_ms'] is None
    assert provenance['rebuild_overhead_modeled'] is False
    import hashlib
    assert provenance['harness_sha256'] == hashlib.sha256((ROOT / provenance['source']).read_bytes()).hexdigest()
