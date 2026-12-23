"""AP499: malformed outer syntax cannot supply a cheap routing decision."""
import json
import socket
from unittest.mock import Mock

import pytest

from src.routers.llm_router import LLMRouter, parse_difficulty_json


RATING = '{"difficulty": 1, "reason": "offline"}'
FENCE = '```json\n' + RATING + '\n```'
MALFORMED = [
    '{broken ' + RATING,
    'Kết quả: {broken ' + RATING,
    '{wrapper: ' + RATING,
    '{wrapper: ' + RATING + '}',
    '{broken ' + FENCE,
    '{' + FENCE + '}',
    '{broken ' + FENCE + '}',
    '{wrapper: ' + FENCE + '}',
    '{{broken ' + FENCE + '}}',
    FENCE + ' }',
]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network/default client forbidden")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr("src.routers.llm_router._default_client_factory", forbidden)


@pytest.mark.parametrize("text", MALFORMED)
def test_malformed_outer_envelope_is_unknown(text):
    assert parse_difficulty_json(text) == (None, None)


@pytest.mark.parametrize("text", MALFORMED)
@pytest.mark.parametrize("api", ["route", "route_with_telemetry"])
@pytest.mark.parametrize("threshold", [0.0, 0.5, 1.0])
def test_malformed_envelope_falls_back_without_client_error(text, api, threshold):
    client = Mock()
    client.generate.return_value = {
        "text": text, "input_tokens": 11, "output_tokens": 5,
        "thinking_tokens": 2, "cost_usd": 0.125, "latency_s": 0.5,
    }
    router = LLMRouter(client_factory=lambda tier: client, examples=())
    if api == "route":
        tiers = router.route(["synthetic"], threshold)
        rows = router.telemetry
    else:
        tiers, rows = router.route_with_telemetry(["synthetic"], threshold)
    assert tiers == [2]
    client.generate.assert_called_once()
    row, = rows
    assert row["difficulty"] is row["reason"] is None
    assert row["parse_error"] is True
    assert row["error"] is None
    for field in ("input_tokens", "output_tokens", "thinking_tokens", "cost_usd", "latency_s"):
        assert row[field] == client.generate.return_value[field]
    summary = router.telemetry_summary()
    assert summary["n_calls"] == summary["n_parse_errors"] == 1
    assert summary["n_client_errors"] == 0
    assert summary["difficulty_counts"] == {}
    assert summary["total_router_cost_usd"] == 0.125


@pytest.mark.parametrize("difficulty", range(1, 6))
@pytest.mark.parametrize("envelope", [
    '{}', 'Kết quả: {}. Hết.', '```json\n{}\n```',
    'Kết quả: ```JSON\n{}\n``` Hết.',
    r'Với $\frac{a}{b}$ và {ghi chú}: ```json' + '\n{}\n```',
])
def test_valid_prose_and_single_fence_keep_all_difficulties(difficulty, envelope):
    rating = json.dumps({"difficulty": difficulty, "reason": "Có {ẩn} và [x]"})
    # Literal replacement also keeps the mathematical braces in prose intact.
    assert parse_difficulty_json(envelope.replace('{}', rating)) == (difficulty, "Có {ẩn} và [x]")
