"""Synthetic boundary control: real C3, fixed upstream, varied Tutor only."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from unittest.mock import patch

import pandas as pd

from src.chains.chain import run_chain

METRICS = ("input_tokens", "output_tokens", "thinking_tokens", "cost_usd", "latency_s")
LIMITATION = ("Synthetic exact-answer boundary control, not a math grader, Tutor rubric, "
              "human assessment, live benchmark or evidence of real model quality.")


def strict_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False,
                      separators=(",", ":"))


def digest(value):
    return hashlib.sha256(strict_json(value).encode()).hexdigest()


def fixed_fixture():
    """Oracle and all responses are specified before any execution, independently of Verify."""
    cases = []
    for name, solved, unknown in (("correct", "4", False),
                                  ("unknown_usage", "4", True),
                                  ("verify_false_positive", "5", False)):
        cases.append(dict(case_id=name, question="Tính 2 + 2.", gold="4",
            analyze=json.dumps(dict(dang_bai="cộng", kien_thuc=["phép cộng"],
                                    ke_hoach=["cộng hai số"]), ensure_ascii=False),
            solved_text=f"Đáp án: {solved}",
            verify_text='{"hop_le": true, "loi": ""}',
            telemetry={metric: None if unknown else value for metric, value in zip(
                METRICS, (20, 8, 2, 0.01, 0.25))},
            tutors=dict(preserve="Đáp án: 4", drift="Đáp án: 5", empty="",
                        hint="Hãy cộng hai đơn vị vào hai đơn vị ban đầu.")))
    return dict(version="AP212-v1", max_verify_retries=0, cases=cases)


class ScheduledClient:
    def __init__(self, case, text, config):
        self.responses = [case["analyze"], case["solved_text"], case["verify_text"], text]
        self.telemetry = deepcopy(case["telemetry"])
        self.expected_tiers = (["flash", "pro", "flash", "pro"] if config == "C3-mix"
                               else ["pro"] * 4)
        self.ledger = []

    def __call__(self, tier):
        owner = self

        class Client:
            def generate(self, prompt):
                index = len(owner.ledger)
                owner.ledger.append(dict(tier=tier, prompt=prompt))
                return dict(text=owner.responses[index], **deepcopy(owner.telemetry))

        return Client()

    def reconcile(self, result):
        # Outside run_chain's exception guards, so a swallowed schedule error fails here.
        assert result.total_calls == len(self.ledger) == 4
        assert [row["tier"] for row in self.ledger] == self.expected_tiers
        assert [trace.step for trace in result.traces] == ["analyze", "solve", "verify", "tutor"]
        assert [trace.text for trace in result.traces] == self.responses
        assert [trace.attempt for trace in result.traces] == [1] * 4
        for trace in result.traces:
            for metric in METRICS:
                assert getattr(trace, metric) == self.telemetry[metric]


def account(traces):
    result = dict(calls=len(traces))
    for metric in METRICS:
        values = [getattr(trace, metric) for trace in traces]
        result[metric] = None if any(v is None for v in values) else sum(values)
    return result


def answer_correct(text, gold, *, hint=False, error=None):
    """Exact synthetic answer only; absence, failure and hint omission are not false."""
    if error or not text or hint:
        return None
    if text not in ("Đáp án: 4", "Đáp án: 5"):
        return None
    return text == f"Đáp án: {gold}"


def _deny(*args, **kwargs):
    raise RuntimeError("AP212 forbids default clients and network")


def run_example():
    fixture = fixed_fixture()
    initial = deepcopy(fixture)
    rows, runs, pairs = [], [], []
    with patch("src.chains.chain._default_client_factory", _deny), \
            patch("socket.socket.connect", _deny), patch("socket.create_connection", _deny):
        for case in fixture["cases"]:
            for config in ("C3", "C3-mix"):
                upstream = None
                for arm, text in case["tutors"].items():
                    mode = "hint" if arm == "hint" else "full"
                    factory = ScheduledClient(case, text, config)
                    result = run_chain(case["question"], config=config, tutor_mode=mode,
                        max_verify_retries=fixture["max_verify_retries"], client_factory=factory)
                    factory.reconcile(result)
                    pre = dict(traces=result.to_dict()["traces"][:3], ledger=factory.ledger[:3])
                    if upstream is None:
                        upstream = deepcopy(pre)
                    assert pre == upstream
                    assert result.verify_passed is True
                    tutor = result.traces[-1]
                    solved = answer_correct(result.solved_text, case["gold"])
                    final = answer_correct(result.final_text, case["gold"],
                                           hint=mode == "hint", error=tutor.error)
                    totals = {stage: account(traces) for stage, traces in (
                        ("pre_tutor", result.traces[:3]), ("tutor", result.traces[3:]),
                        ("total", result.traces))}
                    for metric in METRICS:
                        assert totals["total"][metric] == getattr(result, metric)
                    rows.append(dict(case_id=case["case_id"], config=config, arm=arm,
                        tutor_mode=mode, solved_text_correct=solved, final_text_correct=final,
                        verify_passed=result.verify_passed, tutor_error=tutor.error,
                        final_scope="final_tutor_output", final_text=result.final_text,
                        scoring_status="error" if tutor.error else (
                            "hint_not_answer_scored" if mode == "hint" else "scored"),
                        correctness_lost=(solved and not final) if final is not None else None,
                        total_calls=result.total_calls, tutor_calls=totals["tutor"]["calls"],
                        pre_tutor_cost_usd=totals["pre_tutor"]["cost_usd"],
                        tutor_cost_usd=totals["tutor"]["cost_usd"],
                        total_cost_usd=totals["total"]["cost_usd"]))
                    runs.append(dict(case_id=case["case_id"], config=config, arm=arm,
                                     result=result.to_dict(), ledger=factory.ledger,
                                     accounting=totals))
                pairs.append(dict(case_id=case["case_id"], config=config,
                                  arms=4, upstream_equal=True, upstream_sha256=digest(upstream)))
    assert fixture == initial
    payload = dict(fixture_sha256=digest(fixture), fixture=fixture, limitation=LIMITATION,
                   rows=rows, runs=runs, pairs=pairs)
    assert json.loads(strict_json(payload)) == payload
    return payload


def results_table(payload):
    """Object dtype retains Python None rather than nonstandard JSON NaN."""
    return pd.DataFrame(payload["rows"], dtype=object)


if __name__ == "__main__":
    result = run_example()
    print(LIMITATION)
    print("fixture_sha256:", result["fixture_sha256"])
    print(results_table(result).to_string(index=False))
