"""AP113: response-boundary telemetry, synthetic fixtures only."""
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from proxy import ProxyPipeline, RequestStore
from src.chains.chain import _sum_optional, run_chain


TOKENS = ("input_tokens", "output_tokens", "thinking_tokens")
METRICS = (*TOKENS, "cost_usd", "latency_s")
ANALYSIS = '{"dang_bai":"cộng","kien_thuc":["cộng"],"ke_hoach":["tính"]}'
BAD = [None, True, False, "0", "bad", -1, float("nan"), float("inf"), -float("inf")]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("AP113 must never use the network/default client")
    monkeypatch.setattr("src.chains.chain._default_client_factory", forbidden)
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


def execute(responses, config="C3-mix", as_object=False):
    if as_object:
        responses = [SimpleNamespace(**r) for r in responses]
    client = Mock()
    client.generate.side_effect = responses
    factory = Mock(return_value=client)
    result = run_chain("1+1", config=config, client_factory=factory)
    assert result.total_calls == client.generate.call_count == len(responses)
    json.dumps(result.to_dict(), allow_nan=False)
    return result, factory


def replies(verdict=True):
    texts = [ANALYSIS, "Đáp án: 3", '{"hop_le":false,"loi":"sửa tổng"}',
             "Đáp án: 2", json.dumps({"hop_le": verdict})]
    if verdict:
        texts.append("Em hãy thử cộng hai số nhé.")
    return [dict(text=text, input_tokens=7, output_tokens=3, thinking_tokens=0,
                 cost_usd=0.02, latency_s=0.5) for text in texts]


@pytest.mark.parametrize("as_object", [False, True])
@pytest.mark.parametrize("field", METRICS)
@pytest.mark.parametrize("bad", BAD)
def test_invalid_component_is_unknown_not_content_failure(as_object, field, bad):
    responses = replies()
    # Poison Verify specifically: telemetry must not erase its valid verdict.
    responses[4][field] = bad
    result, factory = execute(responses, as_object=as_object)
    assert getattr(result.traces[4], field) is None
    assert getattr(result, field) is None
    for other in set(METRICS) - {field}:
        assert getattr(result, other) is not None
    assert result.verify_passed is True and result.verify_loops == 2
    assert result.solved_text == "Đáp án: 2"
    assert result.final_text == responses[-1]["text"]
    assert result.tutor_mode == "full"
    assert [c.args[0] for c in factory.call_args_list] == ["flash", "pro", "flash", "pro", "flash", "pro"]
    assert [t.attempt for t in result.traces] == [1, 1, 1, 2, 2, 1]
    assert result.traces[4].parsed_json == {"hop_le": True}
    assert all(t.error is None for t in result.traces)


@pytest.mark.parametrize("as_object", [False, True])
@pytest.mark.parametrize("field", TOKENS)
@pytest.mark.parametrize("value", [0.0, 1.0, 1.5, -0.5])
def test_tokens_require_integer_type(as_object, field, value):
    result, _ = execute([dict(text="2", **{field: value})], "C0", as_object)
    assert getattr(result.traces[0], field) is getattr(result, field) is None
    assert result.final_text == "2"


@pytest.mark.parametrize("as_object", [False, True])
@pytest.mark.parametrize("config", ["C0", "C1", "C2", "C2-mix", "C3", "C3-mix"])
def test_valid_zero_and_missing_fields(as_object, config):
    responses = [dict(text=r["text"], **dict.fromkeys(METRICS, 0)) for r in replies()]
    if config in ("C0", "C1"):
        responses = [responses[3]]
    elif config.startswith("C2"):
        responses.pop()
    result, _ = execute(responses, config, as_object)
    for field in METRICS:
        assert getattr(result, field) == 0
        assert all(getattr(t, field) == 0 for t in result.traces)
    for field in TOKENS:
        assert type(getattr(result, field)) is int
    missing, _ = execute([{"text": "2"}], "C1", as_object)
    assert all(getattr(missing, field) is None for field in METRICS)


@pytest.mark.parametrize("as_object", [False, True])
def test_usage_missing_overrides_zero_tokens_without_inventing_cost(as_object):
    response = dict(text="2", **dict.fromkeys(METRICS, 0), extra={"usage_missing": True})
    result, _ = execute([response], "C0", as_object)
    for field in TOKENS:
        assert getattr(result, field) is getattr(result.traces[0], field) is None
    assert result.cost_usd is result.traces[0].cost_usd is None
    assert result.latency_s == result.traces[0].latency_s == 0


@pytest.mark.parametrize("as_object", [False, True])
def test_overflowing_totals_leave_finite_traces_and_verified_content(as_object):
    responses = replies()
    for response in responses:
        response.update(cost_usd=1e308, latency_s=1e308)
    result, _ = execute(responses, as_object=as_object)
    assert result.cost_usd is result.latency_s is None
    assert all(t.cost_usd == t.latency_s == 1e308 for t in result.traces)
    assert result.verify_passed is True and result.verify_loops == 2
    assert result.final_text == responses[-1]["text"]
    assert result.input_tokens == 42


@pytest.mark.parametrize("as_object", [False, True])
def test_huge_measurements_are_unknown_and_integer_tokens_remain_exact(as_object):
    huge = 10 ** 400
    result, _ = execute([dict(text="2", input_tokens=huge, cost_usd=huge, latency_s=huge)], "C0", as_object)
    assert result.input_tokens == huge
    assert result.cost_usd is result.latency_s is None


@pytest.mark.parametrize("verdict", [False, None])
def test_invalid_telemetry_cannot_open_tutor_gate(verdict):
    responses = replies(False)
    responses[-1]["text"] = json.dumps({"hop_le": verdict})
    for response in responses:
        response.update(dict.fromkeys(METRICS, float("nan")))
    # Exhaust retries when the last verdict is False (default permits 3 solves).
    if verdict is False:
        responses.extend([responses[-2].copy(), responses[-1].copy()])
    result, _ = execute(responses)
    assert result.verify_passed is verdict and result.tutor_mode is None
    assert "tutor" not in [t.step for t in result.traces]
    assert result.solved_text == "Đáp án: 2"


@pytest.mark.parametrize("values", [[], [None], [True], ["1"], [-1],
                                    [float("nan")], [float("inf")],
                                    [-float("inf")], [1e308, 1e308], [10**400, 0.5]])
def test_shared_sum_rejects_invalid_or_overflow(values):
    assert _sum_optional(values) is None


@pytest.mark.parametrize("bad", BAD + [1.5])
def test_proxy_response_trace_and_sqlite_see_unknown_not_invalid(tmp_path, bad):
    response = dict(text="2", **dict.fromkeys(METRICS, bad))
    client = Mock(return_value=SimpleNamespace(generate=Mock(return_value=response)))
    with RequestStore(tmp_path / "requests.db") as store:
        result = ProxyPipeline(client_factory=client, store=store, enable_cache=False).answer("1+1", force_tier="local")
        assert result["answer"] == "2" and result["error"] is None
        assert result["tokens_in"] is result["tokens_out"] is result["thinking_tokens"] is None
        assert result["cost_usd"] == (1.5 if bad == 1.5 else None)
        json.dumps(result, allow_nan=False)
        assert client.call_count == 1
        row = store._db.execute("SELECT tokens_in, tokens_out, thinking_tokens, cost FROM requests").fetchone()
        assert row == (None, None, None, result["cost_usd"])


def test_proxy_cascade_overflow_is_unknown_without_changing_dispatch(tmp_path):
    responses = [dict(text="first", cost_usd=1e308), dict(text="second", cost_usd=1e308)]
    client = Mock(return_value=SimpleNamespace(generate=Mock(side_effect=responses)))
    with RequestStore(tmp_path / "requests.db") as store:
        result = ProxyPipeline(client_factory=client, store=store, enable_cache=False,
                               cascade_check=lambda q, text, tier: tier == "flash").answer("1+1", force_tier="local")
        assert result["answer"] == "second" and result["tier"] == "flash"
        assert result["cost_usd"] is None and client.call_count == 2
        assert [t["tier"] for t in result["trace"]] == ["local", "flash"]
        assert store._db.execute("SELECT cost FROM requests").fetchone() == (None,)
        json.dumps(result, allow_nan=False)
