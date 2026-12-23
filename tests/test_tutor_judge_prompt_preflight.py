"""Builder-only input boundary tests; no inference or response parsing."""
from unittest.mock import Mock

import pytest

from eval import chain_eval
from src import llm_client


class Hostile:
    def __eq__(self, other):
        raise AssertionError("unexpected equality")

    def __bool__(self):
        raise AssertionError("unexpected truthiness")

    def __str__(self):
        raise AssertionError("unexpected text coercion")

    def __repr__(self):
        raise AssertionError("unexpected repr coercion")


@pytest.mark.parametrize("value", [[], {}, True, False, 0, 1, 1.5, None, Hostile()],
                         ids=["list", "dict", "true", "false", "zero", "int", "float", "none", "hostile"])
def test_non_string_mode_is_rejected_before_membership(value):
    with pytest.raises(ValueError, match="mode.*string"):
        chain_eval.build_llm_judge_prompt("Đề bài", "Lời giải", mode=value)


@pytest.mark.parametrize("value", ["", "other", "HINT", " full "])
def test_mode_domain_is_unchanged(value):
    with pytest.raises(ValueError, match="mode"):
        chain_eval.build_llm_judge_prompt("Đề bài", "Lời giải", mode=value)


@pytest.mark.parametrize("value", [True, False, 0, 1, 1.5, [], {}, Hostile()],
                         ids=["true", "false", "zero", "int", "float", "list", "dict", "hostile"])
def test_gold_type_is_checked_without_object_hooks(value):
    with pytest.raises(ValueError, match="gold_answer.*string or None"):
        chain_eval.build_llm_judge_prompt("Đề bài", "Lời giải", gold_answer=value)


@pytest.mark.parametrize("field", ["question", "response"])
@pytest.mark.parametrize("value", [None, "", " \n ", 0, [], Hostile()],
                         ids=["none", "empty", "whitespace", "zero", "list", "hostile"])
def test_question_response_validation_is_preserved(field, value):
    kwargs = {"question": "Đề bài", "response": "Lời giải", field: value}
    with pytest.raises(ValueError, match=field + ".*non-empty string"):
        chain_eval.build_llm_judge_prompt(**kwargs)


@pytest.mark.parametrize("mode", ["hint", "full"])
@pytest.mark.parametrize("gold", [None, "", "0", "Tiếng Việt {giữ nguyên}", r"  \frac{1}{2} + {x}  \n"],
                         ids=["none", "empty", "zero", "vietnamese-braces", "latex-whitespace"])
def test_valid_prompt_contract(mode, gold):
    prompt = chain_eval.build_llm_judge_prompt("Đề {x}", r"Lời giải \(x\)", mode=mode, gold_answer=gold)
    without_gold = chain_eval.build_llm_judge_prompt("Đề {x}", r"Lời giải \(x\)", mode=mode)
    prefix = "\nĐáp án tham khảo (chỉ dùng để đối chiếu correctness): "
    if gold is None or gold == "":
        assert prompt == without_gold
        assert "Đáp án tham khảo" not in prompt
    else:
        block = prefix + gold + "\n"
        assert block in prompt
        assert prompt.replace(block, "", 1) == without_gold
    assert "thang số nguyên từ 1 đến 5" in prompt
    for criterion in ("correctness", "clarity", "pedagogy", "natural_vi"):
        assert f"- {criterion}:" in prompt
    assert "Đề bài:\nĐề {x}\n" in prompt
    assert r"Lời giải \(x\)" in prompt
    if mode == "hint":
        assert "KHÔNG được làm lộ đáp án cuối cùng" in prompt
        assert "phải trừ điểm pedagogy" in prompt
    else:
        assert "giải thích đầy đủ, rõ ràng và đi đến đáp án chính xác" in prompt


def test_builder_never_calls_client_or_response_parser(monkeypatch):
    parser = Mock(side_effect=AssertionError("response parser called"))
    client = Mock(side_effect=AssertionError("client called"))
    monkeypatch.setattr(chain_eval, "parse_llm_judge_response", parser)
    # Replace every public callable entry point in the client module, without
    # instantiating a client or reading configuration/credentials.
    for name, value in vars(llm_client).copy().items():
        if not name.startswith("_") and callable(value):
            monkeypatch.setattr(llm_client, name, client)
    assert chain_eval.build_llm_judge_prompt("Đề", "Đáp", mode="hint", gold_answer="0")
    with pytest.raises(ValueError, match="gold_answer"):
        chain_eval.build_llm_judge_prompt("Đề", "Đáp", gold_answer=Hostile())
    parser.assert_not_called()
    client.assert_not_called()
