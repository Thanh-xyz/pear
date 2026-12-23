"""Valid role conversations retain the authoritative final user turn."""
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from proxy.app import create_app


@pytest.mark.parametrize("tail", [[], [{"role": "assistant", "content": "Tail"}]])
@pytest.mark.parametrize("last", ["  Final question\n", "", " \t\n"])
def test_last_user_with_supported_roles(last, tail):
    pipeline = Mock(spec=["answer"])
    pipeline.answer.return_value = {"tier": "local", "answer": "Offline answer"}
    with TestClient(create_app(pipeline=pipeline)) as client:
        response = client.post("/v1/chat/completions", json={"messages": [
            {"role": "system", "content": "Not forwarded"},
            {"role": "user", "content": "Old question"},
            {"role": "assistant", "content": "Old answer"},
            {"role": "user", "content": last},
            *tail,
        ]})
    if last.strip():
        assert response.status_code == 200
        pipeline.answer.assert_called_once_with("Final question", mode="full", force_tier=None)
        assert response.json()["choices"][0]["message"]["content"] == "Offline answer"
    else:
        assert response.status_code == 400
        assert response.json() == {"detail": "A non-empty user message is required."}
        pipeline.answer.assert_not_called()
