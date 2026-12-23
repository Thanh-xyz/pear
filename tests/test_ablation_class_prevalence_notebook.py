"""AP390: presentation parity, independent replication, saved clean output."""
import hashlib
import json
from pathlib import Path
import socket

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import nbformat
import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import average_precision_score, roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/ablation_class_prevalence_offline.ipynb'


def test_tables_plots_independent_replication(tmp_path, monkeypatch):
    from examples import ablation_class_prevalence_offline as harness
    expected = harness.run_example()
    original = harness.run_example
    calls = []

    def spy():
        calls.append(True)
        return original()

    def deny(*args, **kwargs):
        raise AssertionError('AP390 network forbidden')

    monkeypatch.setattr(harness, 'run_example', spy)
    monkeypatch.chdir(tmp_path)
    # Register all mutations made by notebook, so pytest restores the socket API.
    for name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
        if hasattr(socket.socket, name):
            monkeypatch.setattr(socket.socket, name, deny)
    for name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex'):
        monkeypatch.setattr(socket, name, deny)
    ns = {'AP390_REPO_ROOT': ROOT}
    nb = nbformat.read(NOTEBOOK, 4)
    nbformat.validate(nb)
    try:
        for cell in nb.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
        assert calls == [True]
        assert ns['result'] == expected
        assert expected['fit_calls'] == 0 and expected['winner_selected'] is False
        assert expected['average_precision_is_apgr'] is False
        frame = harness.make_fixture()
        pd.testing.assert_frame_equal(ns['fixture'], frame)
        pd.testing.assert_frame_equal(ns['weight_table'][frame.columns], frame)
        assert len(ns['summary']) == 6
        for p in (0.2, 0.5, 0.8):
            # Exact integer class replication, independent of harness weighting.
            repeats = np.where(frame.target.eq(1), round(5*p), round(5*(1-p)))
            expanded = frame.loc[frame.index.repeat(repeats)]
            expected_weights = repeats * 8 / repeats.sum()
            assert ns['weight_table'][f'weight_p{p:.1f}'].tolist() == pytest.approx(expected_weights)
            rows = ns['summary'].loc[np.isclose(ns['summary'].prevalence, p)]
            for variant in harness.VARIANTS:
                row = rows.loc[rows.variant.eq(variant)].iloc[0]
                y = expanded.target.to_numpy()
                pred = expanded[variant].ge(0.5).to_numpy()
                scale = 8 / len(expanded)
                counts = dict(tp=((y == 1) & pred).sum()*scale,
                              fp=((y == 0) & pred).sum()*scale,
                              tn=((y == 0) & ~pred).sum()*scale,
                              fn=((y == 1) & ~pred).sum()*scale)
                for key, value in counts.items():
                    assert row[key] == pytest.approx(value)
                assert row.total_weight == pytest.approx(8)
                assert row.positive_weight == pytest.approx(8*p)
                assert row.negative_weight == pytest.approx(8*(1-p))
                assert row.precision == pytest.approx(counts['tp']/(counts['tp']+counts['fp']))
                assert row.accuracy == pytest.approx((counts['tp']+counts['tn'])/8)
                assert row.roc_auc == pytest.approx(roc_auc_score(y, expanded[variant]))
                assert row.roc_auc == pytest.approx(0.75)
                assert row.average_precision == pytest.approx(average_precision_score(y, expanded[variant]))
        for ax, metric in zip(ns['axes'].flat, ns['metric_columns']):
            assert len(ax.lines) == 2
            for line, variant in zip(ax.lines, harness.VARIANTS):
                rows = ns['summary'].loc[ns['summary'].variant.eq(variant)].sort_values('prevalence')
                assert line.get_xdata().tolist() == pytest.approx([0.2, 0.5, 0.8])
                assert line.get_ydata().tolist() == pytest.approx(rows[metric].tolist())
                assert line.get_label() == variant
            assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
            assert ax.get_ylim()[0] == 0
        with pytest.raises(RuntimeError, match='network prohibited'):
            socket.create_connection(('example.invalid', 443))
        assert not list(tmp_path.iterdir())
    finally:
        plt.close('all')


def test_saved_outputs_provenance_and_scope():
    from examples.ablation_class_prevalence_offline import run_example
    nb = nbformat.read(NOTEBOOK, 4)
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in cells] == list(range(1, len(cells)+1))
    assert not any(o.output_type == 'error' for c in cells for o in c.outputs)
    assert sum('image/png' in o.get('data', {}) for c in cells for o in c.outputs) == 1
    assert sum('text/html' in o.get('data', {}) for c in cells for o in c.outputs) == 3
    text = ''.join(o.get('text', '') for o in cells[0].outputs if o.output_type == 'stream')
    provenance = json.loads(text)
    assert provenance['fixture_sha256'] == run_example()['fixture_sha256']
    assert provenance['harness_sha256'] == hashlib.sha256((ROOT / provenance['source']).read_bytes()).hexdigest()
    assert provenance['review_status'] == 'not_reviewed'
    assert provenance['threshold'] == 0.5
    assert provenance['seed'] is None
    assert provenance['average_precision_is_apgr'] is False
    assert provenance['api_usage'] is provenance['cost_usd'] is None
    assert provenance['network_blocked'] is True
    markdown = '\n'.join(c.source for c in nb.cells if c.cell_type == 'markdown')
    assert 'not_reviewed' in markdown and 'APGR' in markdown
    assert 'remains **open**' in markdown
