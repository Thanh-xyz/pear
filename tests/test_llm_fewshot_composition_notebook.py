"""Run All is guarded and verified against the independent AP641 oracle."""
from test_llm_fewshot_composition_output_regression import (
    presentation, _check_html, _check_artists,
)


def test_clean_kernel_run_all_matches_independent_oracle(presentation):
    _check_html(presentation['html'])
    _check_artists(presentation['figures'])
