"""AP388: execute offline, check independent policy oracle and actual plot data."""
import hashlib
import json
import math
from pathlib import Path
import socket

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import nbformat
import pandas as pd
import pytest

from examples import threshold_grid_completeness_offline as harness

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/threshold_grid_completeness_offline.ipynb'


def test_offline_tables_policies_boundaries_and_plot(tmp_path, monkeypatch):
    expected = harness.run_example()
    original = harness.run_example
    calls = []

    def spy():
        calls.append(True)
        return original()

    def denied(*args, **kwargs):
        raise AssertionError('AP388 network forbidden')

    monkeypatch.setattr(harness, 'run_example', spy)
    for name in ('connect', 'connect_ex', 'sendto', 'sendmsg', 'bind', 'listen'):
        monkeypatch.setattr(socket.socket, name, denied)
    for name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex'):
        monkeypatch.setattr(socket, name, denied)
    monkeypatch.chdir(tmp_path)
    ns = {'AP388_REPO_ROOT': ROOT}
    try:
        notebook = nbformat.read(NOTEBOOK, 4)
        nbformat.validate(notebook)
        for cell in notebook.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
        assert calls == [True]
        assert ns['result'] == expected
        pd.testing.assert_frame_equal(ns['summary'], pd.DataFrame(expected['table']))
        oracle = harness.independent_oracle(harness.build_fixture())
        policies = ns['policy_table']
        reference = policies.loc[policies.grid.eq('reference')]
        sparse = policies.loc[policies.grid.eq('sparse')]
        assert set(reference.dispatch) == set(oracle)
        assert len(reference) == 5 and len(sparse) == 3
        assert set(sparse.dispatch) < set(oracle)
        for row in policies.itertuples():
            assert row.accuracy == oracle[row.dispatch]['accuracy']
            assert row.cost_mean_usd == pytest.approx(oracle[row.dispatch]['cost_mean_usd'])
            assert row.cost_per_1k_usd == pytest.approx(row.cost_mean_usd * 1000)
        for row in ns['dispatch_table'].itertuples(index=False, name=None):
            assert row[2:] == tuple(harness.TIERS[t] for t in row[1])
        for collection, grid in zip(ns['ax'].collections, ('reference', 'sparse')):
            rows = policies.loc[policies.grid.eq(grid)]
            assert collection.get_offsets()[:, 0].tolist() == pytest.approx(rows.cost_per_1k_usd.tolist())
            assert collection.get_offsets()[:, 1].tolist() == rows.accuracy.tolist()
        assert len(ns['ax'].collections) == 2
        assert list(ns['ax'].lines[0].get_xdata()) == [3, 3]
        assert list(ns['ax'].lines[1].get_ydata()) == [.95, .95]
        assert 'USD/1000' in ns['ax'].get_xlabel()
        assert '/ 4' in ns['ax'].get_ylabel() and ns['ax'].get_legend()
        boundaries = ns['boundary_table']
        router = harness.FixtureRouter(harness.build_fixture())
        for row in boundaries.itertuples():
            threshold = row.score if row.kind == 'score' else math.nextafter(row.score, math.inf)
            assert row.threshold == threshold
            assert row.threshold_hex == threshold.hex()
            assert tuple(router.route(harness.build_fixture().question, threshold)) == row.dispatch
        assert len(boundaries) == 15
        witness = boundaries.loc[boundaries.score.eq(.2)].set_index('kind')
        assert witness.loc['score', 'dispatch'] == (0, 0, 1, 0)
        assert witness.loc['nextafter', 'dispatch'] == (1, 0, 1, 0)
        selected = ns['summary'].set_index(['grid', 'constraint'])
        assert selected.loc[('reference', 'budget'), 'accuracy'] == 1
        assert selected.loc[('sparse', 'budget'), 'accuracy'] == .75
        assert selected.loc[('reference', 'target'), 'feasible']
        assert not selected.loc[('sparse', 'target'), 'feasible']
        assert not list(tmp_path.iterdir())
    finally:
        plt.close('all')


def test_saved_clean_outputs_and_provenance():
    nb = nbformat.read(NOTEBOOK, 4)
    cells = [cell for cell in nb.cells if cell.cell_type == 'code']
    assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
    assert not any(o.output_type == 'error' for c in cells for o in c.outputs)
    assert sum('image/png' in o.get('data', {}) for c in cells for o in c.outputs) == 1
    text = ''.join(o.get('text', '') for o in cells[0].outputs if o.output_type == 'stream')
    provenance = json.loads(text)
    assert provenance['fixture_sha256'] == harness.run_example()['fixture_sha256']
    assert provenance['label'] == 'synthetic_offline_not_validation_results'
    assert provenance['review_status'] == 'not_reviewed'
    assert provenance['seed'] is None
    for metric in ('provider_cost_usd', 'token_usage', 'wall_clock_latency_ms'):
        assert provenance[metric] is None
    for path, digest in provenance['source_sha256'].items():
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest
