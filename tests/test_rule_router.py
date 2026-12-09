"""Synthetic contracts for R1; no dataset, fitted model or provider calls."""
import json
import unicodedata

import numpy as np
import pytest

from src.routers.rule import RuleRouter, rule_spec


@pytest.mark.parametrize("question", [
    "Chứng minh kết quả.", "Tìm cực trị.", "Tính tích phân.", "Tính logarit.",
    "Tính xác suất.", "Tính tổ hợp.", "Tìm số phức.", "Cho hình chóp.",
])
def test_each_advanced_keyword_routes_to_pro(question):
    assert RuleRouter().explain([question]) == [
        {"rule_id": "advanced_to_pro", "tier_index": 2, "tier": "pro"}]


@pytest.mark.parametrize("command", [r"\int", r"\iint", r"\iiint", r"\oint"])
def test_latex_integral_routes_to_pro_before_generic_latex(command):
    question = command + r" x^2 dx.\n A. 1"
    assert RuleRouter().explain([question])[0]["rule_id"] == "advanced_to_pro"
    assert RuleRouter().route([question], .5) == [2]


@pytest.mark.parametrize("question", [
    "Chọn đáp án\nA. 1\nB. 2", r"Tính \frac{1}{2}.", "Tính x^2.",
])
def test_options_latex_and_power_each_route_to_flash(question):
    assert RuleRouter().explain([question]) == [
        {"rule_id": "symbolic_or_options_to_flash", "tier_index": 1, "tier": "flash"}]


def test_rule_priority_advanced_beats_options_and_short_text():
    question = "Tìm giá trị nhỏ nhất của x^2.\nA. 1\nB. 2"
    assert RuleRouter().route([question], .5) == [2]
    assert RuleRouter().explain([question])[0]["rule_id"] == "advanced_to_pro"


def test_rule_priority_symbolic_beats_short_text():
    question = r"\sqrt{4}"
    assert RuleRouter().route([question], .5) == [1]


def test_plain_short_arithmetic_routes_to_local_with_reason():
    assert RuleRouter().explain(["Tính 2 + 3."]) == [
        {"rule_id": "short_plain_to_local", "tier_index": 0, "tier": "local"}]


def test_local_word_limit_is_inclusive_and_next_word_uses_fallback():
    questions = [" ".join(["a"] * 40), " ".join(["a"] * 41)]
    decisions = RuleRouter().explain(questions)
    assert [(row["tier_index"], row["rule_id"]) for row in decisions] == [
        (0, "short_plain_to_local"), (1, "default_to_flash")]


def test_local_unicode_char_limit_is_inclusive_and_next_char_uses_fallback():
    assert RuleRouter().route(["á" * 250, "á" * 251], .5) == [0, 1]


def test_unicode_counts_use_raw_codepoints_not_graphemes():
    # Two codepoints per visually accented letter: len=250 and len=252.
    assert RuleRouter().route(["a\u0301" * 125, "a\u0301" * 126], .5) == [0, 1]


def test_advanced_phrase_matching_uses_nfc_casefold_and_whitespace():
    question = unicodedata.normalize("NFD", "TÍCH\t PHÂN")
    assert RuleRouter().route([question], .5) == [2]


def test_substring_and_inline_option_letters_do_not_invent_features():
    assert RuleRouter().route(["xác suấtx", "Tính A. 1 hay B. 2"], .5) == [0, 0]


def test_order_and_duplicate_questions_are_preserved_without_state():
    questions = ["Tính 2+3", "Tìm số phức", "Tính 2+3", "x^2"]
    before = list(questions)
    router = RuleRouter()
    assert router.route(questions, .5) == [0, 2, 0, 1]
    assert questions == before
    explanations = router.explain(questions)
    explanations[0]["tier_index"] = 2
    assert router.route(questions, .5) == [0, 2, 0, 1]


def test_threshold_is_not_a_fake_confidence_curve():
    router = RuleRouter()
    questions = ["1+1", "x^2", "Tìm số phức", "a" * 251]
    assert [router.route(questions, threshold) for threshold in [0, .5, 1]] == [
        [0, 1, 2, 1], [0, 1, 2, 1], [0, 1, 2, 1]]


@pytest.mark.parametrize("threshold", [True, np.bool_(False), -.1, 1.1, np.nan, np.inf, ".5", None])
def test_invalid_threshold_rejected_even_with_empty_questions(threshold):
    with pytest.raises(ValueError, match="threshold"):
        RuleRouter().route([], threshold)


@pytest.mark.parametrize("questions", ["question", b"question", [""], [" \t\n"], [1], [None], [True]])
def test_non_text_or_blank_questions_rejected(questions):
    with pytest.raises(ValueError, match="Questions"):
        RuleRouter().explain(questions)
    with pytest.raises(ValueError, match="Questions"):
        RuleRouter().route(questions, .5)


def test_empty_batches_are_supported():
    assert RuleRouter().route([], .5) == []
    assert RuleRouter().explain([]) == []


def test_generator_is_consumed_once_and_order_is_preserved():
    seen = []

    def questions():
        for text in ["1+1", "x^2", "Tính xác suất"]:
            seen.append(text)
            yield text

    assert RuleRouter().route(questions(), .5) == [0, 1, 2]
    assert seen == ["1+1", "x^2", "Tính xác suất"]


def test_no_fake_probabilities_or_fitting():
    router = RuleRouter()
    with pytest.raises(NotImplementedError, match="probabilities"):
        router.predict_proba(["1+1"])
    with pytest.raises(NotImplementedError, match="fitting"):
        router.fit([])


def test_spec_is_fresh_json_and_documents_rule_order_limits_and_no_probabilities():
    spec = rule_spec()
    assert json.loads(json.dumps(spec, ensure_ascii=False, allow_nan=False)) == spec
    assert spec["rule_version"] == "r1-fixed-question-rules-v1"
    assert spec["question_text_only"] is True and spec["fitted"] is False
    assert spec["correctness_probabilities"] is None
    assert spec["threshold_policy"] == "validated_but_dispatch_is_threshold_independent"
    assert [rule["rule_id"] for rule in spec["rules"]] == [
        "advanced_to_pro", "symbolic_or_options_to_flash", "short_plain_to_local", "default_to_flash"]
    assert spec["rules"][2]["maximum_inclusive"] == {"whitespace_units": 40, "unicode_chars": 250}
    spec["rules"][0]["any_true"].clear()
    spec["rules"][2]["maximum_inclusive"]["unicode_chars"] = 1
    fresh = rule_spec()
    assert len(fresh["rules"][0]["any_true"]) == 8
    assert fresh["rules"][2]["maximum_inclusive"]["unicode_chars"] == 250
