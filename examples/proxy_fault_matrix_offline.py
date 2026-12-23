"""In-process characterization, not a certification of proxy error handling.

Import constructs neither an app nor a DB. Run with
``.venv/bin/python -m examples.proxy_fault_matrix_offline``.
Only synthetic inputs are used; raw potentially sensitive responses are not printed.
"""
from __future__ import annotations

import asyncio
from contextlib import contextmanager
import json
import socket
from unittest.mock import patch


MARKERS = ("AP112_EXCEPTION_PRIVATE", "AP112_FAKE_KEY_PRIVATE", "AP112_INTERNAL_SOLUTION")
CASES = ("schema_missing_messages", "invalid_model", "generation_error",
         "generation_missing_content", "pipeline_exception", "success")


@contextmanager
def offline_guard():
    """Block network/DNS and accidental default inference, restoring all on exit."""
    from contextlib import ExitStack
    from src.chains import chain

    def denied(*args, **kwargs):
        raise AssertionError("AP112 forbids network and default providers")

    with ExitStack() as stack:
        for target, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"),
                             (socket.socket, "bind"), (socket.socket, "listen"),
                             (socket, "create_connection"), (socket, "getaddrinfo"),
                             (socket, "gethostbyname"), (socket, "gethostbyname_ex"),
                             (chain, "_default_client_factory")):
            stack.enter_context(patch.object(target, name, denied))
        yield


async def run_case(case: str) -> dict:
    """Return sanitized observations and explicit unmet safety requirements.

    Dependency failures must return a sanitized 502 error, never a completion.
    """
    if case not in CASES:
        raise ValueError("Unknown matrix case")
    import httpx
    from examples.offline_proxy import create_app

    class Client:
        def generate(self, prompt):
            return {
                "text": "synthetic-control" if case != "generation_missing_content" else None,
                "error": "|".join(MARKERS) if case == "generation_error" else None,
                "input_tokens": None, "output_tokens": None,
                "thinking_tokens": None, "cost_usd": None, "latency_s": None,
            }

    app = create_app(client_factory=lambda tier: Client())
    if case == "pipeline_exception":
        def raise_private(*args, **kwargs):
            raise RuntimeError("|".join(MARKERS))
        app.state.offline_pipeline.answer = raise_private

    payload = {"model": "auto", "messages": [{"role": "user", "content": "Synthetic probe 112"}]}
    if case == "schema_missing_messages":
        payload = {"model": "auto"}
    elif case == "invalid_model":
        payload["model"] = "invalid"
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://offline.invalid",
        ) as http:
            before = (await http.get("/stats")).json()
            response = await http.post("/v1/chat/completions", json=payload)
            after_response = await http.get("/stats")
            after = after_response.json()
            health = await http.get("/health")
            try:
                body = response.json()
            except ValueError:
                body = {}
            completion = body.get("object") == "chat.completion"
            envelope = ("completion" if completion else "detail" if "detail" in body
                        else "error" if "error" in body else "plain_text")
            sensitive = any(marker in response.text for marker in MARKERS)
            violations = []
            if case in ("generation_error", "generation_missing_content") and completion:
                violations.append("dependency_failure_is_success_completion")
            if sensitive:
                violations.append("private_marker_in_response")
            if completion and body["x_router"]["cached"]:
                violations.append("unexpected_cache_completion")
            expected = {
                "schema_missing_messages": {"status": 422, "envelope": "detail", "logged_delta": 0},
                "invalid_model": {"status": 400, "envelope": "detail", "logged_delta": 0},
                "success": {"status": 200, "envelope": "completion", "logged_delta": 1},
                "generation_error": {"status": 502, "envelope": "error", "logged_delta": 1},
                "generation_missing_content": {"status": 502, "envelope": "error", "logged_delta": 1},
                "pipeline_exception": {"status": 502, "envelope": "error", "logged_delta": 0},
            }.get(case)
            return {
                "case": case, "status": response.status_code, "envelope": envelope,
                "has_completion": completion,
                "completion_nonempty": bool(body["choices"][0]["message"]["content"]) if completion else False,
                "private_marker_present": sensitive,
                "cached": body["x_router"]["cached"] if completion else None,
                "stats_status": after_response.status_code,
                "stats_delta": {key: after[key] - before[key] for key in
                                ("total_requests", "cache_hits", "unknown_cost_requests")},
                "total_cost_usd": after["total_cost_usd"],
                "health_status": health.status_code, "health": health.json(),
                "attempted_by_harness": 1,
                "succeeded_from_stats": None, "failed_from_stats": None,
                "accounting_contract": "total_requests counts logged rows, including errors; not HTTP attempts",
                "expected_existing_contract": expected,
                "unresolved": [] if expected else ["dependency failure status/envelope not specified"],
                "violations": violations,
            }


def run_matrix() -> list[dict]:
    async def scenario():
        return [await run_case(case) for case in CASES]
    with offline_guard():
        return asyncio.run(scenario())


if __name__ == "__main__":
    print(json.dumps(run_matrix(), indent=2))
