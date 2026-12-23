"""AP169: execute fresh synthetic evidence and compare shared reference APIs."""
import hashlib
import json
from pathlib import Path
import socket
from unittest.mock import patch

import nbformat
import pandas as pd
import pytest

from eval import plots
from src.routers import threshold

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/74_calibration_source_coverage_offline.ipynb'


@pytest.fixture(scope='module')
def executed(tmp_path_factory):
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    ns = {'__name__': '__main__', 'AP169_OUTPUT_ROOT': tmp_path_factory.mktemp('ap169')}

    def denied(*args, **kwargs):
        raise AssertionError('Network, fitting and threshold selection forbidden')

    with pytest.MonkeyPatch.context() as guard:
        guard.chdir(ROOT)
        guard.setattr(socket.socket, 'connect', denied)
        guard.setattr(socket.socket, 'connect_ex', denied)
        guard.setattr(socket, 'create_connection', denied)
        guard.setattr(socket, 'getaddrinfo', denied)
        for name in ('fit_tier_calibrator', 'select_threshold_under_budget',
                     'select_threshold_for_target_accuracy'):
            guard.setattr(threshold, name, denied)
        with patch.object(plots, 'compute_reliability_bins', wraps=plots.compute_reliability_bins) as bins, \
             patch.object(plots, 'plot_reliability_diagram', wraps=plots.plot_reliability_diagram) as plot:
            for cell in nb.cells:
                if cell.cell_type == 'code':
                    exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
            ns['api_counts'] = (bins.call_count, plot.call_count)
    return ns


def test_reference_metrics_and_counts(executed):
    ns = executed
    assert ns['api_counts'] == (9, 3)
    assert len(ns['rows']) == 144
    assert len({r['id'] for r in ns['rows']}) == 144
    assert all(r['review_status'] == 'not_reviewed' for r in ns['rows'])
    for tier in ns['TIERS']:
        for source in (*ns['SOURCES'], 'aggregate'):
            rows = [r for r in ns['rows'] if r['tier'] == tier
                    and (source == 'aggregate' or r['source'] == source)]
            actual = ns['reliability'][f'{tier}/{source}']
            assert actual == plots.compute_reliability_bins(
                [r['correct'] for r in rows], [r['probability'] for r in rows], n_bins=4)
            assert sum(b['count'] for b in actual['bins']) == actual['n_valid']
        total = ns['reliability'][f'{tier}/aggregate']
        for key in ('n_total', 'n_valid', 'n_skipped'):
            assert total[key] == sum(ns['reliability'][f'{tier}/{s}'][key] for s in ns['SOURCES'])
    assert sum(ns['reliability'][f'{t}/aggregate']['n_valid'] for t in ns['TIERS']) == 100


def test_masking_and_missing_not_zero(executed):
    ns = executed
    for tier in ('local', 'flash'):
        assert ns['reliability'][f'{tier}/aggregate']['ece'] == pytest.approx(0)
        for source in ns['SOURCES']:
            assert ns['reliability'][f'{tier}/{source}']['ece'] == pytest.approx(.25)
    empty = ns['reliability']['pro/source_B']
    assert (empty['n_total'], empty['n_valid'], empty['n_skipped']) == (24, 0, 24)
    assert all(empty[k] is None for k in ('ece', 'brier', 'mce'))
    view = ns['readable'](ns['strata_table'])
    missing = view.loc[view.tier.eq('pro') & view.source.eq('source_B')].iloc[0]
    assert missing.ece == missing.brier == 'N/A'
    data = json.loads((ns['RUN_DIR'] / 'reliability.json').read_text())
    assert data['pro/source_B']['ece'] is None
    csv = pd.read_csv(ns['RUN_DIR'] / 'strata.csv', keep_default_na=False)
    assert csv.loc[csv.tier.eq('pro') & csv.source.eq('source_B'), 'ece'].item() == 'N/A'


def test_exports_and_provenance(executed):
    ns = executed
    root = ns['RUN_DIR']
    assert not root.is_relative_to(ROOT)
    fixture = json.loads((root / 'fixture.json').read_text())
    assert fixture['seed'] == 169 and fixture['synthetic'] is True
    assert hashlib.sha256(ns['canonical'](fixture).encode()).hexdigest() == ns['fixture_sha256']
    manifest = json.loads((root / 'manifest.json').read_text())
    assert len(manifest) == 9
    for name, digest in manifest.items():
        path = root / name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
        if name.endswith('.png'):
            assert path.read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
    assert ns['metadata']['production_threshold'] is None
    assert ns['metadata']['calibrator_fit'] is False


def test_saved_notebook_outputs_and_scope():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    code = '\n'.join(c.source for c in nb.cells if c.cell_type == 'code')
    assert 'from eval.plots import compute_reliability_bins, plot_reliability_diagram' in code
    assert 'def compute_reliability_bins' not in code
    for forbidden in ('fit_tier_calibrator', 'select_threshold_under_budget',
                      'select_threshold_for_target_accuracy'):
        assert forbidden not in code
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in cells)
    assert not any(o.output_type == 'error' for c in cells for o in c.outputs)
    assert sum('image/png' in o.get('data', {}) for c in cells for o in c.outputs) == 3
