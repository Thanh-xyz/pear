"""Fail-fast tier configuration and routing checks; all clients are offline."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.chains.chain import CHAIN_CONFIGS, run_chain


@pytest.mark.parametrize("config", CHAIN_CONFIGS)
@pytest.mark.parametrize("field", ["solve_tier", "aux_tier"])
@pytest.mark.parametrize("invalid", ["invalid", None, True, False, [], "", "PRO"])
@pytest.mark.parametrize("use_default", [False, True])
def test_invalid_tier_precedes_every_factory(
    monkeypatch, config, field, invalid, use_default
):
    default_factory = Mock(side_effect=AssertionError("default factory reached"))
    explicit_factory = Mock(side_effect=AssertionError("explicit factory reached"))
    monkeypatch.setattr("src.chains.chain._default_client_factory", default_factory)
    kwargs = {} if use_default else {"client_factory": explicit_factory}

    with pytest.raises(ValueError, match=rf"{field} must be one of .*local.*flash.*pro"):
        run_chain("1 + 1 = ?", config=config, **{field: invalid}, **kwargs)

    default_factory.assert_not_called()
    explicit_factory.assert_not_called()


@pytest.mark.parametrize("config", CHAIN_CONFIGS)
@pytest.mark.parametrize("solve_tier", ["local", "flash", "pro"])
@pytest.mark.parametrize("aux_tier", ["local", "flash", "pro"])
def test_valid_tiers_preserve_step_schedule(monkeypatch, config, solve_tier, aux_tier):
    default_factory = Mock(side_effect=AssertionError("network factory reached"))
    monkeypatch.setattr("src.chains.chain._default_client_factory", default_factory)
    if config == "C0":
        steps = ["solve_zero_shot"]
    elif config == "C1":
        steps = ["solve_cot"]
    else:
        steps = ["analyze", "solve", "verify"]
        if config.startswith("C3"):
            steps.append("tutor")

    replies = {
        "analyze": '{"dang_bai":"cộng","kien_thuc":["cộng"],"ke_hoach":["tính tổng"]}',
        "verify": '{"hop_le": true, "loi": ""}',
        "tutor": "Cộng hai số để tìm tổng.",
    }
    calls = []

    def factory(tier):
        step = steps[len(calls)]
        calls.append((step, tier))
        return SimpleNamespace(
            generate=lambda prompt: {"text": replies.get(step, "Đáp án: 2")}
        )

    result = run_chain(
        "1 + 1 = ?", config=config, solve_tier=solve_tier, aux_tier=aux_tier,
        client_factory=factory,
    )
    expected = [
        (step, aux_tier if config.endswith("-mix") and step in ("analyze", "verify")
         else solve_tier)
        for step in steps
    ]
    assert calls == expected
    assert [(trace.step, trace.tier) for trace in result.traces] == expected
    assert all(trace.error is None for trace in result.traces)
    assert result.total_calls == len(steps)
    if "verify" in steps:
        assert result.verify_passed is True
    default_factory.assert_not_called()
