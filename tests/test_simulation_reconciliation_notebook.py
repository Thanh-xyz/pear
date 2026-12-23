"""AP181: synthetic notebook contract and saved-output regression checks."""
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import nbformat
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/75_simulation_reconciliation_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(notebook)
    namespace = {}
    for cell in notebook.cells:
        if cell.cell_type == 'code':
            exec(compile(cell.source, str(NOTEBOOK), 'exec'), namespace)
    yield notebook, namespace
    plt.close('all')


def test_notebook_uses_public_evaluator_and_synthetic_boundary(executed):
    notebook, ns = executed
    text = '\n'.join(c.source for c in notebook.cells)
    assert 'from eval.simulation_reconciliation import reconcile_simulation_execution' in text
    for warning in ('SYNTHETIC', 'not_reviewed', 'not deployment wall-clock',
                    'execution - simulation', 'No bootstrap/CI'):
        assert warning in text
    assert ns['REVIEW_STATUS'] == 'not_reviewed'
    assert ns['provenance']['fixture_sha256'] == ns['fixture_hash']
    assert len(ns['fixture_hash']) == 64


def test_hand_calculated_values_and_unknowns(executed):
    _, ns = executed
    result = ns['result']
    assert (result['n_simulation'], result['n_execution'], result['n_paired']) == (6, 6, 5)
    assert [r['id'] for r in result['simulation_only']] == ['sim-only']
    assert [r['id'] for r in result['execution_only']] == ['exec-only']
    assert len(result['mismatches']) == 5
    for metric, eligible, mean in [('correct', 3, -1/3), ('cost_usd', 4, .005),
                                   ('latency', 3, 1/6)]:
        m = result['metrics'][metric]
        assert m['n_eligible_pairs'] == eligible
        assert m['n_paired'] == 5
        assert m['coverage_of_paired'] == eligible/5
        assert m.get('mean_delta', m.get('mean_delta_s')) == pytest.approx(mean)
    rows = {r['id']: r for r in result['records']}
    assert rows['002']['simulation_correct'] is None
    assert rows['002']['execution_cost_usd'] is None
    assert rows['002']['cost_usd_delta'] is None
    assert rows['002']['latency_delta_s'] is None
    assert rows['003']['execution_correct'] is None
    assert rows['003']['correct_delta'] is None
    assert rows['003']['latency_delta_s'] is None
    assert 'latency_incompatible' in rows['003']['reasons']
    assert result['metrics']['latency']['strata'][0]['kind'] == 'modeled'
    json.dumps(result, allow_nan=False)


def test_saved_outputs_and_figure(executed):
    notebook, ns = executed
    outputs = [o for c in notebook.cells if c.cell_type == 'code' for o in c.outputs]
    assert all(c.execution_count is not None for c in notebook.cells if c.cell_type == 'code')
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    rendered = '\n'.join(o.get('text', '') + ''.join(
        str(v) for k, v in o.get('data', {}).items() if k != 'image/png') for o in outputs)
    assert 'NaN' not in rendered and 'Traceback' not in rendered
    marker = 'SYNTHETIC reconciliation summary: '
    summary = json.loads(next(o.text.split(marker, 1)[1].strip() for o in outputs
                              if marker in o.get('text', '')))
    assert summary['metrics'] == ns['result']['metrics']
    assert summary['n_paired'] == 5
    ax = ns['ax']
    assert ax.get_ylim()[0] == 0
    assert '%' in ax.get_ylabel()
    assert '5 matched' in ax.get_xlabel()
    assert ax.get_legend() is not None
    assert [p.get_height() for p in ax.patches] == [60, 80, 60]
