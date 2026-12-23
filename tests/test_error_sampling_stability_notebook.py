"""AP396: offline execution and semantic reconciliation with the AP191 harness."""
import copy
import hashlib
import json
from pathlib import Path
import socket

import pandas as pd
import pytest

from examples.error_sampling_stability_offline import compare_sampling, SEEDS

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/error_sampling_stability_offline.ipynb'


@pytest.fixture(scope='module')
def namespace():
    import matplotlib
    matplotlib.use('Agg')
    with pytest.MonkeyPatch.context() as mp:
        def denied(*args, **kwargs):
            raise AssertionError('Offline notebook must not use network')
        for attr in ('create_connection', 'getaddrinfo'):
            mp.setattr(socket, attr, denied)
        for attr in ('connect', 'connect_ex'):
            mp.setattr(socket.socket, attr, denied)
        mp.chdir(ROOT / 'notebooks')
        ns = {}
        for cell in json.loads(NOTEBOOK.read_text())['cells']:
            if cell['cell_type'] == 'code':
                exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
        yield ns
        ns['plt'].close('all')


def test_clean_execution_and_saved_outputs():
    import nbformat
    from nbclient import NotebookClient
    saved = nbformat.read(NOTEBOOK, as_version=4)
    fresh = copy.deepcopy(saved)
    for cell in fresh.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    executed = NotebookClient(fresh, timeout=120, kernel_name='python3',
        resources={'metadata': {'path': str(ROOT)}}).execute()
    for nb in (saved, executed):
        cells = [c for c in nb.cells if c.cell_type == 'code']
        assert [c.execution_count for c in cells] == list(range(1, 6))
        outputs = [o for c in cells for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert sum('image/png' in o.get('data', {}) for o in outputs) == 2
        assert sum('text/html' in o.get('data', {}) for o in outputs) == 7
        assert 'fixture_sha256' in json.dumps(outputs)
        assert 'not_reviewed' in json.dumps(outputs)


def test_harness_parity_budget_seed_and_hash(namespace):
    ns = namespace
    assert ns['SEEDS'] == SEEDS == (7, 19, 42, 101, 2026)
    assert ns['rows'] == ns['input_before']
    assert ns['fixture_sha256'] == hashlib.sha256(json.dumps(
        ns['rows'], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    expected = compare_sampling()
    for key in expected:
        pd.testing.assert_frame_equal(ns['tables'][key], expected[key])
    summary = ns['summary']
    assert len(summary) == 20
    assert summary.available.tolist() == [245, 184] * 10
    assert summary.requested.tolist() == summary.selected.tolist() == [30, 20] * 10
    assert summary.shortfall.eq(0).all()
    assert summary.eligible_sources.tolist() == [5, 4] * 10
    assert ns['selections'].review_status.eq('not_reviewed').all()
    assert len(ns['selections']) == 500


def test_source_identity_and_capacity_tables(namespace):
    ns = namespace
    capacity = ns['source_capacity']
    assert len(capacity) == 12
    assert len(ns['ineligible_sources']) == 3
    assert set(ns['ineligible_sources'].source) == {'no_errors', 'under_only'}
    missing = capacity.loc[capacity.source_missing]
    literal = capacity.loc[capacity.source.eq('<missing>')]
    assert missing.available.tolist() == [2, 1]
    assert literal.available.tolist() == [1, 1]
    assert not literal.source_missing.any()
    selections = ns['selections']
    for row in ns['summary'].to_dict('records'):
        chosen = selections.loc[selections.sampler.eq(row['sampler']) &
            selections.seed.eq(row['seed']) & selections.route.eq(row['route'])]
        count = len(chosen[['source_missing', 'source']].drop_duplicates())
        assert row['covered_sources'] == count
        assert row['source_coverage'] == count / row['eligible_sources']
    for row in ns['overlap'].to_dict('records'):
        sets = [set(selections.loc[selections.sampler.eq(row['sampler']) &
            selections.route.eq(row['route']) & selections.seed.eq(seed), 'id'])
            for seed in (row['left_seed'], row['right_seed'])]
        assert row['intersection'] == len(sets[0] & sets[1])
        assert row['union'] == len(sets[0] | sets[1])
        assert row['jaccard'] == row['intersection'] / row['union']


def test_view_is_detached_and_source_filters_do_not_conflate(namespace):
    ns = namespace
    before = ns['selections'].copy(deep=True)
    view = ns['membership_view'](sampler='source_stratified', source_missing=True)
    assert len(view) == 3 and view.source.isna().all()
    literal = ns['membership_view'](sampler='source_stratified', source='<missing>')
    assert len(literal) == 2 and not literal.source_missing.any()
    assert ns['membership_view'](source='<missing>', source_missing=True).empty
    view.loc[0, 'review_status'] = 'reviewed'
    pd.testing.assert_frame_equal(ns['selections'], before)


def test_chart_values_labels_and_denominators(namespace):
    ns = namespace
    for axes, wides, metric in (
        (ns['coverage_axes'], ns['coverage_wides'], 'source_coverage'),
        (ns['overlap_axes'], ns['overlap_wides'], 'jaccard'),
    ):
        for ax, wide, route in zip(axes, wides, ns['ROUTES']):
            assert ax.get_ylim() == (0, 1)
            assert ax.get_legend() is not None
            assert 'denominator' in ax.get_xlabel()
            assert 'unitless' in ax.get_ylabel()
            for bars, sampler in zip(ax.containers, ns['SAMPLERS']):
                assert [bar.get_height() for bar in bars] == pytest.approx(wide[sampler].tolist())
                table = ns['summary'] if metric == 'source_coverage' else ns['overlap']
                expected = table.loc[table.route.eq(route) & table.sampler.eq(sampler), metric]
                assert sorted(wide[sampler]) == pytest.approx(sorted(expected))
                assert all(bar.get_y() == 0 for bar in bars)
