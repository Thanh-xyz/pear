"""Run locked hint/full C3 schedules through the real chain, without API clients."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math

import pandas as pd

from src.chains.chain import run_chain


METRICS = ("input_tokens", "output_tokens", "thinking_tokens", "cost_usd", "latency_s")
MODES = ("hint", "full")
LIMITATION = (
    "Synthetic responses/telemetry only: no evidence of pedagogy, answer hiding on real data, "
    "model correctness, billing or wall-clock performance. No API, judge or grading packet."
)


def fixture_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def fixed_fixture():
    """Return fresh schedules fixed before observing either mode's execution."""
    cases = []
    specs = (("first_pass", "2 + 2", (True,)),
             ("repair_once", "3 + 3", (False, True)),
             ("retry_exhausted", "4 + 4", (False, False)),
             ("unknown_telemetry", "5 + 5", (True,)))
    for question_id, expression, verdicts in specs:
        pre = []

        def call(step, attempt, text, mode=None):
            return dict(step=step, attempt=attempt, tier="pro", response=dict(
                text=text, input_tokens=20, output_tokens=8 if mode != "full" else 16,
                thinking_tokens=2, cost_usd=.01 if mode != "full" else .02,
                latency_s=.25 if mode != "full" else .5))

        pre.append(call("analyze", 1, json.dumps(dict(dang_bai="cộng",
            kien_thuc=["phép cộng"], ke_hoach=["tính tổng"]), ensure_ascii=False)))
        for attempt, passed in enumerate(verdicts, 1):
            pre.append(call("solve", attempt, f"Lời giải giả {question_id} vòng {attempt}."))
            pre.append(call("verify", attempt, json.dumps(dict(hop_le=passed,
                loi="" if passed else f"FEEDBACK_{question_id}_{attempt}"))))
        tutors = {mode: call("tutor", 1, f"TUTOR_{mode}_{question_id}: " + (
            "Em sẽ bắt đầu phép cộng thế nào?" if mode == "hint" else "Các bước và đáp án giả."), mode)
            for mode in MODES}
        if question_id == "unknown_telemetry":
            pre[1]["response"]["cost_usd"] = None
            for tutor in tutors.values():
                tutor["response"]["thinking_tokens"] = None
        cases.append(dict(question_id=question_id, question=f"Tính {expression}.",
                          pre_tutor=pre, tutors=tutors, verify_passed=verdicts[-1]))
    return dict(version="c3-mode-pair-v1", max_verify_retries=1, cases=cases)


class ScheduledFactory:
    """Independent per-branch transport; no fallback or shared response cursor."""

    def __init__(self, schedule):
        self.schedule = deepcopy(schedule)
        self.ledger = []
        self.tiers = []

    def __call__(self, tier):
        self.tiers.append(tier)
        owner = self

        class Client:
            def generate(self, prompt):
                expected = owner.schedule[len(owner.ledger)]
                owner.ledger.append(dict(**deepcopy(expected), actual_tier=tier, prompt=prompt))
                return deepcopy(expected["response"])

        return Client()

    def reconcile(self, result, question, mode):
        # Outside run_chain: its transport guards must not swallow failed checks.
        assert len(self.ledger) == len(self.schedule) == len(result.traces) == result.total_calls
        assert self.tiers == [entry["tier"] for entry in self.schedule]
        for index, (entry, trace) in enumerate(zip(self.ledger, result.traces)):
            assert (trace.step, trace.attempt, trace.tier) == (
                entry["step"], entry["attempt"], entry["tier"])
            assert entry["actual_tier"] == entry["tier"]
            assert question in entry["prompt"]
            assert trace.text == entry["response"]["text"]
            assert trace.error is None or (trace.step == "verify" and trace.error == "verify_failed")
            for metric in METRICS:
                assert getattr(trace, metric) == entry["response"].get(metric)
            if trace.step == "verify":
                assert self.ledger[index - 1]["response"]["text"] in entry["prompt"]
            if trace.step == "solve" and trace.attempt > 1:
                feedback = json.loads(self.ledger[index - 1]["response"]["text"])["loi"]
                assert feedback in entry["prompt"]
            if trace.step == "tutor":
                assert f"Chế độ hiện tại: {mode}" in entry["prompt"]
                assert result.solved_text in entry["prompt"]
            assert "TUTOR_" not in entry["prompt"]
        total = account(result.traces)
        for metric in METRICS:
            expected, actual = total[metric], getattr(result, metric)
            assert actual is None if expected is None else (
                actual is not None and math.isclose(actual, expected, abs_tol=1e-12))


def account(traces):
    """Strict per-field totals; absent Tutor is structural zero, not missing data."""
    totals = dict(calls=len(traces))
    for metric in METRICS:
        values = [getattr(trace, metric) for trace in traces]
        totals[metric] = None if any(value is None for value in values) else sum(values)
        totals[metric + "_unknown_calls"] = sum(value is None for value in values)
    return totals


def accounting_table(payload):
    # object dtype preserves None rather than coercing it to NaN.
    return pd.DataFrame(payload["accounting"], dtype=object)


def run_example():
    fixture = fixed_fixture()
    runs, rows, pairs = [], [], []
    for case in fixture["cases"]:
        branches = []
        for mode in MODES:
            schedule = deepcopy(case["pre_tutor"])
            if case["verify_passed"]:
                schedule.append(deepcopy(case["tutors"][mode]))
            factory = ScheduledFactory(schedule)
            result = run_chain(case["question"], config="C3", tutor_mode=mode,
                max_verify_retries=fixture["max_verify_retries"], client_factory=factory)
            factory.reconcile(result, case["question"], mode)
            assert result.verify_passed is case["verify_passed"]
            before = [trace for trace in result.traces if trace.step != "tutor"]
            tutor = [trace for trace in result.traces if trace.step == "tutor"]
            assert len(tutor) == int(case["verify_passed"])
            success = result.verify_passed is True and bool(tutor) and result.tutor_mode == mode
            if not success:
                assert result.tutor_mode is None
                assert result.final_text != result.solved_text
            for stage, traces in (("pre_tutor", before), ("tutor", tutor), ("total", result.traces)):
                rows.append(dict(question_id=case["question_id"], mode=mode, stage=stage,
                                 **account(traces)))
            run = dict(question_id=case["question_id"], mode=mode, success=success,
                # Runtime emits a diagnostic string on Verify failure; do not expose it as an answer.
                final_text=result.final_text if success else None,
                diagnostic_text=None if success else result.final_text,
                result=result.to_dict(), ledger=factory.ledger)
            runs.append(run)
            branches.append(run)
        a, b = branches
        pre_a = [t for t in a["result"]["traces"] if t["step"] != "tutor"]
        pre_b = [t for t in b["result"]["traces"] if t["step"] != "tutor"]
        ledger_a = [entry for entry in a["ledger"] if entry["step"] != "tutor"]
        ledger_b = [entry for entry in b["ledger"] if entry["step"] != "tutor"]
        assert pre_a == pre_b and ledger_a == ledger_b
        pairs.append(dict(question_id=case["question_id"], pre_tutor_equal=True,
                          pre_tutor_sha256=fixture_hash(pre_a)))
    return dict(fixture_sha256=fixture_hash(fixture), limitation=LIMITATION,
                pairs=pairs, runs=runs, accounting=rows)


if __name__ == "__main__":
    payload = run_example()
    print(payload["limitation"])
    print("fixture_sha256:", payload["fixture_sha256"])
    print(accounting_table(payload).to_string(index=False, na_rep="unknown"))
