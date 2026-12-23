"""AP366: runtime input contract and ownership, entirely fake-client/offline."""
import json
from unittest.mock import Mock

import pytest

from src.routers.llm_router import LLMRouter, build_difficulty_prompt


def example():
    return {
        "question": r"  Tính $\frac{x}{2}$ với {question} và {reason}.  ",
        "difficulty": 3,
        "reason": r"  Giữ $\alpha$, {question}, {difficulty}.  ",
        "gold": "DO_NOT_RENDER_GOLD",
        "answer": "DO_NOT_RENDER_ANSWER",
        "solution": "DO_NOT_RENDER_SOLUTION",
    }


def test_router_owns_rendered_snapshot_after_caller_mutations():
    original = example()
    examples = [original]
    query = r"  Đề $\sqrt{x}$ {question} {reason} {difficulty}  "
    expected = build_difficulty_prompt(query, examples=examples)
    factory = Mock()
    factory.return_value.generate.return_value = {"text": '{"difficulty": 3}'}
    router = LLMRouter(examples=examples, client_factory=factory)
    assert set(router.examples[0]) == {"question", "difficulty", "reason"}
    assert router.examples[0] is not original
    original.update(question="changed", difficulty=5, reason="changed")
    examples.clear()
    examples.append(example())
    examples[0]["question"] = "replacement"
    assert router.route([query, query], threshold=0.5) == [1, 1]
    assert [c.args[0] for c in factory.return_value.generate.call_args_list] == [expected, expected]
    with pytest.raises(TypeError):
        router.examples[0]["reason"] = "cannot mutate owned snapshot"


@pytest.mark.parametrize("field,value", [
    (field, value)
    for field in ("question", "reason")
    for value in (None, "", " \n\t", 3, True, [], {})
] + [("difficulty", value) for value in (None, True, False, 0, 6, -1, 3.0, "3", [], {})])
def test_invalid_rendered_fields_fail_before_dispatch(field, value):
    invalid = example()
    invalid[field] = value
    assert_invalid_examples([invalid])


def assert_invalid_examples(examples):
    factory = Mock()
    with pytest.raises(ValueError):
        LLMRouter(examples=examples, client_factory=factory)
    with pytest.raises(ValueError):
        build_difficulty_prompt("query", examples=examples)
    factory.assert_not_called()
    factory.return_value.generate.assert_not_called()


@pytest.mark.parametrize("field", ["question", "difficulty", "reason"])
def test_missing_rendered_field_is_value_error(field):
    invalid = example()
    del invalid[field]
    assert_invalid_examples([invalid])


@pytest.mark.parametrize("examples", [None, 3, True, "text", {}, [None], [[]], ["text"], [example(), None]])
def test_malformed_examples_fail_before_dispatch(examples):
    # An empty mapping is iterable with no elements: a valid zero-shot iterable.
    if examples == {}:
        return
    assert_invalid_examples(examples)


@pytest.mark.parametrize("query", [None, "", " \n\t", 3, True, [], {}])
def test_direct_builder_validates_query(query):
    with pytest.raises(ValueError, match="Question"):
        build_difficulty_prompt(query, examples=())


@pytest.mark.parametrize("count", [0, 1, 2, 6, 7])
def test_variable_shots_iterators_and_literal_preservation(count):
    item = example()
    query = r"  $\frac{a}{b}$ {question} {reason} {difficulty}  "
    prompt = build_difficulty_prompt(query, examples=(dict(item) for _ in range(count)))
    assert prompt.endswith("Đề bài cần đánh giá:\n" + query)
    assert prompt.count("Ví dụ: ") == count
    assert "DO_NOT_RENDER" not in prompt
    if count:
        assert item["question"] in prompt
        ratings = [json.loads(line) for line in prompt.splitlines() if line.startswith("{")]
        assert ratings == [{"difficulty": 3, "reason": item["reason"]}] * count
    factory = Mock()
    factory.return_value.generate.return_value = {"text": '{"difficulty": 3}'}
    router = LLMRouter(examples=(dict(item) for _ in range(count)), client_factory=factory)
    assert router.route([query], threshold=0.5) == [1]
    factory.return_value.generate.assert_called_once_with(prompt)
