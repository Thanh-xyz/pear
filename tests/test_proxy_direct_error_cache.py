"""AP352: direct local/flash errors must never warm either mode's cache."""
from contextlib import closing
import sqlite3
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from proxy import ProxyPipeline, RequestStore, question_sha256
from src.cache import SemanticCache


QUESTION = "12 + 35"
SUCCESS = "Đáp án: 47"


@pytest.mark.parametrize("tier,index", [("local", 0), ("flash", 1)])
@pytest.mark.parametrize("mode", ["full", "hint"])
@pytest.mark.parametrize("error_text", ["partial answer", ""], ids=["text", "empty"])
@pytest.mark.parametrize("usage", ["known", "missing", "prior_unknown"])
def test_direct_error_retry_then_success_cache(tmp_path, tier, index, mode, error_text, usage):
    """Two failures, one real recovery call, then an exact cache hit; no HTTP."""
    failed_reply = {
        "text": error_text, "error": "timeout", "latency_s": 0.375,
        "input_tokens": 13, "output_tokens": 5, "thinking_tokens": 2,
        "cost_usd": 0.03,
    }
    if usage == "missing":
        # These provider defaults are placeholders, not observed free usage.
        failed_reply.update(
            input_tokens=0, output_tokens=0, thinking_tokens=0, cost_usd=0.0,
            extra={"usage_missing": True},
        )
    elif usage == "prior_unknown":
        failed_reply["extra"] = {"prior_attempt_usage_unknown": True}
    success_reply = {
        "text": SUCCESS, "error": None, "latency_s": 0.625,
        "input_tokens": 17, "output_tokens": 7, "thinking_tokens": 3,
        "cost_usd": 0.07,
    }
    client = Mock(spec=["generate"])
    client.generate.side_effect = [failed_reply, failed_reply, success_reply]
    factory = Mock(return_value=client)
    router = SimpleNamespace(route=Mock(return_value=[index]))
    # A supplied encoder avoids external embedding/model dependencies as well.
    cache = SemanticCache(encoder=lambda _: [1.0, 0.0])
    check = Mock(side_effect=AssertionError("Errors must not enter cascade checking"))
    path = tmp_path / "requests.sqlite"
    results = []
    with RequestStore(path) as store:
        pipeline = ProxyPipeline(
            router=router, client_factory=factory, cache=cache, store=store,
            cascade_check=check,
        )
        for attempt in (1, 2):
            failed = pipeline.answer(QUESTION, mode=mode)
            results.append(failed)
            assert failed["cached"] is False
            assert failed["error"] == "timeout"
            assert failed["answer"] == error_text
            assert failed["tier"] == tier
            assert failed["mode"] == mode
            assert len(failed["trace"]) == 1
            trace = failed["trace"][0]
            assert trace["error"] == "timeout"
            assert trace["text"] == error_text
            assert trace["step"] == ("hint" if mode == "hint" else "solve_cot")
            assert trace["tier"] == tier
            assert trace["latency_s"] == 0.375
            tokens = (None, None, None) if usage == "missing" else (13, 5, 2)
            assert tuple(failed[k] for k in ("tokens_in", "tokens_out", "thinking_tokens")) == tokens
            assert tuple(trace[k] for k in ("input_tokens", "output_tokens", "thinking_tokens")) == tokens
            expected_cost = 0.03 if usage == "known" else None
            assert failed["cost_usd"] == trace["cost_usd"] == expected_cost
            assert failed["latency_ms"] > 0
            assert factory.call_args_list == [call(tier)] * attempt
            assert client.generate.call_count == router.route.call_count == attempt
            check.assert_not_called()

        # The next request is a new attempt, not an internal retry or cached error.
        check.side_effect = None
        check.return_value = True
        recovered = pipeline.answer(QUESTION, mode=mode)
        results.append(recovered)
        assert recovered["cached"] is False
        assert recovered["error"] is None
        assert recovered["answer"] == SUCCESS
        assert recovered["cost_usd"] == 0.07
        assert recovered["trace"][0]["latency_s"] == 0.625
        assert (recovered["tokens_in"], recovered["tokens_out"], recovered["thinking_tokens"]) == (17, 7, 3)
        check.assert_called_once_with(QUESTION, SUCCESS, tier)
        hit = pipeline.answer(QUESTION, mode=mode)
        results.append(hit)
        assert hit["cached"] is True
        assert hit["error"] is None
        assert hit["answer"] == SUCCESS
        assert hit["route_reason"] == "cache_hit:exact"
        assert hit["cost_usd"] == 0.0  # Observed: no new client call.
        assert (hit["tokens_in"], hit["tokens_out"], hit["thinking_tokens"]) == (0, 0, 0)
        assert factory.call_args_list == [call(tier)] * 3
        assert client.generate.call_count == router.route.call_count == 3
        check.assert_called_once()
        stats = store.get_stats()

    assert stats["total_requests"] == 4
    assert stats["cache_hits"] == 1
    assert stats["unknown_cost_requests"] == (0 if usage == "known" else 2)
    if usage == "known":
        assert stats["total_cost_usd"] == pytest.approx(0.13)
        assert stats["known_cost_usd"] == pytest.approx(0.13)
    else:
        assert stats["total_cost_usd"] is None
        assert stats["known_cost_usd"] == pytest.approx(0.07)

    with closing(sqlite3.connect(path)) as db:
        rows = db.execute(
            "SELECT question_hash, tier, mode, cached, error, tokens_in, tokens_out, "
            "thinking_tokens, cost, latency_ms FROM requests ORDER BY id"
        ).fetchall()
    # Failure observations persist just like success, with NULL rather than zero
    # for unknown accounting. Request wall time is distinct from provider latency.
    assert rows == [
        (question_sha256(QUESTION), tier, mode, int(r["cached"]), r["error"],
         r["tokens_in"], r["tokens_out"], r["thinking_tokens"], r["cost_usd"], r["latency_ms"])
        for r in results
    ]
