"""AP568: execute view offline and verify plotted/table semantics and saved outputs."""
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
NOTEBOOK = ROOT / 'notebooks/calibration_cascade_observation_bias_offline.ipynb'


def test_execute_view_without_network(tmp_path, monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError('AP568 network forbidden')
    for name in ('connect', 'connect_ex'):
        monkeypatch.setattr(socket.socket, name, denied)
    for name in ('create_connection', 'getaddrinfo'):
        monkeypatch.setattr(socket, name, denied)
    monkeypatch.chdir(tmp_path)
    from examples import calibration_cascade_observation_bias_offline as harness
    reference = harness.run_control()
    original = harness.run_control
    calls = []

    def spy(*args, **kwargs):
        calls.append(kwargs.get('fully_observed', False))
        return original(*args, **kwargs)

    monkeypatch.setattr(harness, 'run_control', spy)
    ns = {'AP568_REPO_ROOT': ROOT}
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    try:
        for cell in nb.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
        assert calls == [False, True]
        for name in ('summary', 'bins', 'observed_slots'):
            pd.testing.assert_frame_equal(ns['result'][name], reference[name])
        pd.testing.assert_frame_equal(ns['summary'], reference['summary'][ns['summary'].columns])
        assert ns['summary'].n_observed.tolist() == [8, 4, 2]
        assert ns['summary'].observation_rate.tolist() == [1, .5, .25]
        assert ns['summary'].oracle_all_brier.tolist() == pytest.approx([.25, .1875, .109375])
        assert ns['summary'].observed_only_brier.tolist() == pytest.approx([.25, .3125, .390625])
        assert ns['summary'].observed_only_ece.tolist() == pytest.approx([0, .25, .375])
        mask = ns['mask_table']
        assert mask.question_id.tolist() == reference['observed_slots'].question_id.tolist()
        assert mask.review_status.eq('not_reviewed').all()
        for tier, ax in zip(harness.TIERS, ns['axes']):
            hidden = ~mask[f'observed_{tier}']
            assert mask.loc[hidden, [f'p_{tier}', f'correct_{tier}']].isna().all().all()
            for scope, collection in zip(('oracle_all', 'observed_only'), ax.collections):
                occupied = reference['bins'].query('tier == @tier and scope == @scope and count > 0')
                assert collection.get_offsets().tolist() == occupied[['mean_pred', 'frac_pos']].values.tolist()
                assert f'n={int(occupied["count"].sum())} questions' in collection.get_label()
            assert ax.get_xlabel() and ax.get_legend()
            assert list(ax.lines[0].get_ydata()) == [0, 1]
        assert ns['axes'][0].get_ylabel()
        assert not list(tmp_path.iterdir())
    finally:
        plt.close('all')


def test_saved_outputs_and_provenance():
    from examples.calibration_cascade_observation_bias_offline import run_control
    import hashlib
    nb = nbformat.read(NOTEBOOK, as_version=4)
    assert nb.metadata.synthetic_only is True
    assert nb.metadata.review_status == 'not_reviewed'
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
    assert not any(o.output_type == 'error' for c in cells for o in c.outputs)
    assert sum('image/png' in o.get('data', {}) for c in cells for o in c.outputs) == 1
    text = ''.join(o.text for c in cells for o in c.outputs if o.output_type == 'stream')
    manifest = json.loads(text)
    for key, value in run_control()['manifest'].items():
        assert manifest[key] == value
    assert manifest['harness_sha256'] == hashlib.sha256(
        (ROOT / 'examples/calibration_cascade_observation_bias_offline.py').read_bytes()).hexdigest()
    tables = [o.data['text/html'] for c in cells for o in c.outputs if 'text/html' in o.get('data', {})]
    assert len(tables) == 3
    html = '\n'.join(tables)
    assert all(s in html for s in ('0.390625', '0.3125', 'synthetic-7', 'NaN', 'not_reviewed'))
