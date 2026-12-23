"""AP478: reject malformed chain controls before any prompt/client activity."""
from unittest.mock import Mock

import numpy as np
import pytest

from src.chains import chain


def invalid_controls(valid):
    return [
        pytest.param(None, id="none"),
        pytest.param(True, id="true"),
        pytest.param(False, id="false"),
        pytest.param(1, id="integer"),
        pytest.param(1.5, id="float"),
        pytest.param([], id="empty-list"),
        pytest.param([valid], id="list"),
        pytest.param({}, id="empty-dict"),
        pytest.param({valid: True}, id="dict"),
        pytest.param({valid}, id="set"),
        pytest.param((valid,), id="tuple"),
        pytest.param(np.array([valid, valid]), id="multi-element-array"),
        pytest.param(np.array([valid]), id="single-element-array"),
        pytest.param(np.array(valid), id="scalar-array"),
        pytest.param(valid.encode(), id="bytes"),
        pytest.param("", id="empty-string"),
        pytest.param("unknown", id="unknown-string"),
        pytest.param(f" {valid}", id="leading-space"),
        pytest.param(f"{valid} ", id="trailing-space"),
        pytest.param(valid.swapcase(), id="case-alias"),
    ]


@pytest.fixture(autouse=True)
def forbid_network(monkeypatch):
    forbidden = Mock(side_effect=AssertionError("offline test reached network"))
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


@pytest.fixture
def side_effect_spies(monkeypatch):
    client = Mock()
    client.generate.side_effect = AssertionError("generate reached")
    explicit_factory = Mock(return_value=client)
    default_factory = Mock(return_value=client)
    prompt_loader = Mock(side_effect=AssertionError("prompt read reached"))
    monkeypatch.setattr(chain, "_default_client_factory", default_factory)
    monkeypatch.setattr(chain, "_load_prompt", prompt_loader)
    return explicit_factory, default_factory, client.generate, prompt_loader


@pytest.mark.parametrize("use_default", [False, True])
@pytest.mark.parametrize("invalid", invalid_controls("C2"))
def test_invalid_config_has_no_side_effects(side_effect_spies, use_default, invalid):
    explicit_factory, *others = side_effect_spies
    kwargs = {} if use_default else {"client_factory": explicit_factory}
    with pytest.raises(ValueError, match=r"^config must be one of"):
        chain.run_chain("1+1?", config=invalid, **kwargs)
    for spy in (explicit_factory, *others):
        spy.assert_not_called()


@pytest.mark.parametrize("use_default", [False, True])
@pytest.mark.parametrize("config", chain.CHAIN_CONFIGS)
@pytest.mark.parametrize("invalid", invalid_controls("full"))
def test_invalid_mode_has_no_side_effects(
    side_effect_spies, use_default, config, invalid
):
    explicit_factory, *others = side_effect_spies
    kwargs = {} if use_default else {"client_factory": explicit_factory}
    with pytest.raises(ValueError, match=r"^tutor_mode must be one of"):
        chain.run_chain("1+1?", config=config, tutor_mode=invalid, **kwargs)
    for spy in (explicit_factory, *others):
        spy.assert_not_called()


@pytest.mark.parametrize("config", chain.CHAIN_CONFIGS)
@pytest.mark.parametrize("mode", chain.TUTOR_MODES)
def test_all_existing_controls_keep_schedule_and_tutor_mode(monkeypatch, config, mode):
    assert chain.CHAIN_CONFIGS == ("C0", "C1", "C2", "C2-mix", "C3", "C3-mix")
    assert chain.TUTOR_MODES == ("full", "hint")
    loader = Mock(side_effect=lambda name: name + " {mode} {question} {solution}")
    monkeypatch.setattr(chain, "_load_prompt", loader)
    default_factory = Mock(side_effect=AssertionError("default client reached"))
    monkeypatch.setattr(chain, "_default_client_factory", default_factory)
    expected_steps = ["solve_zero_shot"] if config == "C0" else ["solve_cot"]
    replies = ["Đáp án: 2"]
    if config not in ("C0", "C1"):
        expected_steps = ["analyze", "solve", "verify"]
        replies = ['{"dang_bai":"cộng","kien_thuc":["cộng"],"ke_hoach":["tính"]}',
                   "Đáp án: 2", '{"hop_le":true,"loi":""}']
        if config.startswith("C3"):
            expected_steps.append("tutor")
            replies.append("synthetic tutor")
    client = Mock()
    client.generate.side_effect = [{"text": text} for text in replies]
    factory = Mock(return_value=client)
    result = chain.run_chain("1+1?", config=config, tutor_mode=mode,
                             client_factory=factory)
    assert result.config == config
    assert [t.step for t in result.traces] == expected_steps
    assert [t.tier for t in result.traces] == [
        "flash" if config.endswith("-mix") and step in ("analyze", "verify") else "pro"
        for step in expected_steps
    ]
    assert all(t.error is None for t in result.traces)
    assert result.total_calls == len(expected_steps)
    assert client.generate.call_count == factory.call_count == len(expected_steps)
    assert result.final_text == ("synthetic tutor" if config.startswith("C3") else "Đáp án: 2")
    if config.startswith("C3"):
        assert result.tutor_mode == mode
        assert f"tutor.txt {mode} " in client.generate.call_args.args[0]
    else:
        assert result.tutor_mode is None
    if config in ("C0", "C1"):
        loader.assert_not_called()
    default_factory.assert_not_called()
