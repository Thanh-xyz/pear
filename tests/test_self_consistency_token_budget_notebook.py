"""Check rendered numeric output, fresh-kernel replay, and saved evidence."""
import hashlib
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

from examples.self_consistency_token_budget_offline import run_example, replay

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/self_consistency_token_budget_offline.ipynb'


@pytest.fixture(scope='module', params=['saved', 'fresh'])
def notebook(request):
    book = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(book)
    if request.param == 'fresh':
        for cell in book.cells:
            if cell.cell_type == 'code':
                cell.outputs = []
                cell.execution_count = None
        NotebookClient(book, timeout=120, kernel_name='python3',
                       resources={'metadata': {'path': str(ROOT / 'notebooks')}}).execute()
    return book


@pytest.fixture(scope='module')
def output(notebook):
    payloads = [out['data']['application/json'] for cell in notebook.cells
                for out in cell.get('outputs', []) if 'application/json' in out.get('data', {})]
    assert len(payloads) == 1
    return payloads[0]


def test_actual_outputs_match_public_example(output):
    expected = run_example()
    assert output['rows'] == expected['rows']
    assert output['summaries'] == expected['summaries']
    assert output['provenance']['fixture_sha256'] == expected['input_sha256']
    assert len(output['rows']) == 12
    assert len(output['ledger']) == 30
    assert output['provenance']['review_status'] == 'not_reviewed'
    assert output['provenance']['network_block_verified'] is True
    for key in ['real_latency_s', 'real_cost_usd', 'provider_price_usd_per_million']:
        assert output['provenance'][key] is None


def test_rendered_ledger_is_exact_observed_prefix(output):
    for row in output['rows']:
        entries = [entry for entry in output['ledger'] if all(
            entry[key] == row[key] for key in ['question_id', 'schedule', 'mode'])]
        assert len(entries) == row['calls']
        assert [{k: v for k, v in entry.items() if k not in ['question_id', 'schedule', 'mode']}
                for entry in entries] == row['ledger']
        assert sum(entry['output_tokens'] for entry in entries) == row['output_tokens']


def test_edges_keep_null_and_no_suffix(output):
    tapes = output['witness_tapes']
    assert output['witness_sha256'] == hashlib.sha256(json.dumps(
        tapes, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
    for name, tape in tapes.items():
        def observed_prefix():
            yield from tape[:2]
            pytest.fail('replay inspected unobserved suffix')
        assert output['witnesses'][name] == replay(observed_prefix(), token_budget=30, price=2)
    over = output['witnesses']['overshoot']
    assert (over['calls'], over['output_tokens'], over['overshoot_tokens']) == (2, 35, 5)
    unknown = output['witnesses']['unknown_usage']
    assert unknown['stop_reason'] == 'unknown_usage'
    assert unknown['output_tokens'] is unknown['assumed_output_cost_usd'] is None
    assert unknown['known_output_tokens'] == 10


def test_executed_tables_and_figure_present(notebook):
    code = [cell for cell in notebook.cells if cell.cell_type == 'code']
    assert [cell.execution_count for cell in code] == list(range(1, len(code) + 1))
    outputs = [out for cell in code for out in cell.outputs]
    assert not any(out.output_type == 'error' for out in outputs)
    assert sum('image/png' in out.get('data', {}) for out in outputs) == 1
    assert sum('text/html' in out.get('data', {}) for out in outputs) >= 6
