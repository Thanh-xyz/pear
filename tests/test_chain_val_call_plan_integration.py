"""Compare AP9403 fresh-run budgets with generate calls, not HTTP attempts."""

import json
from collections import Counter

import pytest

from scripts import plan_chain_val_calls as planner
from scripts import run_chains as runner


class RecordingClient:
    analysis = runner.chain_engine._load_prompt("analyze.txt")

    def __init__(self, tier, rows, accept, calls):
        self.tier = tier
        self.rows = rows
        self.accept = accept
        self.calls = calls

    def generate(self, prompt):
        # Identify the step from the request, independently of the plan and trace.
        row, = [r for r in self.rows if r["question"] in prompt]
        question = row["question"]
        text = "fake-solution:" + row["id"]
        if prompt == self.analysis.replace("{question}", question):
            step = "analyze"
            text = '{"dang_bai":"fake-analysis","kien_thuc":["mock"],"ke_hoach":["mock"]}'
        elif text in prompt:
            step = "verify"
            text = json.dumps({"hop_le": self.accept, "loi": "" if self.accept else "redo"})
        elif "fake-analysis" in prompt:
            step = "solve"
        elif prompt == runner.chain_engine._ZERO_SHOT_PROMPT.replace("{question}", question):
            step = "solve_zero_shot"
        elif prompt == runner.chain_engine._COT_PROMPT.replace("{question}", question):
            step = "solve_cot"
        else:
            pytest.fail("unrecognized chain request")
        self.calls.append((row["id"], step, self.tier))
        return {"text": text}


def assert_counts(calls, expected):
    assert len(calls) == expected["logical_calls"]
    assert dict(Counter(step for _, step, _ in calls)) == expected["by_step"]
    assert dict(Counter(tier for _, _, tier in calls)) == expected["by_tier"]


@pytest.mark.parametrize("retries", [0, 2])
@pytest.mark.parametrize("scenario,accept", [("verify_first_pass", True), ("all_verify_retries", False)])
def test_ap9403_call_plan(tmp_path, monkeypatch, retries, scenario, accept):
    def forbidden(*args, **kwargs):
        pytest.fail("real client forbidden")

    monkeypatch.setattr(runner, "_default_client_factory", forbidden)
    monkeypatch.setattr(runner.chain_engine, "_default_client_factory", forbidden)
    plan = planner.plan(retries)  # validates the pinned manifest and questions hash
    expected = plan["scenarios"][scenario]
    assert plan["transport_retries_included"] is False and plan["transport_attempts"] is None
    assert expected["tokens"] is None and expected["cost_usd"] is None
    rows = [json.loads(line) for line in (planner.PACKET / "questions.jsonl").read_bytes().splitlines()]
    ids = {row["id"] for row in rows}
    assert len(ids) == len(rows) == 22
    assert set(expected["configs"]) == {"C0", "C1", "C2", "C2-mix"}
    all_calls = []
    for config, budget in expected["configs"].items():
        calls = []

        def factory(tier):
            return RecordingClient(tier, rows, accept, calls)

        records = runner.run_chains_batch(
            rows, configs=[config], output_jsonl=tmp_path / f"{config}.jsonl",
            client_factory=factory, grader=lambda text, gold: None,
            max_verify_retries=retries, execution_identity={"fake_verify": accept},
        )
        assert {r["id"] for r in records} == ids
        assert all(r["error"] is None and r["cost_usd"] is None for r in records)
        assert_counts(calls, budget)
        assert {(step, tier) for _, step, tier in calls} == set(budget["step_tiers"].items())
        for _, step, tier in calls:
            auxiliary = config == "C2-mix" and step in ("analyze", "verify")
            assert tier == ("flash" if auxiliary else "pro")
        if config in ("C2", "C2-mix"):
            assert all(r["verify_passed"] is accept for r in records)
            for step in ("analyze", "solve", "verify"):
                counts = Counter(key for key, name, _ in calls if name == step)
                count = 1 if step == "analyze" else expected["solve_verify_rounds"]
                assert counts == dict.fromkeys(ids, count)
        all_calls.extend(calls)
    assert_counts(all_calls, expected)
