"""AP446: response errors are untrusted; all fixtures are offline."""
from collections import UserDict
import json
from types import MappingProxyType, SimpleNamespace
from unittest.mock import Mock

import pytest

from src.chains.chain import run_chain


SECRET = "sensitive payload: private-token-do-not-export"
TEXTS = [
    '{"dang_bai":"cộng","kien_thuc":["cộng"],"ke_hoach":["tính"]}',
    "Đáp án: 2", '{"hop_le":true}', "Gợi ý đã kiểm tra",
]
STEPS = ["analyze", "solve", "verify", "tutor"]
ENVELOPES = [dict, UserDict, MappingProxyType, lambda data: SimpleNamespace(**data)]


class HostileError:
    def __str__(self):
        raise AssertionError("Do not stringify error payloads")

    __repr__ = __str__

    def __bool__(self):
        raise AssertionError("Do not evaluate error payload truthiness")

    def __deepcopy__(self, memo):
        raise AssertionError("Error objects must not reach asdict")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("AP446 forbids network/default clients")
    monkeypatch.setattr("src.chains.chain._default_client_factory", forbidden)
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


def execute(config, index, error, envelope, *, present=True):
    texts = [TEXTS[1]] if config in ("C0", "C1") else TEXTS
    responses = []
    for i, text in enumerate(texts[:index + 1]):
        data = dict(text=text, input_tokens=7, output_tokens=3,
                    thinking_tokens=1, cost_usd=0.02, latency_s=0.5)
        if present and i == index:
            data["error"] = error
        responses.append(envelope(data))
    client = Mock(generate=Mock(side_effect=responses))
    result = run_chain("1+1", config=config, max_verify_retries=2,
                       client_factory=lambda tier: client)
    assert client.generate.call_count == result.total_calls == len(responses)
    encoded = json.dumps(result.to_dict(), allow_nan=False)
    assert SECRET not in encoded
    return result


ERRORS = [
    pytest.param({"message": SECRET}, "invalid_error", id="dict"),
    pytest.param([SECRET], "invalid_error", id="list"),
    pytest.param(UserDict(message=SECRET), "invalid_error", id="mapping"),
    pytest.param({}, "invalid_error", id="empty-dict"),
    pytest.param([], "invalid_error", id="empty-list"),
    pytest.param(HostileError(), "invalid_error", id="hostile-object"),
    pytest.param(False, "invalid_error", id="false"),
    pytest.param(0, "invalid_error", id="zero"),
    pytest.param("timeout", None, id="safe-code"),
    pytest.param(SECRET, "response_error", id="sensitive-string"),
    pytest.param(" ", "response_error", id="whitespace-string"),
]


@pytest.mark.parametrize("config,index", [(c, i) for c in ("C3", "C3-mix") for i in range(4)]
                         + [("C0", 0), ("C1", 0)])
@pytest.mark.parametrize("envelope", ENVELOPES)
@pytest.mark.parametrize("error,suffix", ERRORS)
def test_error_cannot_publish_or_advance(config, index, envelope, error, suffix):
    result = execute(config, index, error, envelope)
    trace = result.traces[-1]
    assert trace.error == (f"{trace.step}_{suffix}" if suffix else "timeout")
    assert type(trace.error) is str
    assert trace.parsed_json is None
    assert result.tutor_mode is None
    if index in (0, 1) or index == 3:
        assert result.final_text is None
    else:
        assert result.final_text != TEXTS[1]
    assert result.verify_passed is (True if index == 3 else None)
    assert result.input_tokens == 7 * (index + 1)
    assert result.cost_usd == pytest.approx(0.02 * (index + 1))


@pytest.mark.parametrize("envelope", ENVELOPES)
@pytest.mark.parametrize("present,error", [(False, None), (True, None), (True, "")])
def test_absent_none_empty_string_are_only_no_error_values(envelope, present, error):
    result = execute("C3", 3, error, envelope, present=present)
    assert result.final_text == TEXTS[3]
    assert result.verify_passed is True
    assert all(not trace.error for trace in result.traces)
