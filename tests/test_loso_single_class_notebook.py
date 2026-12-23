"""AP427: real clean-kernel execution and semantic saved-output verification."""
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/loso_single_class_offline.ipynb'

CHECK = '''
import math
assert calls == [419], calls
assert per_source.n_samples.tolist() == [4, 6, 8, 10]
assert per_source.n_groups.tolist() == [4, 6, 8, 10]
assert per_source.class_0.tolist() == [4, 0, 4, 5]
assert per_source.class_1.tolist() == [0, 6, 4, 5]
assert per_source.n_train.tolist() == [24, 22, 20, 18]
assert per_source.n_eval_classes.tolist() == [1, 1, 2, 2]
assert per_source.auc.isna().tolist() == [True, True, False, False]
assert coverage.valid_auc.tolist() == [2, 18]
assert coverage.undefined_auc.tolist() == [2, 10]
assert coverage.total.tolist() == [4, 28]
assert coverage.coverage_fraction.tolist() == [2/4, 18/28]
for record, fold in zip(records, report['folds'], strict=True):
    y = [r['target'] for r in fold['eval_rows']]
    assert math.isclose(record['brier_per_eval_row'], sum((a-b)**2 for a,b in zip(y, fold['scores'])) / len(y))
    assert math.isfinite(record['log_loss_per_eval_row'])
    assert record['auc'] == fold['auc'] and record['auc_reason'] == fold['auc_reason']
assert summary['macro_valid_fold_auc'] == 1.0
assert math.isclose(summary['pooled_oof_auc'], 0.8769230769230769)
print('AP427 clean kernel semantic checks PASS')
'''


@pytest.fixture(scope='module')
def executed():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    for c in notebook.cells:
        if c.cell_type == 'code':
            c.outputs, c.execution_count = [], None
    guard = f'''
import sys, socket
sys.path.insert(0, {str(ROOT)!r})
def forbidden(*args, **kwargs):
    raise AssertionError('AP427 test forbids network')
for key in ('connect', 'connect_ex'):
    setattr(socket.socket, key, forbidden)
for key in ('create_connection', 'getaddrinfo'):
    setattr(socket, key, forbidden)
from examples import loso_single_class_offline as original_harness
original_run = original_harness.run_example
calls = []
def spy(*args, **kwargs):
    calls.append(kwargs.get('seed'))
    return original_run(*args, **kwargs)
original_harness.run_example = spy
'''
    notebook.cells.insert(0, nbformat.v4.new_code_cell(guard))
    notebook.cells.append(nbformat.v4.new_code_cell(CHECK))
    return NotebookClient(notebook, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_fresh_kernel_harness_and_denominators(executed):
    outputs = [o for c in executed.cells if c.cell_type == 'code' for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert any('AP427 clean kernel semantic checks PASS' in o.get('text', '') for o in outputs)


def test_saved_outputs_semantic_contract():
    from examples.loso_single_class_offline import run_example
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    code = [c for c in notebook.cells if c.cell_type == 'code']
    assert [c.execution_count for c in code] == list(range(1, len(code)+1))
    outputs = [o for c in code for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    payloads = [o['data']['application/json'] for o in outputs
                if 'application/json' in o.get('data', {})]
    assert len(payloads) == 2
    records = payloads[0]['per_source']
    expected = run_example()
    assert payloads[1]['summary'] == expected['summary']
    for row, fold in zip(records, expected['folds'], strict=True):
        assert row['source'] == fold['held_out_source']
        assert row['auc'] == fold['auc'] and row['auc_reason'] == fold['auc_reason']
        assert row['n_samples'] == fold['n_eval']
        assert row['n_groups'] == len({r['group_id'] for r in fold['eval_rows']})
        assert row['class_0'] + row['class_1'] == row['n_samples']
    assert len(records) == 4
    text = '\n'.join(o.get('text', '') for o in outputs)
    assert expected['fixture_sha256'] in text
    assert 'semantic invariants PASS' in text and 'SYNTHETIC ONLY' in text
    json.dumps(payloads, allow_nan=False)
