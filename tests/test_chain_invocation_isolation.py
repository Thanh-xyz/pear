"""AP119: metamorphic A->B versus fresh B, using only the public runner."""
from copy import deepcopy
import json

import pytest

from src.chains.chain import run_chain


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("AP119 must not use network or default clients")

    monkeypatch.setattr("src.chains.chain._default_client_factory", forbidden)
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


class RecordingClient:
    """Reuse the same fake across invocations, but record each boundary explicitly."""

    def __init__(self):
        self.calls = {}

    def start(self, invocation, responses):
        assert not getattr(self, "pending", [])
        self.invocation = invocation
        self.pending = deepcopy(responses)
        self.calls[invocation] = []

    def factory(self, tier):
        # A bound wrapper records the tier used for this individual call.
        owner = self

        class BoundClient:
            def generate(self, prompt):
                owner.calls[owner.invocation].append((tier, prompt))
                assert owner.pending, "Unexpected extra call"
                return owner.pending.pop(0)

        return BoundClient()


FIELDS = ("input_tokens", "output_tokens", "thinking_tokens", "cost_usd", "latency_s")
METERS = {
    "known": (7, 3, 1, 0.125, 0.5),
    "unknown": (None, None, None, None, None),
    "zero": (0, 0, 0, 0.0, 0.0),
    "mixed": (0, 0, None, None, 0.0),
}


def reply(text, meter="known", **kwargs):
    return {"text": text, **dict(zip(FIELDS, METERS[meter])), **kwargs}


def analysis(tag):
    return json.dumps({"dang_bai": tag + "_TYPE", "kien_thuc": [tag + "_KNOWLEDGE"],
                       "ke_hoach": [tag + "_PLAN"]})


def verified(tag, *, retry=False, tutor=True, meter="known"):
    rows = [reply(analysis(tag), meter), reply(tag + "_SOLUTION_1", meter)]
    if retry:
        rows += [reply(json.dumps({"hop_le": False, "loi": tag + "_FEEDBACK"}), meter),
                 reply(tag + "_SOLUTION_2", meter)]
    rows.append(reply('{"hop_le":true,"loi":""}', meter))
    if tutor:
        rows.append(reply(tag + "_TUTOR", meter))
    return rows


def first_invocation(case):
    tag = "AP119_A"
    options = dict(config="C3-mix", tutor_mode="full", max_verify_retries=1,
                   solve_tier="pro", aux_tier="flash")
    rows = verified(tag)
    passed, loops, error = True, 1, None
    if case == "retry_success":
        rows = verified(tag, retry=True)
        loops = 2
    elif case == "analyze_error":
        rows = [reply(tag + "_INVALID_PLAN", error=tag + "_ANALYZE_ERROR")]
        passed, loops, error = None, 0, tag + "_ANALYZE_ERROR"
    elif case == "verify_error":
        rows = verified(tag)[:3]
        rows[-1] = reply('{"hop_le":true}', error=tag + "_VERIFY_ERROR")
        passed, error = None, tag + "_VERIFY_ERROR"
    elif case == "exhausted":
        rows = verified(tag, retry=True)[:-1]
        rows[-1] = reply(json.dumps({"hop_le": False, "loi": tag + "_LAST_ERROR"}))
        passed, loops, error = False, 2, "verify_failed"
    elif case == "hint_to_full":
        options["tutor_mode"] = "hint"
    elif case == "solve_error":
        rows = verified(tag)[:2]
        rows[-1] = reply(tag + "_BAD_SOLUTION", error=tag + "_SOLVE_ERROR")
        passed, loops, error = None, 0, tag + "_SOLVE_ERROR"
    elif case == "tutor_error":
        rows[-1] = reply(tag + "_BAD_TUTOR", error=tag + "_TUTOR_ERROR")
        error = tag + "_TUTOR_ERROR"
    return options, rows, passed, loops, error


CASES = ("retry_success", "analyze_error", "verify_error", "exhausted", "hint_to_full",
         "config_to_c2", "config_to_c0", "config_to_c1", "solve_error", "tutor_error")


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("meter", METERS)
def test_invocation_history_does_not_change_next_run(case, meter):
    client = RecordingClient()
    a_options, a_rows, a_passed, a_loops, a_error = first_invocation(case)
    client.start("A", a_rows)
    a = run_chain("AP119_A_QUESTION: 1+1?", client_factory=client.factory, **a_options)
    assert not client.pending
    assert a.total_calls == len(client.calls["A"]) == len(a_rows)
    assert [tier for tier, _ in client.calls["A"]] == [
        "flash" if trace.step in ("analyze", "verify") else "pro"
        for trace in a.traces
    ]
    assert a.verify_passed is a_passed
    assert a.verify_loops == a_loops
    assert a.traces[-1].error == a_error
    if case == "retry_success":
        assert "AP119_A_FEEDBACK" in client.calls["A"][3][1]
    if case == "hint_to_full":
        assert a.tutor_mode == "hint"
        assert "Chế độ hiện tại: hint" in client.calls["A"][-1][1]
    if case in ("analyze_error", "solve_error", "verify_error"):
        assert a.verify_passed is None  # Error is not a false verdict/routing label.
    a_snapshot = deepcopy(a.to_dict())
    a_log = deepcopy(client.calls["A"])

    config = {"config_to_c2": "C2", "config_to_c0": "C0", "config_to_c1": "C1"}.get(case, "C3")
    # Use valid production tier names while keeping A/B solve tiers distinct.
    # Clients remain fake; changing tiers must not leak invocation A state.
    options = dict(config=config, tutor_mode="full", max_verify_retries=2,
                   solve_tier="local", aux_tier="pro")
    direct = config in ("C0", "C1")
    b_rows = ([reply("AP119_B_DIRECT", meter)] if direct else
              verified("AP119_B", retry=True, tutor=config == "C3", meter=meter))
    question = "AP119_B_QUESTION: 3+4?"
    client.start("B", b_rows)
    b = run_chain(question, client_factory=client.factory, **options)
    assert not client.pending

    fresh = RecordingClient()
    fresh.start("B", b_rows)
    reference = run_chain(question, client_factory=fresh.factory, **options)
    assert not fresh.pending
    # The public result has no clock/UUID fields today. Compare every decision,
    # trace and measurement, not just final_text; no timestamp equality required.
    assert b.to_dict() == reference.to_dict()
    assert client.calls["B"] == fresh.calls["B"]
    assert b.traces is not a.traces
    assert a.to_dict() == a_snapshot
    assert client.calls["A"] == a_log
    assert "AP119_A_" not in json.dumps(b.to_dict(), ensure_ascii=False)
    assert all("AP119_A_" not in prompt for _, prompt in client.calls["B"])
    assert all(question in prompt for _, prompt in client.calls["B"])
    assert [tier for tier, _ in client.calls["B"]] == ["local"] * len(b_rows)
    assert b.config == config
    assert b.total_calls == len(b_rows) == len(client.calls["B"])
    assert b.verify_loops == (0 if direct else 2)
    assert b.verify_passed is (None if direct else True)
    assert b.tutor_mode == ("full" if config == "C3" else None)
    if not direct:
        assert "AP119_B_PLAN" in client.calls["B"][1][1]
        assert "AP119_B_FEEDBACK" not in client.calls["B"][1][1]
        assert "AP119_B_FEEDBACK" in client.calls["B"][3][1]
        assert [t.attempt for t in b.traces[:5]] == [1, 1, 1, 2, 2]
        assert b.solved_text == "AP119_B_SOLUTION_2"
    if config == "C3":
        tutor_prompt = client.calls["B"][-1][1]
        assert "Chế độ hiện tại: full" in tutor_prompt
        assert "AP119_B_SOLUTION_2" in tutor_prompt
        assert "AP119_B_SOLUTION_1" not in tutor_prompt
        assert b.final_text == "AP119_B_TUTOR"
    elif config == "C2":
        assert b.final_text == "AP119_B_SOLUTION_2"
    else:
        assert b.final_text == b.solved_text == "AP119_B_DIRECT"
    for field, value in zip(FIELDS, METERS[meter]):
        assert all(getattr(trace, field) == value for trace in b.traces)
        assert getattr(b, field) == (None if value is None else value * len(b_rows))
