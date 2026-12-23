"""Semantic regression of saved AP522 output; no selection logic is duplicated."""
from copy import deepcopy
from pathlib import Path

import nbformat
import pandas as pd
import pytest

from examples.self_consistency_selection_optimism_offline import run_example


NOTEBOOK = Path(__file__).resolve().parents[1] / 'notebooks/self_consistency_selection_optimism_offline.ipynb'
MIME = 'application/vnd.ap573.self-consistency+json'


@pytest.fixture(scope='module')
def expected():
    return run_example()


def semantic_payload(nb):
    code = [cell for cell in nb.cells if cell.cell_type == 'code']
    assert code and all(cell.execution_count is not None for cell in code)
    assert [cell.execution_count for cell in code] == list(range(1, len(code) + 1))
    outputs = [output for cell in code for output in cell.outputs]
    assert not any(output.output_type == 'error' for output in outputs)
    payloads = [output.data[MIME] for output in outputs if MIME in output.get('data', {})]
    assert len(payloads) == 1, 'exactly one saved semantic payload required'
    assert any('image/png' in output.get('data', {}) for output in outputs)
    return payloads[0]


def validate_saved_output(nb, expected):
    """Validate an in-memory notebook, including mutation controls below."""
    saved = semantic_payload(nb)
    for key in ('seed', 'data_kind', 'fixture_sha256', 'lock', 'lock_sha256', 'observed_gap'):
        assert saved[key] == expected[key], key
    assert saved['review_status'] == ['not_reviewed']
    assert saved['cost_usd'] is None  # unknown, not a free synthetic dollar estimate
    for key in ('summary', 'comparison'):
        pd.testing.assert_frame_equal(
            pd.DataFrame(saved[key]).sort_index(axis=1), expected[key].sort_index(axis=1), check_dtype=False,
            check_exact=True, obj=f'saved {key}')

    summary = pd.DataFrame(saved['summary'])
    for row in summary.itertuples():
        assert row.n_questions == row.n_groups
        assert row.accuracy == row.n_correct / row.n_questions
        assert row.acceptance_coverage == row.n_consensus_accepted / row.n_questions
        assert row.calls_per_question == row.calls_total / row.n_questions
    # Final correctness includes fallback; coverage counts consensus only.
    assert (summary.accuracy != summary.acceptance_coverage).any()
    confirmation = summary.loc[summary.panel == 'confirmation']
    selection = summary.loc[summary.panel == 'selection']
    winner = saved['lock']['selected_policy_id']
    baseline = expected['summary'].loc[expected['summary'].fixed_baseline, 'policy_id'].unique().tolist()
    assert set(confirmation.policy_id) == {winner, *baseline}
    assert confirmation.policy_id.is_unique
    assert len(confirmation) < len(selection), 'confirmation must not re-sweep candidates'
    assert selection.n_questions.unique().tolist() == [12]
    assert confirmation.n_questions.unique().tolist() == [240]
    assert confirmation.loc[confirmation.selected_on_selection, 'policy_id'].tolist() == [winner]


def test_saved_outputs_match_current_harness(expected):
    validate_saved_output(nbformat.read(NOTEBOOK, as_version=4), expected)


def test_notebook_uses_shared_harness_and_keeps_limits():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    source = '\n'.join(cell.source for cell in nb.cells)
    assert 'from examples.self_consistency_selection_optimism_offline import run_example, plot_comparison' in source
    assert 'result = run_example()' in source
    for forbidden in ('def select_policy', 'def replay_panel', 'def summarize'):
        assert forbidden not in source
    for required in ('synthetic', 'not_reviewed', 'Cost unknown', 'never a second sweep',
                     'all panel questions', 'real validation table', 'remain open'):
        assert required in source
    link = NOTEBOOK.parent / '../examples/self_consistency_selection_optimism_README.md'
    assert link.resolve().is_file()


@pytest.mark.parametrize('mutation', [
    'fixture_hash', 'lock_hash', 'winner', 'baseline', 'selection_denominator',
    'confirmation_denominator', 'confirmation_result', 'calls', 'latency',
    'coverage_as_accuracy', 'confirmation_sweep', 'review_status', 'cost',
])
def test_validator_rejects_corrupted_saved_output(expected, mutation):
    nb = deepcopy(nbformat.read(NOTEBOOK, as_version=4))
    saved = semantic_payload(nb)
    selection = next(row for row in saved['summary'] if row['panel'] == 'selection')
    confirmation = next(row for row in saved['summary'] if row['panel'] == 'confirmation')
    if mutation == 'fixture_hash':
        saved['fixture_sha256'] = '0' * 64
    elif mutation == 'lock_hash':
        saved['lock_sha256'] = '0' * 64
    elif mutation == 'winner':
        saved['lock']['selected_policy_id'] = 'wrong-policy'
    elif mutation == 'baseline':
        saved['lock']['baseline']['min_votes'] += 1
    elif mutation == 'selection_denominator':
        selection['n_questions'] += 1
    elif mutation == 'confirmation_denominator':
        confirmation['n_questions'] += 1
    elif mutation == 'confirmation_result':
        saved['comparison'][1]['accuracy'] = -1.0
    elif mutation == 'calls':
        confirmation['calls_total'] += 1
    elif mutation == 'latency':
        confirmation['serial_latency_mean_s'] += 1.0
    elif mutation == 'coverage_as_accuracy':
        row = next(row for row in saved['summary'] if row['accuracy'] != row['acceptance_coverage'])
        row['accuracy'] = row['acceptance_coverage']
    elif mutation == 'confirmation_sweep':
        extra = deepcopy(selection)
        extra['panel'] = 'confirmation'
        saved['summary'].append(extra)
    elif mutation == 'review_status':
        saved['review_status'] = ['reviewed']
    elif mutation == 'cost':
        saved['cost_usd'] = 0.0
    with pytest.raises(AssertionError):
        validate_saved_output(nb, expected)
