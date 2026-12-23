"""Offline contract for the R5 difficulty router."""
import json
import sys
from types import SimpleNamespace
from unittest.mock import Mock, call

import numpy as np
import pytest

from src.routers.llm_router import (
    FEW_SHOT_EXAMPLES,
    LLMRouter,
    build_difficulty_prompt,
    difficulty_to_proba,
    difficulty_to_tier,
    parse_difficulty_json,
)


def _factory(*responses):
    factory = Mock()
    factory.return_value.generate.side_effect = responses
    return factory


def test_prompt_has_six_balanced_train_examples_and_preserves_latex():
    question = r"Giải phương trình $\frac{2x+1}{3} = 5$."
    prompt = build_difficulty_prompt(question)
    assert isinstance(FEW_SHOT_EXAMPLES, tuple)
    assert len({example["id"] for example in FEW_SHOT_EXAMPLES}) == 6
    assert prompt.endswith(question)
    assert '{"difficulty": 1-5, "reason": "..."}' in prompt
    ratings = [json.loads(line) for line in prompt.splitlines() if line.startswith("{")]
    assert sorted(rating["difficulty"] for rating in ratings) == [1, 2, 3, 3, 4, 5]
    for example, rating in zip(FEW_SHOT_EXAMPLES, ratings, strict=True):
        assert example["question"] in prompt and example["id"] not in prompt
        assert rating == {"difficulty": example["difficulty"], "reason": example["reason"]}
        assert rating["reason"].strip()


@pytest.mark.parametrize("text, expected", [
    ('{"difficulty": 1, "reason": "Dễ"}', (1, "Dễ")),
    ('```json\n{"difficulty": 3, "reason": "Vừa"}\n```', (3, "Vừa")),
    ('Kết quả: {"reason": "Có {ẩn}", "difficulty": 5}. Hết.', (5, "Có {ẩn}")),
    (r'Với $\frac{a}{b}$, kết quả: {"difficulty": 2}', (2, None)),
    ('{"difficulty": 4}', (4, None)),
])
def test_parse_json_with_optional_prose_or_fences(text, expected):
    assert parse_difficulty_json(text) == expected


@pytest.mark.parametrize("invalid", [0, 6, -1, True, False, 2.5, 3.0, "3", None])
def test_parse_requires_integer_difficulty_in_range(invalid):
    assert parse_difficulty_json(json.dumps({"difficulty": invalid})) == (None, None)
    assert difficulty_to_tier(invalid) == 2
    assert difficulty_to_proba(invalid) == (0.0, 0.0, 1.0)


@pytest.mark.parametrize("text", [None, "", "rác", "{}", '{"difficulty": 2', '[{"difficulty": 2}]'])
def test_parse_fails_closed_on_missing_or_malformed_json(text):
    assert parse_difficulty_json(text) == (None, None)


@pytest.mark.parametrize("difficulty, tier", [(1, 0), (2, 0), (3, 1), (4, 2), (5, 2), (None, 2)])
def test_direct_mapping_agrees_with_threshold(difficulty, tier):
    scores = difficulty_to_proba(difficulty)
    assert len(scores) == 3 and all(0 <= score <= 1 for score in scores)
    assert difficulty_to_tier(difficulty) == tier
    assert next(index for index, score in enumerate(scores) if score >= 0.5) == tier
    if difficulty is None:
        assert scores == (0.0, 0.0, 1.0)


@pytest.mark.parametrize("tier", ["flash", "local", "pro"])
def test_route_once_per_question_and_distinguish_error_types(tier):
    replies = [{"text": json.dumps({"difficulty": level})} for level in range(1, 6)]
    factory = _factory(*replies, {"text": "không rõ"}, TimeoutError("private detail"), replies[0])
    router = LLMRouter(router_tier=tier, client_factory=factory, examples=())
    questions = [f"Tính {number}+1" for number in range(8)]
    assert router.route(iter(questions), threshold=0.5) == [0, 0, 1, 2, 2, 2, 2, 0]
    assert factory.call_args_list == [call(tier)] * len(questions)
    assert factory.return_value.generate.call_args_list == [
        call(build_difficulty_prompt(question, examples=())) for question in questions
    ]
    assert all(entry["router_tier"] == tier for entry in router.telemetry)
    malformed, failed = router.telemetry[5:7]
    assert malformed["parse_error"] and malformed["error"] is None
    assert failed["error"] == "TimeoutError" and not failed["parse_error"]
    assert failed["difficulty"] is None and failed["latency_s"] is None
    summary = router.telemetry_summary()
    assert summary["n_calls"] == 8
    assert summary["n_parse_errors"] == summary["n_client_errors"] == 1
    assert summary["difficulty_counts"] == {1: 2, 2: 1, 3: 1, 4: 1, 5: 1}


def test_factory_failure_and_client_error_with_partial_text_fall_back_to_pro():
    client = Mock()
    client.generate.return_value = {
        "text": '{"difficulty": 1}', "error": "private detail", "latency_s": 0.4,
    }
    factory = Mock(side_effect=[RuntimeError("private detail"), client])
    router = LLMRouter(client_factory=factory)
    scores = router.predict_proba(["A", "B"])
    assert scores.dtype.kind == "f"
    np.testing.assert_array_equal(scores, [[0, 0, 1], [0, 0, 1]])
    assert "private detail" not in str(router.telemetry)
    summary = router.telemetry_summary()
    assert summary["n_client_errors"] == 2 and summary["n_parse_errors"] == 0
    assert summary["mean_router_latency_s"] == 0.4
    assert summary["total_router_cost_usd"] is None and summary["unknown_cost_calls"] == 2


def test_default_factory_resolves_client_only_when_needed(monkeypatch):
    factory = _factory({"text": '{"difficulty": 3}'})
    monkeypatch.setitem(sys.modules, "src.llm_client", SimpleNamespace(get_client=factory))
    router = LLMRouter()
    assert router.predict_proba([]).shape == (0, 3)
    assert router.telemetry == []
    factory.assert_not_called()
    assert router.route(["Đề bài"], threshold=0.5) == [1]
    factory.assert_called_once_with("flash")


def test_invalid_inputs_do_not_dispatch():
    factory = _factory()
    with pytest.raises(ValueError, match="router_tier"):
        LLMRouter(router_tier="reference", client_factory=factory)
    router = LLMRouter(client_factory=factory)
    for questions in ("single", ["valid", " "], [None]):
        with pytest.raises(ValueError, match="Questions"):
            router.predict_proba(questions)
    factory.assert_not_called()
    assert router.telemetry == []


def test_telemetry_accumulates_overhead_even_on_parse_error_then_resets():
    response = SimpleNamespace(
        text='{"difficulty": 2, "reason": "Dễ"}', input_tokens=31, output_tokens=8,
        thinking_tokens=2, cost_usd=0.01, latency_s=0.2,
    )
    factory = _factory(response, {"text": "invalid", "cost_usd": 0.03, "latency_s": 0.6})
    router = LLMRouter(client_factory=factory)
    router.predict_proba(["A"])
    router.predict_proba(["B"])
    assert router.telemetry[0] == {
        "router_tier": "flash", "difficulty": 2, "reason": "Dễ", "parse_error": False,
        "input_tokens": 31, "output_tokens": 8, "thinking_tokens": 2,
        "cost_usd": 0.01, "latency_s": 0.2, "error": None,
    }
    summary = router.telemetry_summary()
    assert summary["n_calls"] == 2 and summary["n_parse_errors"] == 1
    assert summary["unknown_cost_calls"] == 0
    assert summary["total_router_cost_usd"] == summary["known_router_cost_usd"] == pytest.approx(0.04)
    assert summary["mean_router_latency_s"] == pytest.approx(0.4)
    assert summary["p50_router_latency_s"] == pytest.approx(0.4)
    assert summary["p95_router_latency_s"] == pytest.approx(0.58)
    router.reset_telemetry()
    assert router.telemetry == []
    summary = router.telemetry_summary()
    assert summary["n_calls"] == 0 and summary["difficulty_counts"] == {}
    assert summary["mean_router_latency_s"] is summary["p50_router_latency_s"] is None
    assert summary["p95_router_latency_s"] is summary["total_router_cost_usd"] is None


@pytest.mark.parametrize("overrides, expected_tokens", [
    ({"cost_usd": None}, (24, 7, 3)),
    ({"extra": {"usage_missing": True}}, (None, None, None)),
    ({"extra": {"prior_attempt_usage_unknown": True}}, (24, 7, 3)),
])
def test_unknown_cost_preserves_partial_spend_and_observed_latency(overrides, expected_tokens):
    response = {
        "text": '{"difficulty": 2}', "input_tokens": 24, "output_tokens": 7,
        "thinking_tokens": 3, "cost_usd": 0.0, "latency_s": 0.25, **overrides,
    }
    factory = _factory(response, {"text": '{"difficulty": 3}', "cost_usd": 0.02})
    router = LLMRouter(client_factory=factory)
    assert router.route(["A", "B"], threshold=0.5) == [0, 1]
    unknown, known = router.telemetry
    assert unknown["cost_usd"] is None and unknown["latency_s"] == 0.25
    assert tuple(unknown[key] for key in ("input_tokens", "output_tokens", "thinking_tokens")) == expected_tokens
    assert known["latency_s"] is known["input_tokens"] is None
    summary = router.telemetry_summary()
    assert summary["total_router_cost_usd"] is None
    assert summary["known_router_cost_usd"] == pytest.approx(0.02)
    assert summary["unknown_cost_calls"] == 1
    assert summary["mean_router_latency_s"] == 0.25


def test_measured_zero_cost_latency_and_tokens_remain_known():
    factory = _factory({
        "text": '{"difficulty": 1}', "cost_usd": 0.0, "latency_s": 0.0, "thinking_tokens": 0,
    })
    router = LLMRouter(router_tier="local", client_factory=factory)
    router.predict_proba(["1+1"])
    assert router.telemetry[0]["thinking_tokens"] == 0
    summary = router.telemetry_summary()
    assert summary["total_router_cost_usd"] == summary["known_router_cost_usd"] == 0.0
    assert summary["mean_router_latency_s"] == 0.0 and summary["unknown_cost_calls"] == 0


def test_qa_regressions_zero_threshold_fallback_strict_json_and_bad_extra():
    # R-F01: client error and malformed JSON must route to Pro (2) even at threshold=0.0
    factory = _factory(RuntimeError("timeout"), {"text": "not json"})
    router = LLMRouter(client_factory=factory)
    assert router.route(["Q1", "Q2"], threshold=0.0) == [2, 2]

    # R-F02: reject array-wrapped, concatenated, or trailing-brace JSON
    for malformed in (
        '[null, {"difficulty": 1}]',
        '{"difficulty": 1}{"difficulty": 5}',
        '{"difficulty": 1}}',
    ):
        assert parse_difficulty_json(malformed) == (None, None)

    # R-F03: non-dict response.extra must not raise AttributeError
    bad_extra_router = LLMRouter(client_factory=_factory({"error": "upstream", "extra": "bad"}))
    assert bad_extra_router.route(["Q3"], threshold=0.5) == [2]
    assert len(bad_extra_router.telemetry) == 1
    assert bad_extra_router.telemetry[0]["error"] == "client_error"


AMBIGUOUS_JSON = [
    '{"difficulty": 1, "difficulty": 5}',
    '{"difficulty": 5, "difficulty": 1}',
    '{"difficulty": 1, "reason": "a", "reason": "b"}',
    '{"difficulty": 1, "extra": {"x": 1, "x": 2}}',
    '{"difficulty": 1, "difficu\\u006cty": 5}',
    '{"difficulty": 1}{"difficulty": 5}',
    '{} puis {"difficulty": 1}',
    '```json\n{"difficulty": 1}\n```\n```json\n{"difficulty": 5}\n```',
    '```json\n{"difficulty": 5}\n```\n```json\n{"difficulty": 1}\n```',
    '{"difficulty": 5}\n```json\n{"difficulty": 1}\n```',
    '```json\n{"difficulty": 1}\n```\n{"difficulty": 5}',
    '{}\n```json\n{"difficulty": 1}\n```',
    '```json\n{"difficulty": 1}\n```\n{}',
    '```json\n{"difficulty": 1}{"difficulty": 5}\n```',
    '```json\n{"difficulty": 1}\n```\n```text\nother\n```',
    '```json\n{"difficulty": 1}\n```\n```',
    *[
        '{"difficulty": 1, "extra": ' + value + '}'
        for value in ("NaN", "Infinity", "-Infinity")
    ],
    *['{"difficulty": ' + value + '}' for value in ("NaN", "Infinity", "-Infinity")],
]


@pytest.mark.parametrize("text", AMBIGUOUS_JSON)
@pytest.mark.parametrize("fenced", [False, True])
def test_ambiguous_json_fails_closed_and_preserves_known_telemetry(text, fenced):
    if fenced:
        text = f"```json\n{text}\n```"
    assert parse_difficulty_json(text) == (None, None)
    factory = _factory({
        "text": text, "input_tokens": 31, "output_tokens": 8,
        "thinking_tokens": 2, "cost_usd": 0.03, "latency_s": 0.6,
    })
    router = LLMRouter(client_factory=factory, examples=())
    assert router.route(["Đề bài"], threshold=0.0) == [2]
    factory.return_value.generate.assert_called_once()
    assert router.telemetry == [{
        "router_tier": "flash", "difficulty": None, "reason": None,
        "parse_error": True, "input_tokens": 31, "output_tokens": 8,
        "thinking_tokens": 2, "cost_usd": 0.03, "latency_s": 0.6, "error": None,
    }]
    summary = router.telemetry_summary()
    assert summary["n_calls"] == summary["n_parse_errors"] == 1
    assert summary["n_client_errors"] == summary["unknown_cost_calls"] == 0
    assert summary["total_router_cost_usd"] == summary["known_router_cost_usd"] == pytest.approx(0.03)
    assert summary["mean_router_latency_s"] == pytest.approx(0.6)
    assert summary["difficulty_counts"] == {}


@pytest.mark.parametrize("text", [
    'Kết quả: ```JSON\n{"difficulty": 2, "reason": "Có {ẩn} và [x]"}\n``` Hết.',
    '```\n{"difficulty": 2, "reason": "Có {ẩn} và [x]"}\n```',
    '{"difficulty": 2, "reason": "Có {ẩn} và [x]"}',
    r'Với $\frac{a}{b}$: ```json' + '\n{"difficulty": 2, "reason": "Có {ẩn} và [x]"}\n```',
])
def test_single_json_keeps_prose_fences_and_string_braces(text):
    assert parse_difficulty_json(text) == (2, "Có {ẩn} và [x]")
