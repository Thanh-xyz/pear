"""AP395: execute the presentation with the AP340 offline guard, verify numbers."""
import hashlib
from pathlib import Path

import nbformat
import numpy as np
import pytest

from examples.benchmark_group_concentration_offline import offline_guard, run_example

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/benchmark_group_concentration_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    import matplotlib
    matplotlib.use('Agg')
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    ns = {'__name__': '__main__'}
    with offline_guard():
        for cell in nb.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    return ns


def test_fixed_groups_sizes_and_provenance(executed):
    ns = executed
    assert ns['sizes'].n_group.tolist() == [3, 3, 3]
    assert ns['sizes'].n_ID.tolist() == [12, 12, 20]
    assert ns['sizes'][['gain IDs', 'neutral IDs', 'loss IDs']].values.tolist() == [
        [4, 4, 4], [8, 2, 2], [16, 2, 2]]
    assert ns['sizes']['largest share (IDs/n_ID)'].tolist() == pytest.approx([1/3, 2/3, .8])
    assert ns['sizes']['HHI (dimensionless)'].tolist() == pytest.approx([1/3, .5, .66])
    assert ns['review_status'] == 'not_reviewed'
    assert (ns['SEED'], ns['N_BOOTSTRAP']) == (340, 4096)
    assert ns['provenance']['fixture_sha256'] == hashlib.sha256(ns['fixture_json'].encode()).hexdigest()
    for path, digest in ns['provenance']['source_sha256'].items():
        assert digest == hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def test_reference_and_presented_bootstrap_numbers(executed):
    ns = executed
    expected = run_example()
    for metric, factor in [('accuracy', 1), ('cost', .125)]:
        rows = ns['metrics'].query('metric == @metric').set_index('scenario')
        assert rows['point delta'].tolist() == pytest.approx(np.array([0, .5, .7]) * factor)
        for name, scenario in expected['scenarios'].items():
            row, ref, actual = rows.loc[name], scenario['reference'][metric], scenario['comparison'][metric]
            draws = ns['distribution'].query('scenario == @name and metric == @metric')
            assert len(draws) == 27
            assert draws.probability.sum() == pytest.approx(1)
            assert draws.delta.tolist() == pytest.approx(ref['draws'])
            assert [row['MC CI95 low'], row['MC CI95 high']] == [actual['ci95_low'], actual['ci95_high']]
            assert [row['27-list linear low'], row['27-list linear high']] == pytest.approx(np.quantile(draws.delta, [.025, .975]))
            assert [row['exact percentile low'], row['exact percentile high']] == [-factor, factor]
            assert row['resampling SD'] == pytest.approx(np.std(draws.delta, ddof=0))
            assert row['resampling mean'] == pytest.approx(np.mean(draws.delta))
            assert row['eligible groups'] == 3
            assert row['eligible IDs'] == scenario['sizes']['n_ID']
        # Finite-list interpolation and distribution percentiles must not be conflated.
        assert rows.loc['balanced', '27-list linear low'] != rows.loc['balanced', 'exact percentile low']


def test_plot_units_legends_and_scope(executed):
    axes = executed['fig'].axes
    assert len(axes) == 4
    for ax in axes:
        assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
    assert 'accuracy fraction' in axes[0].get_xlabel()
    assert 'USD per ID' in axes[1].get_xlabel()
    for ax in axes[2:]:
        assert '27' in ax.get_ylabel()
        assert ax.get_ylim()[0] == 0
        assert len(ax.lines) == 3
    text = '\n'.join(c.source for c in nbformat.read(NOTEBOOK, as_version=4).cells if c.cell_type == 'markdown')
    for phrase in ['not effective independent sample size', 'No population coverage guarantee',
                   'not a real benchmark', 'not_reviewed', 'held-out', '27 equiprobable']:
        assert phrase.lower() in text.lower()
