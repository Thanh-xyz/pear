"""AP491: clean-kernel execution, saved output and production trace parity."""
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

from notebooks.chain_analysis_schema_control_view import (
    PLAN, SOLUTION, TapeClient, fixture, fixture_hash, offline_guard, run_controls, select,
)

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/chain_analysis_schema_control_offline.ipynb'


@pytest.fixture(scope='module')
def replay():
    return run_controls()


def test_three_independent_gates(replay):
    rows = replay['rows']
    assert len(rows) == 16 and rows.calls.sum() == 40
    assert len(replay['traces']) == 40
    for config in ['C2', 'C2-mix']:
        subset = select(rows, config=config).set_index('case_id')
        assert subset.loc[['missing_field', 'wrong_type', 'whitespace'], 'calls'].tolist() == [1]*3
        pair = subset.loc[['valid_accept', 'wrong_plan_accept']]
        assert pair.schema_valid.all() and pair.verify_passed.all()
        assert pair.plan_design.nunique() == 2
        triple = subset.loc[['valid_accept', 'same_solution_reject', 'same_solution_bad_json']]
        assert triple.solved_text.tolist() == [SOLUTION]*3
        assert triple.verify_passed.tolist() == [True, False, None]
        assert triple.calls.tolist() == [3, 3, 3]
        assert subset.loc['reject_then_accept', 'calls'] == 5
        assert subset.loc['reject_then_accept', 'verify_loops'] == 2
    assert set(rows.review_status) == {'not_reviewed'}
    assert set(rows.model_quality) == {'unknown'}


def test_trace_and_tape_parity(replay):
    for record in replay['records']:
        result, calls = record['result'], record['calls']
        assert result['total_calls'] == len(calls) == len(result['traces'])
        assert all(result[k] is None for k in ['cost_usd', 'latency_s', 'input_tokens', 'output_tokens'])
        for trace, call in zip(result['traces'], calls):
            assert trace['text'] == call['text'] and trace['tier'] == call['tier']
        if record['case_id'] == 'valid_accept':
            assert result['traces'][0]['parsed_json'] == PLAN
            assert r'\\frac' in calls[1]['prompt']
        if record['case_id'] == 'same_solution_bad_json':
            assert result['verify_passed'] is None
            assert result['traces'][-1]['parsed_json'] is None
    assert replay['fixture_sha256'] == fixture_hash(fixture())


def test_offline_guards_fail_closed():
    import socket
    from src.chains.chain import _default_client_factory
    with offline_guard():
        with pytest.raises(AssertionError):
            socket.create_connection(('example.invalid', 443))
        import src.chains.chain as chain
        with pytest.raises(AssertionError):
            chain._default_client_factory('pro')
    assert callable(_default_client_factory)


def output_signature(nb):
    return [(o.output_type, o.get('text'), o.get('data', {}).get('text/plain'))
            for c in nb.cells if c.cell_type == 'code' for o in c.outputs
            if 'image/png' not in o.get('data', {})]


def test_clean_kernel_and_saved_outputs(replay, tmp_path, monkeypatch):
    output_dir = tmp_path / 'ap491-replay'
    monkeypatch.setenv('AP491_OUTPUT_DIR', str(output_dir))
    saved = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(saved)
    clean = nbformat.reads(nbformat.writes(saved), as_version=4)
    for cell in clean.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    executed = NotebookClient(clean, timeout=120, kernel_name='python3',
                              resources={'metadata': {'path': str(ROOT)}}).execute()
    assert {p.name for p in output_dir.iterdir()} == {
        'stopping_gates.png', 'fixture.json', 'replay.json', 'gates.json',
    }
    assert json.loads((output_dir / 'fixture.json').read_text()) == replay['spec']
    assert json.loads((output_dir / 'replay.json').read_text()) == replay['records']
    gates = json.loads((output_dir / 'gates.json').read_text())
    assert len(gates) == 16 and sum(row['calls'] for row in gates) == 40
    assert (output_dir / 'stopping_gates.png').read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
    assert output_signature(saved) == output_signature(executed)
    for nb in [saved, executed]:
        code = [c for c in nb.cells if c.cell_type == 'code']
        assert [c.execution_count for c in code] == [1, 2, 3]
        assert not any(o.output_type == 'error' for c in code for o in c.outputs)
        text = '\n'.join(o.get('text', '') for c in code for o in c.outputs)
        assert replay['fixture_sha256'] in text
        assert '16 runs / 40 calls' in text
        assert sum('image/png' in o.get('data', {}) for c in code for o in c.outputs) == 1
