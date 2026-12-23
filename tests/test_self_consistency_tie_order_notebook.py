"""AP438: semantic checks of actual saved Run All tables and witness controls."""
import hashlib
import json
from pathlib import Path

import nbformat
import pandas as pd
import pytest

from examples.self_consistency_tie_order_offline import run_example

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/self_consistency_tie_order_offline.ipynb'


def saved_payload():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    code = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in code] == list(range(1, len(code) + 1))
    outputs = [o for c in code for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert any('image/png' in o.get('data', {}) for o in outputs)
    assert any('text/html' in o.get('data', {}) for o in outputs)
    text = ''.join(o.get('text', '') for o in outputs)
    line = next(line for line in text.splitlines() if line.startswith('AP438_RESULT_JSON='))
    return nb, json.loads(line.split('=', 1)[1])


def test_saved_table_and_traces_match_current_harness():
    _, payload = saved_payload()
    expected = run_example()
    assert payload['provenance']['fixture_sha256'] == expected['input_sha256']
    for field, path in [('harness_sha256', 'examples/self_consistency_tie_order_offline.py'),
                        ('cascade_sha256', 'src/routers/cascade.py')]:
        assert payload['provenance'][field] == hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
    rows = payload['rows']
    expected_rows = json.loads(expected['table'].to_json(orient='records'))
    for actual, reference in zip(rows, expected_rows, strict=True):
        assert {key: actual[key] for key in reference} == reference
        assert actual['review_status'] == 'not_reviewed'
        assert actual['usage'] is None
        assert all(actual[key] is None for key in ('correctness', 'cost_usd', 'latency_s'))
    assert payload['traces'] == expected['traces']


@pytest.mark.parametrize('scenario,n,answers,escalated,calls', [
    ('unique_majority_k3', 3, 1, 0, 3),
    ('unique_majority_k4', 4, 1, 0, 4),
    ('threshold_tie_k4', 6, 2, 0, 4),
    ('below_threshold_k3', 6, 1, 6, 6),
])
def test_summary_semantics(scenario, n, answers, escalated, calls):
    _, payload = saved_payload()
    summaries = {r['scenario']: r for r in payload['summary']}
    assert len(summaries) == 4
    row = summaries[scenario]
    assert row == dict(scenario=scenario, distinct_orders=n, distinct_answers=answers,
                       escalated_orders=escalated, tier_transitions_total=escalated,
                       calls_count_min=calls, calls_count_max=calls, calls_count_total=n*calls)
    orders = [r for r in payload['rows'] if r['scenario'] == scenario]
    assert len({tuple(r['order']) for r in orders}) == n
    if scenario == 'threshold_tie_k4':
        assert pd.Series([r['answer'] for r in orders]).value_counts().to_dict() == {'11': 3, '22': 3}


def test_filters_execute_and_link_every_row_to_trace():
    nb, payload = saved_payload()
    # Exercise the actual notebook filter source, without rerunning plotting or inference.
    source = next(c.source for c in nb.cells if c.cell_type == 'code' and c.source.startswith('def inspect_orders'))
    namespace = {'table': pd.DataFrame(payload['rows']), 'pd': pd,
                 'traces': {r['row_id']: r['result'] for r in payload['traces']},
                 'summary': pd.DataFrame(payload['summary']).set_index('scenario'),
                 'display': lambda *args: None}
    exec(compile(source, str(NOTEBOOK), 'exec'), namespace)
    inspect = namespace['inspect_orders']
    for row in payload['rows']:
        witnesses, trace = inspect(row['scenario'], row['row_id'])
        assert witnesses.row_id.tolist() == [row['row_id']]
        assert len(trace) == row['calls_count']
        assert trace.response.tolist()[:row['k']] == row['order']
        assert set(trace.row_id) == {row['row_id']}
    with pytest.raises(ValueError):
        inspect('unknown')
    with pytest.raises(ValueError):
        inspect('unique_majority_k3', 'threshold_tie_k4:0')


def test_documented_limits_and_import_only_policy():
    nb, payload = saved_payload()
    prose = '\n'.join(c.source for c in nb.cells if c.cell_type == 'markdown')
    code = '\n'.join(c.source for c in nb.cells if c.cell_type == 'code')
    for warning in ('Synthetic', 'NOT correctness', 'not_reviewed', 'no RNG', 'null/unknown',
                    'not independent', 'real-data/API acceptance remains pending'):
        assert warning in prose
    assert 'harness.run_example()' in code
    assert 'def majority_consensus' not in code and 'def run_self_consistency_cascade' not in code
    assert payload['provenance']['seed'] is None
    assert payload['provenance']['usage'] is None
    assert code.count('set_ylim(0,') == 2
