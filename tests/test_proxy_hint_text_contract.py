"""AP464: direct hint content failures are billable failures, not cache seeds."""
import socket
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from proxy import ProxyPipeline, question_sha256


QUESTION = "Tính 12 + 35"
HINT = "  Hãy tách 35 thành chục và đơn vị.\n"


@pytest.fixture(autouse=True)
def offline_only(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("Network forbidden in direct hint contract tests")

    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket, "create_connection", denied)


def fake_cache():
    entries = {}

    def get(question, **kwargs):
        entry = entries.get(question)
        return SimpleNamespace(hit=entry is not None, entry=entry,
                               match_type="exact", similarity=1.0)

    def put(question, answer, tier, **kwargs):
        entries[question] = SimpleNamespace(answer=answer, tier=tier)

    return SimpleNamespace(require_same_numbers=True, threshold=0.9,
                           encoder=lambda _: [1.0], get=Mock(side_effect=get),
                           put=Mock(side_effect=put))


def make_pipeline(replies, tier, verdicts=None):
    client = SimpleNamespace(generate=Mock(side_effect=replies))
    factory = Mock(return_value=client)
    router = SimpleNamespace(route=Mock(return_value=[0 if tier == "local" else 1]))
    store = SimpleNamespace(log_request=Mock())
    check = Mock(side_effect=verdicts) if verdicts is not None else None
    pipeline = ProxyPipeline(router=router, client_factory=factory,
                             cache=fake_cache(), store=store, cascade_check=check)
    # Replace both namespaces: no real cache/embedding backend is exercised.
    pipeline._caches = {mode: fake_cache() for mode in ("full", "hint")}
    return pipeline, client, factory, router, store, check


def reply(text, usage="known"):
    result = dict(text=text, error=None, input_tokens=13, output_tokens=5,
                  thinking_tokens=2, cost_usd=0.03, latency_s=0.375)
    if usage == "absent":
        return dict(text=text, error=None, latency_s=0.375)
    if usage == "missing":
        result.update(input_tokens=0, output_tokens=0, thinking_tokens=0,
                      cost_usd=0.0, extra={"usage_missing": True})
    elif usage == "prior_unknown":
        result["extra"] = {"prior_attempt_usage_unknown": True}
    return result


@pytest.mark.parametrize("tier", ["local", "flash"])
@pytest.mark.parametrize("text", [None, 47, ["hint"], "", " \t\n"],
                         ids=["none", "number", "list", "empty", "whitespace"])
@pytest.mark.parametrize("usage", ["known", "absent", "missing", "prior_unknown"])
@pytest.mark.parametrize("with_check", [False, True])
def test_invalid_hint_repeated_is_error_without_cascade_or_cache(tier, text, usage, with_check):
    pipeline, client, factory, router, store, check = make_pipeline(
        [reply(text, usage)] * 2, tier, [] if with_check else None,
    )
    tokens = (None, None, None) if usage in ("absent", "missing") else (13, 5, 2)
    cost = 0.03 if usage == "known" else None
    for attempt in (1, 2):
        result = pipeline.answer(QUESTION, mode="hint")
        assert result["cached"] is False
        assert result["error"] == "hint_invalid_text"
        assert result["tier"] == tier
        assert result["answer"] == (text if isinstance(text, str) else "")
        assert result["cost_usd"] == cost
        assert tuple(result[k] for k in ("tokens_in", "tokens_out", "thinking_tokens")) == tokens
        assert len(result["trace"]) == 1
        trace = result["trace"][0]
        assert (trace["step"], trace["tier"], trace["error"]) == ("hint", tier, "hint_invalid_text")
        assert trace["text"] == result["answer"]
        assert trace["latency_s"] == 0.375
        assert trace["cost_usd"] == cost
        assert tuple(trace[k] for k in ("input_tokens", "output_tokens", "thinking_tokens")) == tokens
        assert client.generate.call_count == router.route.call_count == attempt
        assert factory.call_args_list == [call(tier)] * attempt
        logged = store.log_request.call_args.kwargs
        assert logged["question_hash"] == question_sha256(QUESTION)
        assert logged["error"] == "hint_invalid_text"
        assert logged["cached"] is False
        assert logged["cost"] == cost
        assert tuple(logged[k] for k in ("tokens_in", "tokens_out", "thinking_tokens")) == tokens
    assert store.log_request.call_count == 2
    if check is not None:
        check.assert_not_called()
    for cache in pipeline._caches.values():
        cache.put.assert_not_called()


@pytest.mark.parametrize("tier", ["local", "flash"])
@pytest.mark.parametrize("with_check", [False, True])
def test_valid_hint_preserves_text_and_caches(tier, with_check):
    pipeline, client, factory, router, store, check = make_pipeline(
        [reply(HINT)], tier, [True] if with_check else None,
    )
    first = pipeline.answer(QUESTION, mode="hint")
    hit = pipeline.answer(QUESTION, mode="hint")
    assert first["error"] is None and first["cached"] is False
    assert first["answer"] == first["trace"][0]["text"] == hit["answer"] == HINT
    assert first["cost_usd"] == 0.03
    assert hit["cached"] is True and hit["error"] is None
    assert hit["cost_usd"] == 0.0  # Observed: no additional generation.
    assert client.generate.call_count == router.route.call_count == 1
    pipeline._caches["hint"].put.assert_called_once_with(QUESTION, HINT, tier, embedding=None)
    pipeline._caches["full"].put.assert_not_called()
    if check is not None:
        check.assert_called_once_with(QUESTION, HINT, tier)


@pytest.mark.parametrize("flash_text", [HINT, None], ids=["valid", "invalid"])
def test_valid_local_hint_can_cascade_but_invalid_flash_stops(flash_text):
    verdicts = [False, True] if flash_text is not None else [False]
    pipeline, client, factory, router, store, check = make_pipeline(
        [reply(HINT), reply(flash_text)], "local", verdicts,
    )
    result = pipeline.answer(QUESTION, mode="hint")
    assert result["tier"] == "flash"
    assert factory.call_args_list == [call("local"), call("flash")]
    assert client.generate.call_count == 2
    assert result["cost_usd"] == pytest.approx(0.06)
    assert result["route_reason"].endswith("|cascade:local->flash")
    expected_calls = [call(QUESTION, HINT, "local")]
    if flash_text is not None:
        expected_calls.append(call(QUESTION, HINT, "flash"))
        assert result["error"] is None and result["answer"] == HINT
        pipeline._caches["hint"].put.assert_called_once()
    else:
        assert result["error"] == "hint_invalid_text"
        pipeline._caches["hint"].put.assert_not_called()
    assert check.call_args_list == expected_calls
