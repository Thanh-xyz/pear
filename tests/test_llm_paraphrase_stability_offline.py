"""Offline tool-contract checks, with forbidden IO recorded even if swallowed."""
import builtins
from copy import deepcopy
from dataclasses import replace
import io
from pathlib import Path
import socket

import pandas as pd
import pytest


@pytest.fixture(autouse=True)
def deny_live(monkeypatch):
    attempts = []

    def forbidden(*args, **kwargs):
        attempts.append("forbidden IO")
        raise AssertionError("Network/default client forbidden")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    for module in (builtins, io):
        original = module.open

        def guarded(file, *args, _open=original, **kwargs):
            if isinstance(file, (str, bytes, Path)):
                name = str(file).lower()
                if any(part in name for part in (".env", ".secrets", "checkpoint", ".safetensors", ".pt", ".bin")):
                    return forbidden()
            return _open(file, *args, **kwargs)
        monkeypatch.setattr(module, "open", guarded)
    from src.routers import llm_router
    monkeypatch.setattr(llm_router, "_default_client_factory", forbidden)
    yield
    assert not attempts


def test_real_router_distinguishes_difficulty_tiers_and_errors(monkeypatch):
    from examples import llm_paraphrase_stability_offline as h
    original = h.LLMRouter.route_with_telemetry
    invocations = []

    def spy(self, questions, threshold):
        invocations.append((self.examples, threshold, tuple(questions)))
        return original(self, questions, threshold)
    monkeypatch.setattr(h.LLMRouter, "route_with_telemetry", spy)
    result = h.run_example()
    assert len(invocations) == 2
    assert invocations[0][:2] == invocations[1][:2] == (h.FEW_SHOT_EXAMPLES, 0.5)
    assert len(h.FEW_SHOT_EXAMPLES) == 6
    assert all(a != b for a, b in zip(invocations[0][2], invocations[1][2]))
    assert result["summary"] == dict(groups=4, rows=8, valid_pairs=3, difficulty_changes=2,
                                      tier_changes=1, fallback_rows=1, excluded_pairs=1)
    pairs = result["pairs"].set_index("group_id")
    assert pairs.loc["same-tier", "difficulty_changed"] is True
    assert pairs.loc["same-tier", "tier_changed"] is False
    assert pairs.loc["boundary", "tier_changed"] is True
    assert pairs.loc["stable", "difficulty_changed"] is False
    assert pairs.loc["error", "difficulty_changed"] is None
    error = result["observations"].query("status != 'ok'").iloc[0]
    assert error.difficulty is None and error.chosen_tier == 2 and error.parse_error
    assert result["metadata"]["generation_calls"] == 8


def test_reversed_fixture_is_id_joined_and_hash_stable():
    from examples import llm_paraphrase_stability_offline as h
    fixture = deepcopy(h.FIXTURE)
    first, reverse = h.run_example(fixture), h.run_example(tuple(reversed(fixture)))
    assert fixture == h.FIXTURE
    for key in ("observations", "pairs", "overhead"):
        pd.testing.assert_frame_equal(first[key], reverse[key])
    assert first["metadata"] == reverse["metadata"]
    assert first["summary"] == reverse["summary"]


def test_metadata_does_not_define_group_identity_or_decisions():
    from examples import llm_paraphrase_stability_offline as h
    schedule = {c.group_id: {"latency_s": 99, "input_tokens": 500} for c in h.FIXTURE}
    before = deepcopy(schedule)
    baseline, altered = h.run_example(), h.run_example(metadata=schedule)
    assert schedule == before
    for key in ("input_sha256", "group_identity_sha256"):
        assert baseline["metadata"][key] == altered["metadata"][key]
    assert baseline["metadata"]["schedule_sha256"] != altered["metadata"]["schedule_sha256"]
    assert baseline["summary"] == altered["summary"]
    cols = ["group_id", "variant_id", "difficulty", "chosen_tier", "status", "prompt_sha256"]
    pd.testing.assert_frame_equal(baseline["observations"][cols], altered["observations"][cols])
    rows = baseline["observations"]
    for _, group in rows.groupby("group_id"):
        assert group.iloc[0].prompt_sha256 != group.iloc[1].prompt_sha256
        for field in h.MEASUREMENTS:
            assert group.iloc[0][field] == group.iloc[1][field]
    costs = baseline["overhead"].query("measurement == 'cost_usd'")
    assert costs.unknown_count.tolist() == [4, 4]
    assert costs.strict_total.tolist() == [None, None]


@pytest.mark.parametrize("change", ["duplicate", "missing", "same-wording", "empty"])
def test_invalid_membership_rejected(change):
    from examples import llm_paraphrase_stability_offline as h
    cases = list(h.FIXTURE)
    if change == "duplicate":
        cases.append(cases[0])
    elif change == "missing":
        cases.pop()
    elif change == "same-wording":
        cases[1] = replace(cases[1], question=cases[0].question)
    else:
        cases = []
    with pytest.raises(ValueError):
        h.run_example(cases)


def test_finite_factory_detects_exhaustion_and_non_router_dispatch():
    from examples import llm_paraphrase_stability_offline as h
    case = h.FIXTURE[0]
    factory = h.FakeFactory([case], {case.group_id: {}})
    client = factory("flash")
    prompt = h.build_difficulty_prompt(case.question)
    assert client.generate(prompt)["text"] == case.response
    with pytest.raises(AssertionError):
        client.generate(prompt)
    with pytest.raises(AssertionError):
        factory("pro")
    assert factory.calls == 1 and len(factory.violations) == 2
