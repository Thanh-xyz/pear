"""Notebook integration checks: no real-clock performance threshold."""
from hashlib import sha256
from pathlib import Path
import json

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest

from examples.cache_lookup_scaling_offline import make_fixture, QUERY_TYPES

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/cache_lookup_scaling_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    nb = json.loads(NOTEBOOK.read_text())
    ns = {'__name__': '__notebook_test__'}
    for cell in nb['cells']:
        if cell['cell_type'] == 'code':
            exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
    yield nb, ns
    plt.close('all')


def test_full_grid_finite_and_provenance(executed):
    _, ns = executed
    config, real = ns['CONFIG'], ns['real']
    expected = {(size, query) for size in config['sizes'] for query in QUERY_TYPES}
    assert len(config['sizes']) >= 3
    assert set(zip(real.cache_size, real.query_type)) == expected
    assert len(real) == len(expected)
    for row in real.itertuples():
        assert len(row.samples_ms) == config['repeats']
        assert np.isfinite(row.samples_ms).all()
        assert (np.array(row.samples_ms) >= 0).all()
        assert row.p50_ms <= row.p95_ms
        assert row.fixture_sha256 == make_fixture(row.cache_size, row.dimension, row.seed)['hash']
        assert row.correctness_checked
        assert row.expected_id == ('entry-0' if row.query_type != 'miss' else None)
        assert row.scope == 'lookup-only'
        assert row.preflight == 1
        assert row.warmup == config['warmup']
        assert row.seed == config['seed']
    assert ns['summary'].n.eq(config['repeats']).all()
    for column, path in [('harness_sha256', 'examples/cache_lookup_scaling_offline.py'),
                         ('cache_sha256', 'src/cache.py')]:
        assert ns['provenance'].iloc[0][column] == sha256((ROOT / path).read_bytes()).hexdigest()


def test_control_and_plot_contract(executed):
    _, ns = executed
    control = ns['control']
    assert len(control) == len(ns['real'])
    assert control.p50_ms.to_numpy() == pytest.approx([2.5] * len(control))
    assert control.p95_ms.to_numpy() == pytest.approx([3.85] * len(control))
    assert ns['control_summary'].n.eq(4).all()
    assert control.samples_ms.map(lambda x: x == [1., 2., 3., 4.]).all()
    pd.testing.assert_frame_equal(control[['cache_size', 'query_type', 'fixture_sha256']],
                                  ns['real'][['cache_size', 'query_type', 'fixture_sha256']])
    assert len(ns['axes']) == 3
    for ax, query in zip(ns['axes'], QUERY_TYPES):
        assert ax.get_title() == query
        assert 'entries' in ax.get_xlabel() and 'ms' in ax.get_ylabel()
        assert ax.get_ylim()[0] == 0
        assert len(ax.get_legend().texts) == 2
        assert len(ax.lines) == 2
        group = ns['summary'].loc[ns['summary'].query_type.eq(query)].sort_values('cache_size')
        np.testing.assert_allclose(ax.lines[0].get_ydata(), group.p50_ms)
        np.testing.assert_allclose(ax.lines[1].get_ydata(), group.p95_ms)


def test_saved_outputs_and_scope():
    nb = json.loads(NOTEBOOK.read_text())
    code = [cell for cell in nb['cells'] if cell['cell_type'] == 'code']
    assert [cell['execution_count'] for cell in code] == list(range(1, len(code) + 1))
    assert all(output['output_type'] != 'error' for cell in code for output in cell['outputs'])
    assert any('image/png' in out.get('data', {}) for cell in code for out in cell['outputs'])
    text = '\n'.join(''.join(cell['source']) for cell in nb['cells'])
    for warning in ['lookup-only', 'end-to-end', '<50 ms', 'SLA', 'not_reviewed',
                    'cache mới', 'forbidden_encoder', 'tiệm cận']:
        assert warning in text
