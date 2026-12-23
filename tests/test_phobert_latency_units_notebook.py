"""AP272: direct helper parity, dimensional accounting and clean-kernel UI."""
import hashlib
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/phobert_latency_units_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    return NotebookClient(nbformat.read(NOTEBOOK, as_version=4), timeout=120,
                          kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


@pytest.fixture(scope='module')
def namespace():
    from unittest.mock import patch
    from examples import phobert_cold_start_offline as cold
    from examples import phobert_batch_accounting_offline as batch
    ns = {}
    with patch.object(cold, 'run_example', wraps=cold.run_example) as c, \
         patch.object(batch, 'run_example', wraps=batch.run_example) as b:
        for cell in nbformat.read(NOTEBOOK, as_version=4).cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
        assert c.call_count == b.call_count == 1
    return ns


def test_clean_kernel_saved_outputs(executed):
    for nb in (executed, nbformat.read(NOTEBOOK, as_version=4)):
        code = [c for c in nb.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in code)
        outputs = [o for c in code for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
        assert sum('text/html' in o.get('data', {}) for o in outputs) >= 3
        text = json.dumps(outputs)
        for marker in ('synthetic_only', 'fixture_sha256', 'schedule_sha256',
                       'checkpoint_cpu_latency_ms', 'not_reviewed'):
            assert marker in text


def test_helper_parity_and_hashes(namespace, tmp_path):
    from examples.phobert_cold_start_offline import run_example as cold
    from examples.phobert_batch_accounting_offline import run_example as batch
    ns = namespace
    assert ns['cold_result'] == cold(tmp_path)
    assert ns['batch_result'] == batch()
    for result in (ns['cold_result'], ns['batch_result']):
        assert result['synthetic_only'] is True
        assert result['model_inference_measured'] is False
        assert result['checkpoint_cpu_latency_ms'] is None
        assert result['monetary_cost'] is None
    for manifest, digest in [('fixture_manifest', 'fixture_sha256'),
                             ('schedule_manifest', 'schedule_sha256')]:
        payload = json.dumps(ns[manifest], sort_keys=True, separators=(',', ':'), allow_nan=False)
        assert ns[digest] == hashlib.sha256(payload.encode()).hexdigest()
    assert ns['fixture_manifest']['review_status'] == 'not_reviewed'
    assert not Path(ns['fixture']).exists()


def test_decomposition_units_and_nulls(namespace):
    ns = namespace
    assert ns['decomposition'] == {'loader_ms': 120, 'logits_ms': 17, 'total_ms': 137}
    for scenario in ns['cold_result']['scenarios']:
        table = ns['cold_table'][ns['cold_table'].warmup_requests == scenario['warmup']].set_index('phase')
        assert table.loc['cold request total', 'synthetic_ms'] == 120 + 17
        assert table.loc['excluded warmup total', 'synthetic_ms'] == (20 if scenario['warmup'] else 0)
        assert table.loc['steady mean', 'synthetic_ms'] == pytest.approx(10)
        assert table.loc['steady mean', 'n_requests'] == 5
        assert table.loc['reuse mean', 'n_requests'] == 3
    assert ns['batch_table'].batch_elapsed_ms.tolist() == [40, 28, 22]
    for row, expected in zip(ns['batch_table'].to_dict('records'), ns['batch_result']['scenarios']):
        assert row == {k: expected[k] for k in row}
        assert row['n_questions'] == 5
        assert row['amortized_ms_per_question'] == row['batch_elapsed_ms'] / 5
        assert row['throughput_questions_per_s'] == 5000 / row['batch_elapsed_ms']
        assert row['request_latency_quantiles'] is None


def test_plot_units_and_offline_guards(namespace):
    ns = namespace
    assert len(ns['axes']) == 4
    assert len({ax.get_ylabel() for ax in ns['axes']}) == 4
    for ax in ns['axes']:
        assert ax.get_ylim()[0] == 0
        assert ax.get_xlabel() and ax.get_legend() is not None
    with pytest.raises(AssertionError, match='forbidden'):
        ns['offline_import']('torch')
    with pytest.raises(AssertionError, match='forbidden'):
        ns['forbidden']()
