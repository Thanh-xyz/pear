"""AP300: isolated offline execution, numeric output and frozen-vector regression."""
from copy import deepcopy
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
NOTEBOOK = ROOT / 'notebooks/calibration_binning_sensitivity_offline.ipynb'


def test_execute_notebook_in_temporary_directory_without_network(tmp_path, monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError('Network forbidden in AP300')

    monkeypatch.chdir(tmp_path)
    for name in ('connect', 'connect_ex'):
        monkeypatch.setattr(socket.socket, name, denied)
    for name in ('create_connection', 'getaddrinfo'):
        monkeypatch.setattr(socket, name, denied)

    from examples import calibration_binning_sensitivity_offline as harness
    reference = harness.run_control()
    original = harness.compute_reliability_bins
    calls = []

    def spy(y_true, y_prob, n_bins):
        before = deepcopy((y_true, y_prob))
        actual = original(y_true, y_prob, n_bins=n_bins)
        assert before == (y_true, y_prob)
        calls.append((before, n_bins))
        return actual

    monkeypatch.setattr(harness, 'compute_reliability_bins', spy)
    ns = {'AP300_REPO_ROOT': ROOT}
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    try:
        for cell in nb.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
        assert ns['result'] == reference
        assert [n for _, n in calls] == [1, 2, 4, 8]
        assert all(pair == (reference['manifest']['fixture']['y_true'],
                            reference['manifest']['fixture']['y_prob']) for pair, _ in calls)
        summary = ns['summary']
        expected = pd.DataFrame([{k: r[k] for k in
                                 ('n_bins', 'n_total', 'n_valid', 'n_skipped',
                                  'ece', 'mce', 'brier', 'input_sha256')}
                                 for r in reference['runs']])
        pd.testing.assert_frame_equal(summary[expected.columns], expected)
        assert summary['count_sum'].tolist() == [5] * 4
        assert summary['coverage_valid_over_total'].tolist() == pytest.approx([5 / 6] * 4)
        assert summary['nonempty_bins'].tolist() == [1, 2, 4, 5]
        assert summary['ece'].tolist() == pytest.approx([.1, .2, .3, .3])
        assert summary['brier'].tolist() == pytest.approx([.175] * 4)
        assert summary['input_sha256'].nunique() == 1
        prediction_hash = hashlib.sha256(json.dumps(
            reference['manifest']['fixture']['y_prob'], separators=(',', ':'),
            allow_nan=False).encode()).hexdigest()
        assert summary['prediction_sha256'].tolist() == [prediction_hash] * 4
        expected_bins = pd.DataFrame([
            {'n_bins': r['n_bins'], 'bin_index': i, **b}
            for r in reference['runs'] for i, b in enumerate(r['bins'])])
        pd.testing.assert_frame_equal(ns['bins_table'], expected_bins)
        empty = ns['bins_table'].query('count == 0')
        assert len(empty) == 3
        assert empty[['mean_pred', 'frac_pos', 'abs_gap']].isna().all().all()
        for ax, run in zip(ns['axes'], reference['runs']):
            offsets = ax.collections[0].get_offsets()
            occupied = [b for b in run['bins'] if b['count']]
            assert offsets.tolist() == [[b['mean_pred'], b['frac_pos']] for b in occupied]
            assert list(ax.lines[0].get_xdata()) == [0, 1]
            assert list(ax.lines[0].get_ydata()) == [0, 1]
            assert ax.get_xlabel() and ax.get_legend()
        assert not list(tmp_path.iterdir()), 'Notebook should not write outside supplied artifacts'
    finally:
        plt.close('all')


def test_saved_clean_run_outputs():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
    assert not any(o.output_type == 'error' for c in cells for o in c.outputs)
    assert sum('image/png' in o.get('data', {}) for c in cells for o in c.outputs) == 1
    text = ''.join(o.get('text', '') for c in cells for o in c.outputs
                   if o.output_type == 'stream')
    provenance = json.loads(text)
    from examples.calibration_binning_sensitivity_offline import run_control
    expected = run_control()['manifest']
    assert provenance['input_sha256'] == expected['input_sha256']
    assert provenance['fixture'] == expected['fixture']
    assert provenance['seed'] is None
    assert provenance['review_status'] == 'not_reviewed'
