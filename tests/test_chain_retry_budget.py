"""AP144: retry-budget validation and accounting using offline clients only."""
from decimal import Decimal
from fractions import Fraction
from unittest.mock import Mock

import numpy as np
import pytest

from src.chains.chain import CHAIN_CONFIGS, run_chain


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("AP144 must not create default clients or use the network")

    monkeypatch.setattr("src.chains.chain._default_client_factory", forbidden)
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


@pytest.mark.parametrize("config", CHAIN_CONFIGS)
@pytest.mark.parametrize("budget", [
    True, False, 2.0, 0.0, -1.5, float("nan"), float("inf"), -float("inf"),
    "2", "", None, -1, -100, [], {}, object(), 2 + 0j,
    Decimal("2"), Fraction(2, 1), np.bool_(True), np.int64(-1),
])
def test_invalid_budget_rejected_before_client_creation(config, budget):
    client = Mock()
    factory = Mock(return_value=client)
    with pytest.raises(ValueError, match="max_verify_retries"):
        run_chain("1+1", config=config, max_verify_retries=budget, client_factory=factory)
    factory.assert_not_called()
    client.generate.assert_not_called()


FIELDS = ("input_tokens", "output_tokens", "thinking_tokens", "cost_usd", "latency_s")


def reply(text, index, unknown):
    meters = (index * 7, index * 3, index, index / 100, index / 4)
    return {"text": text, **dict(zip(FIELDS, (None,) * 5 if unknown else meters))}


@pytest.mark.parametrize("config", ["C2", "C2-mix", "C3", "C3-mix"])
@pytest.mark.parametrize("budget", [0, 1, 2, np.int64(2), np.uint64(2)])
@pytest.mark.parametrize("pass_at", [None, 1, 2])
@pytest.mark.parametrize("unknown", [False, True])
def test_retry_count_early_stop_and_trace_accounting(config, budget, pass_at, unknown):
    pairs = min(pass_at, int(budget) + 1) if pass_at else int(budget) + 1
    passed = pass_at is not None and pass_at <= int(budget) + 1
    texts = ['{"dang_bai":"cộng","kien_thuc":["cộng"],"ke_hoach":["tính"]}']
    steps = ["analyze"]
    attempts = [1]
    tiers = ["flash" if config.endswith("-mix") else "pro"]
    for attempt in range(1, pairs + 1):
        texts += [f"Đáp án: {attempt}", '{"hop_le":true}' if passed and attempt == pairs
                  else '{"hop_le":false,"loi":"thử lại"}']
        steps += ["solve", "verify"]
        attempts += [attempt, attempt]
        tiers += ["pro", "flash" if config.endswith("-mix") else "pro"]
    if passed and config.startswith("C3"):
        texts.append("Hướng dẫn đã kiểm chứng")
        steps.append("tutor")
        attempts.append(1)
        tiers.append("pro")
    responses = [reply(text, i, unknown) for i, text in enumerate(texts, 1)]
    client = Mock()
    client.generate.side_effect = responses
    factory = Mock(return_value=client)
    result = run_chain("1+1", config=config, solve_tier="pro", aux_tier="flash",
                       max_verify_retries=budget, client_factory=factory)
    assert result.verify_passed is passed
    assert result.verify_loops == pairs
    assert result.total_calls == client.generate.call_count == factory.call_count == len(steps)
    assert [t.step for t in result.traces] == steps
    assert [t.attempt for t in result.traces] == attempts
    assert [t.tier for t in result.traces] == tiers
    assert [call.args[0] for call in factory.call_args_list] == tiers
    for field in FIELDS:
        values = [getattr(t, field) for t in result.traces]
        assert values == [response[field] for response in responses]
        if unknown:
            assert getattr(result, field) is None
        else:
            assert getattr(result, field) == pytest.approx(sum(values))
    if config.startswith("C3") and not passed:
        assert "tutor" not in steps
        assert result.tutor_mode is None
        assert result.traces[-1].error == "verify_failed"
        assert result.final_text != result.solved_text


@pytest.mark.parametrize("config", CHAIN_CONFIGS)
def test_large_integral_has_no_arbitrary_cap(config):
    # A huge valid budget must not overflow or allocate a list of attempts.
    client = Mock()
    client.generate.side_effect = [
        reply('{"dang_bai":"cộng","kien_thuc":["cộng"],"ke_hoach":["tính"]}', 1, False),
        reply("Đáp án: 2", 2, False),
        reply('{"hop_le":true}', 3, False),
        reply("Hướng dẫn", 4, False),
    ] if config not in ("C0", "C1") else [reply("Đáp án: 2", 1, False)]
    result = run_chain("1+1", config=config, max_verify_retries=10**100,
                       client_factory=Mock(return_value=client))
    assert result.total_calls == (1 if config in ("C0", "C1") else 4 if config.startswith("C3") else 3)
