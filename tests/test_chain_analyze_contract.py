"""Synthetic, injected-client checks; no real prompt/model acceptance claims."""
import json
from unittest.mock import Mock

import pytest

from src.chains.chain import run_chain


CONFIGS = ["C2", "C2-mix", "C3", "C3-mix"]
PLAN = {"dang_bai": r"phương trình $\frac{x}{2}=1$",
        "kien_thuc": [r"$\frac{a}{b}$"], "ke_hoach": [r"nhân $2$: $x=2$"]}
VALID = json.dumps(PLAN, ensure_ascii=False)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Network/default client forbidden")
    monkeypatch.setattr("src.chains.chain._default_client_factory", forbidden)
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


def reply(text, **overrides):
    return dict(text=text, input_tokens=7, output_tokens=3, thinking_tokens=1,
                cost_usd=0.02, latency_s=0.5, **overrides)


def factory(*responses):
    client = Mock()
    client.generate.side_effect = responses
    return Mock(return_value=client)


@pytest.mark.parametrize("config", CONFIGS)
def test_valid_analysis_preserves_latex_and_routes(config):
    responses = [reply(VALID), reply("Đáp án: 2"), reply('{"hop_le":true}')]
    if config.startswith("C3"):
        responses.append(reply("Gợi ý đã kiểm"))
    clients = factory(*responses)
    result = run_chain(r"Giải $\frac{x}{2}=1$", config=config, client_factory=clients)
    assert result.verify_passed is True
    assert result.traces[0].parsed_json == PLAN
    assert VALID in clients.return_value.generate.call_args_list[1].args[0]
    assert clients.call_args_list[0].args == (("flash" if config.endswith("mix") else "pro"),)
    assert result.total_calls == len(responses)


BAD_SCHEMA = [json.dumps({k: v for k, v in PLAN.items() if k != missing})
              for missing in PLAN]
for field in PLAN:
    for value in [None, True, 1, {}, [], "", "  ", [""], ["  "], [False], [{}], [["nested"]]]:
        BAD_SCHEMA.append(json.dumps({**PLAN, field: value}))
BAD_SCHEMA.append(json.dumps({**PLAN, "extra": "unexpected"}))


@pytest.mark.parametrize("config", CONFIGS)
@pytest.mark.parametrize("text", BAD_SCHEMA)
def test_bad_schema_stops_before_solve(config, text):
    clients = factory(reply(text))
    result = run_chain("1+1", config=config, client_factory=clients)
    assert result.final_text is result.solved_text is None
    assert result.verify_passed is result.tutor_mode is None
    assert result.verify_loops == 0
    assert result.total_calls == clients.return_value.generate.call_count == 1
    trace, = result.traces
    assert trace.error == "analyze_invalid_schema"
    assert trace.parsed_json is None
    assert trace.text == text
    assert result.input_tokens == 7 and result.output_tokens == 3
    assert result.thinking_tokens == 1 and result.cost_usd == 0.02
    assert result.latency_s == 0.5


@pytest.mark.parametrize("text", [
    "", " ", "raw plan", "{} {}", VALID + VALID, "[" + VALID + "]",
    VALID[:-1], VALID[:-1] + ',"dang_bai":"other"}',
    VALID[:-1] + r',"dang_\u0062ai":"other"}',
    VALID[:-1] + ',"extra":NaN}',
    '```json\n' + VALID + '\n```\n{}', '{broken:' + VALID + '}',
    {"dang_bai": "not text"}, True, [VALID],
])
@pytest.mark.parametrize("config", CONFIGS)
def test_invalid_json_is_not_a_plan(config, text):
    result = run_chain("1+1", config=config, client_factory=factory(reply(text)))
    assert result.final_text is None
    assert result.total_calls == 1
    assert result.traces[0].error == "analyze_invalid_json"


@pytest.mark.parametrize("config", CONFIGS)
def test_response_error_preserves_billed_usage(config):
    result = run_chain("1+1", config=config,
                       client_factory=factory(reply(VALID, error="timeout")))
    assert result.final_text is None and result.total_calls == 1
    assert result.traces[0].error == "timeout"
    assert result.traces[0].parsed_json is None
    assert result.to_dict()["cost_usd"] == 0.02
    assert result.input_tokens == 7


@pytest.mark.parametrize("config", CONFIGS)
def test_transport_exception_is_sanitized_and_unknown(config):
    clients = factory(TimeoutError("private transport body"))
    result = run_chain("1+1", config=config, client_factory=clients)
    assert result.final_text is None and result.total_calls == 1
    assert result.traces[0].error == "analyze_transport_TimeoutError"
    assert result.cost_usd is result.input_tokens is result.latency_s is None
    assert "private transport body" not in str(result.to_dict())
    assert clients.return_value.generate.call_count == 1


@pytest.mark.parametrize("config", ["C0", "C1"])
def test_single_step_chains_do_not_validate_analysis(config):
    result = run_chain("1+1", config=config, client_factory=factory(reply("raw answer")))
    assert result.final_text == "raw answer" and result.total_calls == 1


def test_runner_invalid_analysis_is_terminal_and_never_graded(tmp_path):
    from scripts.run_chains import run_chains_batch
    clients = factory(reply("{}"))
    grader = Mock()
    options = dict(configs=["C3-mix"], output_jsonl=tmp_path / "synthetic.jsonl",
                   client_factory=clients, grader=grader)
    rows = [dict(id="synthetic", question="1+1", answer="2", label=3, split="val")]
    record, = run_chains_batch(rows, **options)
    assert record["error"] == "step_error"
    assert record["final_text"] is record["correct"] is None
    assert record["cost_usd"] == 0.02 and record["total_calls"] == 1
    assert run_chains_batch(rows, **options) == [record]
    assert clients.return_value.generate.call_count == 1
    grader.assert_not_called()


def test_proxy_invalid_analysis_is_not_cached_and_keeps_usage(tmp_path):
    from proxy import ProxyPipeline, RequestStore
    # Model a route-only router: an unrestricted Mock fabricates the optional
    # route_with_telemetry method and returns another, non-unpackable Mock.
    router = Mock(spec=["route"])
    router.route.return_value = [2]
    clients = factory(reply("{}"), reply("{}"))
    with RequestStore(tmp_path / "synthetic.db") as store:
        pipeline = ProxyPipeline(router=router, client_factory=clients, store=store)
        for _ in range(2):
            result = pipeline.answer("1+1")
            assert result["error"] == "analyze_invalid_schema"
            assert result["cached"] is False
            assert result["cost_usd"] == 0.02 and result["tokens_in"] == 7
            assert [step["step"] for step in result["trace"]] == ["analyze"]
    assert clients.return_value.generate.call_count == 2
