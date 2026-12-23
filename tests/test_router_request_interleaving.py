"""Deterministic offline regression for a shared router, not history-based totals."""
from concurrent.futures import ThreadPoolExecutor
import socket
from threading import Event, Lock
from types import SimpleNamespace

import pytest

from proxy.pipeline import ProxyPipeline
from src.cache import SemanticCache
from src.routers.llm_router import LLMRouter


TIMEOUT = 5
QUESTIONS = {name: f"synthetic request {name}" for name in ("A", "B", "C", "D")}
FIELDS = {"tokens_in": "input_tokens", "tokens_out": "output_tokens",
          "thinking_tokens": "thinking_tokens", "cost_usd": "cost_usd"}


def response(text, scale):
    return dict(text=text, error=None, input_tokens=101 * scale,
                output_tokens=13 * scale, thinking_tokens=7 * scale,
                cost_usd=0.011 * scale, latency_s=0.01)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network forbidden in request interleaving tests")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)


@pytest.fixture
def isolated_cache():
    # Memory only; explicit vectors avoid encoders/downloads. No SQLite store.
    return SemanticCache(require_same_numbers=True)


class PausedObservationRouter(LLMRouter):
    """Pause AFTER recording an observation but BEFORE returning it to route().

    This is the critical window: the other request overwrites history's tail
    before the paused request can consume its own observation.
    """

    def __init__(self, held_question, **kwargs):
        super().__init__(**kwargs)
        self.held_question = held_question
        self.recorded = Event()
        self.release = Event()

    def _rate_with_telemetry(self, question):
        result = super()._rate_with_telemetry(question)
        if question == self.held_question:
            self.recorded.set()
            if not self.release.wait(TIMEOUT):
                raise AssertionError("timed out releasing request-local observation")
        return result


def build_pipeline(cache, held, failure="known", *, enable_cache=False):
    lock = Lock()
    router_calls, solve_calls = [], []
    router_replies = {"A": response('{"difficulty": 1}', 1),
                      "B": response('{"difficulty": 1}', 9)}
    if failure == "usage_missing":
        # Deliberately nonzero raw values must NOT become known totals.
        router_replies[held]["extra"] = {"usage_missing": True}

    def identify(prompt):
        matches = [name for name, question in QUESTIONS.items() if question in prompt]
        assert len(matches) == 1
        return matches[0]

    def rate(prompt):
        name = identify(prompt)
        with lock:
            router_calls.append(name)
        if name == held and failure == "raised":
            raise RuntimeError("synthetic router failure")
        return dict(router_replies[name])

    def solve_factory(tier):
        def generate(prompt):
            name = identify(prompt)
            scale = {"A": 2, "B": 5, "C": 11}[name] * {"local": 1, "flash": 2, "pro": 3}[tier]
            reply = response(f"synthetic solution {name}", scale)
            with lock:
                solve_calls.append((name, tier, dict(reply)))
            return reply
        return SimpleNamespace(generate=generate)

    router = PausedObservationRouter(
        QUESTIONS[held], client_factory=lambda tier: SimpleNamespace(generate=rate),
        examples=(),
    )
    pipeline = ProxyPipeline(
        router=router, cache=cache, enable_cache=enable_cache,
        client_factory=solve_factory, pro_chain_config="C1",
        cascade_check=lambda question, text, tier: tier != "local",
    )
    return pipeline, router, router_replies, router_calls, solve_calls


def assert_accounting(result, expected_router, solve_calls, name):
    # Oracle comes from the scripted client and actual solve calls, NEVER from
    # router.telemetry, its tail, a history slice, or telemetry_summary().
    own_steps = [(tier, reply) for who, tier, reply in solve_calls if who == name]
    assert result["answer"] == f"synthetic solution {name}"
    assert len(result["trace"]) == len(own_steps)
    for trace, (tier, reply) in zip(result["trace"], own_steps):
        assert trace["tier"] == tier
        for field in FIELDS.values():
            assert trace[field] == reply[field]
    for output, field in FIELDS.items():
        if expected_router is None:
            assert result[output] is None
        else:
            expected = expected_router[field] + sum(reply[field] for _, reply in own_steps)
            if output == "cost_usd":
                assert result[output] == pytest.approx(expected)
            else:
                assert result[output] == expected


@pytest.mark.parametrize("held", ["A", "B"])
@pytest.mark.parametrize("failure", ["known", "usage_missing", "raised"])
def test_interleaved_observations_belong_to_their_request(isolated_cache, held, failure):
    pipeline, router, replies, router_calls, solves = build_pipeline(isolated_cache, held, failure)
    other = "B" if held == "A" else "A"
    with ThreadPoolExecutor(max_workers=2) as pool:
        paused = pool.submit(pipeline.answer, QUESTIONS[held])
        try:
            assert router.recorded.wait(TIMEOUT)
            assert solves == []  # Held request cannot start solving yet.
            completed = pool.submit(pipeline.answer, QUESTIONS[other]).result(timeout=TIMEOUT)
            assert not paused.done()
            assert router_calls == [held, other]
        finally:
            router.release.set()  # Also unblock executor cleanup on assertion failure.
        resumed = paused.result(timeout=TIMEOUT)

    assert_accounting(completed, replies[other], solves, other)
    assert_accounting(resumed, replies[held] if failure == "known" else None, solves, held)
    assert [tier for who, tier, _ in solves if who == other] == ["local", "flash"]
    assert [tier for who, tier, _ in solves if who == held] == (
        ["pro"] if failure == "raised" else ["local", "flash"]
    )
    assert completed["tier"] == "flash"
    assert resumed["tier"] == ("pro" if failure == "raised" else "flash")
    assert router_calls == [held, other]


@pytest.mark.parametrize("bypass", ["force", "cache"])
def test_bypass_does_not_call_router_while_other_request_is_paused(isolated_cache, bypass):
    pipeline, router, replies, router_calls, solves = build_pipeline(
        isolated_cache, "A", enable_cache=True,
    )
    isolated_cache.put(QUESTIONS["D"], "cached D", "flash", embedding=[0.0, 1.0])
    with ThreadPoolExecutor(max_workers=2) as pool:
        paused = pool.submit(pipeline.answer, QUESTIONS["A"], embedding=[1.0, 0.0])
        try:
            assert router.recorded.wait(TIMEOUT)
            if bypass == "force":
                result = pool.submit(pipeline.answer, QUESTIONS["C"], force_tier="local").result(timeout=TIMEOUT)
                own = [reply for name, _, reply in solves if name == "C"]
                assert len(own) == 2  # Forced routing still permits the solve cascade.
                for output, field in FIELDS.items():
                    assert result[output] == pytest.approx(sum(reply[field] for reply in own))
                assert not result["cached"]
                assert result["route_reason"].startswith("forced:local")
            else:
                result = pool.submit(pipeline.answer, QUESTIONS["D"], embedding=[0.0, 1.0]).result(timeout=TIMEOUT)
                assert result["cached"] and result["answer"] == "cached D"
                assert result["trace"][0]["step"] == "cache_hit"
                for output in FIELDS:
                    assert result[output] == 0  # Known no-call usage, not unknown.
                assert solves == []
            assert result["router_ms"] == 0
            assert router_calls == ["A"]
            assert not paused.done()
        finally:
            router.release.set()
        resumed = paused.result(timeout=TIMEOUT)
    assert_accounting(resumed, replies["A"], solves, "A")
    assert router_calls == ["A"]
