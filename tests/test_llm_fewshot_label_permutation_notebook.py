"""AP563: execute the UI with network/default clients forbidden."""
import ast
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/llm_fewshot_label_permutation_offline.ipynb'

GUARD = '''
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
import socket
def forbidden(*args, **kwargs):
    raise AssertionError('AP563 forbids network and default model clients')
for name in ('connect', 'connect_ex'):
    setattr(socket.socket, name, forbidden)
for name in ('create_connection', 'getaddrinfo', 'gethostbyname'):
    setattr(socket, name, forbidden)
from src.routers import llm_router
llm_router._default_client_factory = forbidden
from examples import llm_fewshot_label_permutation_offline as h
expected = h.run_experiment()
original_run = h.run_experiment
calls = []
def spy():
    calls.append(1)
    return original_run()
h.run_experiment = spy
'''

CHECK = '''
assert calls == [1] and result == expected
assert observations.to_dict('records') == result['observations']
assert paired.to_dict('records') == result['paired']
assert ledger.to_dict('records') == result['ledger']
assert metadata['seed'] == 563 and metadata['rng_seed'] is None
assert metadata['random_sampling'] is False
assert metadata['review_status'] == 'not_reviewed'
for field in ('source_examples_sha256', 'source_file_sha256', 'fixture_sha256', 'schedule_sha256'):
    assert metadata[field] == result[field] and len(metadata[field]) == 64
assert metadata['harness_sha256'] == sha256((root / 'examples/llm_fewshot_label_permutation_offline.py').read_bytes()).hexdigest()
assert result['source_file_sha256'] == sha256((root / 'src/routers/llm_router.py').read_bytes()).hexdigest()
assert histogram.values.tolist() == [[1, 1, 2, 1, 1]] * 3
assert len(example_positions) == 18
for arm, examples in conditions.items():
    shown = example_positions.loc[example_positions.condition == arm]
    assert shown.position.tolist() == list(range(1, 7))
    assert shown.donor_position.tolist() == [i + 1 for i in h.PERMUTATIONS[arm]]
    for (_, row), before, after in zip(shown.iterrows(), conditions['baseline'], examples, strict=True):
        for column, field in (('id', 'id'), ('question', 'question'), ('rationale', 'reason'), ('difficulty', 'difficulty')):
            assert row[column + '_before'] == before[field]
            assert row[column + '_after'] == after[field]
        assert {k: v for k, v in before.items() if k != 'difficulty'} == {k: v for k, v in after.items() if k != 'difficulty'}
assert summary.pair_denominator.tolist() == [5, 5]
assert summary.difficulty_comparable_pairs.tolist() == [3, 3]
assert summary.tier_changed_pairs.tolist() == [0, 1]
assert summary.fallback_changed_pairs.tolist() == [0, 1]
assert len(paired_status) == 10
for row in paired_status.to_dict('records'):
    for arm, prefix in (('baseline', 'baseline_'), (row['condition'], '')):
        obs = next(o for o in result['observations'] if o['condition'] == arm and o['id'] == row['id'])
        for field in fields:
            assert row[prefix + field] == obs[field]
assert all(value is None for field in unknown_fields for value in observations[field])
assert len(observations.loc[observations.fallback]) == 5
assert paired.loc[~paired.difficulty_comparable.astype(bool), 'difficulty_changed'].isna().all()
'''


@pytest.fixture(scope='module')
def executed():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell(CHECK))
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_clean_execution_invariants_metadata_and_tables(executed):
    outputs = [o for c in executed.cells if c.cell_type == 'code' for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert all(c.execution_count is not None for c in executed.cells if c.cell_type == 'code')
    assert sum('text/html' in o.get('data', {}) for o in outputs) == 8


def test_shared_harness_only_and_adjacent_warning():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    code = '\n'.join(c.source for c in nb.cells if c.cell_type == 'code')
    calls = [n for n in ast.walk(ast.parse(code)) if isinstance(n, ast.Call)]
    for name in ('make_conditions', 'run_experiment', 'paired_table'):
        assert sum(isinstance(n.func, ast.Name) and n.func.id == name for n in calls) == 1
    assert not any(isinstance(n.func, ast.Attribute) and n.func.attr in
                   {'generate', 'route', 'route_with_telemetry'} for n in calls)
    cell = next(i for i, c in enumerate(nb.cells) if c.id == 'routing')
    warning = nb.cells[cell - 1].source
    assert 'ScheduledClient' in warning and 'NOT causal evidence' in warning
    assert 'real LLM' in warning and 'unknown/null' in warning
    assert nb.metadata.ap563.seed == 563


def test_saved_run_all_outputs():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    code = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in code] == list(range(1, len(code) + 1))
    assert not any(o.output_type == 'error' for c in code for o in c.outputs)
    assert sum('text/html' in o.get('data', {}) for c in code for o in c.outputs) == 8
