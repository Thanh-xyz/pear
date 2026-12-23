"""Offline regression entry point required by the AP552 acceptance command.

Checks the existing four-score JSON interface only; does not implement or
claim completion of AP052 parser hardening, or evaluate real Tutor quality.
"""
import json

import pytest

from eval.chain_eval import RUBRIC_CRITERIA, parse_llm_judge_response


@pytest.mark.parametrize("score", [1, 2, 3, 4, 5])
def test_existing_json_score_scale(score):
    scores = dict.fromkeys(RUBRIC_CRITERIA, score)
    parsed = parse_llm_judge_response(json.dumps({**scores, "rationale": "Kiểm offline"}))
    assert parsed["scores"] == scores
    assert {name: parsed[name] for name in RUBRIC_CRITERIA} == scores
    assert parsed["rationale"] == "Kiểm offline"


@pytest.mark.parametrize("criterion", RUBRIC_CRITERIA)
@pytest.mark.parametrize("invalid", [True, 0, 6, 2.5, "3", None])
def test_existing_json_rejects_invalid_score(criterion, invalid):
    scores = dict.fromkeys(RUBRIC_CRITERIA, 3)
    scores[criterion] = invalid
    with pytest.raises(ValueError, match=criterion):
        parse_llm_judge_response(json.dumps(scores))


@pytest.mark.parametrize("criterion", RUBRIC_CRITERIA)
def test_existing_json_requires_each_criterion(criterion):
    scores = dict.fromkeys(RUBRIC_CRITERIA, 3)
    del scores[criterion]
    with pytest.raises(ValueError, match=criterion):
        parse_llm_judge_response(json.dumps(scores))
