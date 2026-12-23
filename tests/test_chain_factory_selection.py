"""AP481: factory injection is identity-based, preflighted and offline only."""
from unittest.mock import Mock

import pytest

from src.chains import chain


class UntruthTestableFactory:
    def __init__(self, client, *, raises=False):
        self.client = client
        self.raises = raises
        self.tiers = []
        self.bool_calls = 0

    def __bool__(self):
        self.bool_calls += 1
        if self.raises:
            raise AssertionError("factory must not be truth-tested")
        return False

    def __call__(self, tier):
        self.tiers.append(tier)
        return self.client


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    forbidden = Mock(side_effect=AssertionError("network/default client forbidden"))
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)
    monkeypatch.setattr(chain, "_default_client_factory", forbidden)
    return forbidden


def scheduled_client(config):
    texts = ["Đáp án: 2"]
    steps = ["solve_zero_shot"]
    tiers = ["pro"]
    if config == "C2-mix":
        texts = [
            '{"dang_bai":"cộng","kien_thuc":["cộng"],"ke_hoach":["tính"]}',
            "Đáp án: 2",
            '{"hop_le":true,"loi":""}',
        ]
        steps = ["analyze", "solve", "verify"]
        tiers = ["flash", "pro", "flash"]
    client = Mock()
    client.generate.side_effect = [
        {"text": text, "input_tokens": 7, "output_tokens": 3,
         "thinking_tokens": 1, "cost_usd": None}
        for text in texts
    ]
    return client, steps, tiers


@pytest.mark.parametrize("config", ["C0", "C2-mix"])
@pytest.mark.parametrize("raises", [False, True], ids=["falsey", "bool-raises"])
def test_callable_factory_is_never_truth_tested(config, raises, offline):
    client, steps, tiers = scheduled_client(config)
    factory = UntruthTestableFactory(client, raises=raises)
    result = chain.run_chain("1+1?", config=config, client_factory=factory)
    assert factory.bool_calls == 0
    assert factory.tiers == tiers
    assert [trace.step for trace in result.traces] == steps
    assert all(trace.error is None for trace in result.traces)
    assert result.final_text == "Đáp án: 2"
    assert result.total_calls == client.generate.call_count == len(steps)
    assert result.input_tokens == 7 * len(steps)
    assert result.output_tokens == 3 * len(steps)
    assert result.thinking_tokens == len(steps)
    assert result.cost_usd is None
    if config == "C2-mix":
        assert result.verify_passed is True
    offline.assert_not_called()


@pytest.mark.parametrize("config", chain.CHAIN_CONFIGS)
@pytest.mark.parametrize("invalid", [False, 0, "", "factory", [], [1], {}, {"a": 1}])
def test_noncallable_factory_rejected_before_prompt_or_dispatch(
    monkeypatch, offline, config, invalid
):
    loader = Mock(side_effect=AssertionError("prompt read forbidden"))
    renderer = Mock(side_effect=AssertionError("prompt render forbidden"))
    dispatch = Mock(side_effect=AssertionError("dispatch forbidden"))
    monkeypatch.setattr(chain, "_load_prompt", loader)
    monkeypatch.setattr(chain, "_render_prompt", renderer)
    monkeypatch.setattr(chain, "_invoke_step", dispatch)
    with pytest.raises(ValueError, match=r"^client_factory must be callable or None$"):
        chain.run_chain("1+1?", config=config, client_factory=invalid)
    for spy in (loader, renderer, dispatch, offline):
        spy.assert_not_called()


@pytest.mark.parametrize("config", ["C0", "C2-mix"])
@pytest.mark.parametrize("explicit_none", [False, True], ids=["omitted", "none"])
def test_none_uses_only_stubbed_default(monkeypatch, config, explicit_none):
    client, steps, tiers = scheduled_client(config)
    default = Mock(return_value=client)
    monkeypatch.setattr(chain, "_default_client_factory", default)
    kwargs = {"client_factory": None} if explicit_none else {}
    result = chain.run_chain("1+1?", config=config, **kwargs)
    assert [call.args[0] for call in default.call_args_list] == tiers
    assert result.total_calls == len(steps)
    assert result.final_text == "Đáp án: 2"


@pytest.mark.parametrize("raises", [False, True])
@pytest.mark.parametrize("config", ["C0", "C2-mix"])
def test_injected_transport_exception_contract(config, raises, offline):
    client = Mock()
    client.generate.side_effect = RuntimeError("synthetic failure")
    factory = UntruthTestableFactory(client, raises=raises)
    if config == "C0":
        with pytest.raises(RuntimeError, match="^synthetic failure$"):
            chain.run_chain("1+1?", config=config, client_factory=factory)
    else:
        result = chain.run_chain("1+1?", config=config, client_factory=factory)
        assert result.final_text is None
        assert result.total_calls == 1
        assert result.traces[0].error == "analyze_transport_RuntimeError"
        assert result.input_tokens is None
        assert result.cost_usd is None
    assert factory.bool_calls == 0
    assert len(factory.tiers) == client.generate.call_count == 1
    offline.assert_not_called()
