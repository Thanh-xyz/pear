"""AP361: direct harness parity, fit boundary and saved clean-run evidence."""
import hashlib
import json
from pathlib import Path
import socket
import sys
import types

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import nbformat
import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/calibration_crossfit_optimism_offline.ipynb'


def test_notebook_harness_tables_plot_and_negative_control(tmp_path, monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError('Network/client forbidden in AP361')

    for name in ('connect', 'connect_ex'):
        monkeypatch.setattr(socket.socket, name, denied)
    for name in ('create_connection', 'getaddrinfo'):
        monkeypatch.setattr(socket, name, denied)
    # Deny real SDK construction as well as network transport.
    openai = types.ModuleType('openai')
    monkeypatch.setitem(sys.modules, 'openai', openai)
    for name in ('OpenAI', 'AsyncOpenAI', 'AzureOpenAI', 'AsyncAzureOpenAI'):
        monkeypatch.setattr(openai, name, denied, raising=False)
    from examples import calibration_crossfit_optimism_offline as harness
    reference = harness.run_control()
    original = harness.run_control
    calls = []

    def spy(*args, **kwargs):
        actual = original(*args, **kwargs)
        calls.append(actual)
        return actual

    monkeypatch.setattr(harness, 'run_control', spy)
    monkeypatch.chdir(tmp_path)
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    ns = {'AP361_REPO_ROOT': ROOT}
    try:
        for cell in nb.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
        assert len(calls) == 2
        assert ns['result'] == reference == calls[0]
        pd.testing.assert_frame_equal(ns['summary'], pd.DataFrame(reference['summary']))
        pd.testing.assert_frame_equal(ns['bins_table'], pd.DataFrame(reference['bins']))
        expected_gaps = pd.DataFrame(reference['summary'])[['evaluation', 'ece', 'brier']]
        for metric in ('ece', 'brier'):
            expected_gaps[metric + '_minus_in_sample'] = expected_gaps[metric] - expected_gaps.loc[0, metric]
        pd.testing.assert_frame_equal(ns['gap_table'], expected_gaps)
        for ax, summary in zip(ns['axes'], reference['summary']):
            bins = [b for b in reference['bins'] if b['evaluation'] == summary['evaluation']]
            assert [b['lower'] for b in bins] + [bins[-1]['upper']] == reference['manifest']['bin_edges']
            occupied = [b for b in bins if b['count']]
            np.testing.assert_allclose(ax.collections[0].get_offsets(),
                                       [[b['mean_pred'], b['frac_pos']] for b in occupied])
            np.testing.assert_allclose(ax.collections[0].get_sizes(), [b['count'] * 5 for b in occupied])
            assert list(ax.lines[0].get_xdata()) == [0, 1]
            assert list(ax.lines[0].get_ydata()) == [0, 1]
            assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
            assert ax.get_xlim() == (0, 1) and ax.get_ylim() == (0, 1)
        manifest = reference['manifest']
        for actual, expected in zip(ns['fold_manifest'].to_dict('records'), manifest['folds']):
            assert actual['fit_groups'] == ', '.join(expected['fit']['groups'])
            assert actual['evaluation_groups'] == ', '.join(expected['evaluation']['groups'])
            assert actual['fit_n_rows'] == len(expected['fit']['ids']) == 54
            assert actual['evaluation_n_rows'] == len(expected['evaluation']['ids']) == 18
            assert actual['fit_n_groups'] == 18 and actual['evaluation_n_groups'] == 6
            assert actual['fit_sha256'] == expected['fit_sha256']
            assert actual['group_overlap'] == actual['confirmation_fit_overlap'] == 0
        assert ns['coverage'].iloc[0]['ids_with_exactly_one_oof'] == 72
        assert set(manifest['oof_counts'].values()) == {1}
        changed = calls[1]
        for before, after in zip(manifest['fixture'], changed['manifest']['fixture']):
            assert {k: v for k, v in before.items() if k != 'label'} == {k: v for k, v in after.items() if k != 'label'}
            assert after['label'] == (1 - before['label'] if before['split'] == 'confirmation' else before['label'])
        for key in ('folds', 'final_state', 'final_fit_sha256', 'oof_counts', 'confirmation_locked'):
            assert changed['manifest'][key] == manifest[key]
        assert all(ns['checks'].values())
        assert ns['negative_control']['passed'].all()
        assert not list(tmp_path.iterdir())
    finally:
        plt.close('all')


def test_saved_clean_run_and_provenance():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
    assert not any(o.output_type == 'error' for c in cells for o in c.outputs)
    assert sum('image/png' in o.get('data', {}) for c in cells for o in c.outputs) == 1
    text = ''.join(o.get('text', '') for c in cells for o in c.outputs if o.output_type == 'stream')
    provenance = json.loads(text)
    from examples import calibration_crossfit_optimism_offline as harness
    assert provenance['fixture_sha256'] == harness.run_control()['manifest']['fixture_sha256']
    assert provenance['harness_sha256'] == hashlib.sha256(Path(harness.__file__).read_bytes()).hexdigest()
    assert provenance['seed'] == 348
    assert provenance['review_status'] == 'not_reviewed'
    assert provenance['bin_edges'] == np.linspace(0, 1, 9).tolist()
    assert all(provenance['versions'].values())
    narrative = '\n'.join(c.source for c in nb.cells if c.cell_type == 'markdown')
    assert 'not a universal optimism estimate' in narrative
    assert 'not acceptance of real validation' in narrative
