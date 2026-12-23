"""AP203: locked-attempt synthetic Verify control; no live inference or grading."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math

import pandas as pd

from src.chains.chain import run_chain

SEED = 203
CONFIGS = ("C2", "C3")
ARMS = ("observed", "oracle")
FEEDBACK = "Kiểm tra lại phép cộng theo kế hoạch ban đầu."
ANALYSIS = {"dang_bai": "cộng", "kien_thuc": ["cộng số nguyên"],
            "ke_hoach": ["tính tổng hai số"]}
METRICS = ("input_tokens", "output_tokens", "thinking_tokens", "cost_usd", "latency_s")
LIMITATION = (
    "Synthetic oracle only, not real Verify evaluation. Attempt schedules ignore feedback; "
    "feedback is not removed or modified. Correctness grades Solve, not Tutor reasoning. "
    "Artificial unit-cost sensitivity is not billing; real pricing/cost unknown. "
    "No real questions, chain selection, or closure of the 20-hard-question milestone."
)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def fixed_fixture():
    # No gold/correctness reaches the observed factory. Answers are an attempt tape,
    # not a function of Verify feedback, even when the two arms stop differently.
    specs = [
        ("false_reject_harm", ["4", "5"], [False, True]),
        ("repair", ["3", "4"], [False, True]),
        ("false_accept", ["3", "4"], [True, True]),
        ("unknown", ["4", "4"], [None, True]),
        ("missing_solve", [None, "4"], [True, True]),
        ("verify_error", ["4", "4"], [True, True]),
        ("reject_exhausted", ["3", "3"], [False, False]),
    ]
    cases, scoring = [], {}
    for identity, answers, verdicts in specs:
        cases.append(dict(id=identity, question=f"[AP203:{identity}] Tính 2 + 2.",
                          solutions=[None if a is None else "Đáp án: " + a for a in answers],
                          observed_verdicts=verdicts,
                          verify_error=identity == "verify_error"))
        scoring[identity] = dict(gold="4", attempt_correctness=[
            None if a is None else a == "4" for a in answers])
    return dict(version="AP203-v1", seed=SEED, max_verify_retries=1,
                synthetic_call_cost_usd=0.001, cases=cases, scoring=scoring)


class ScheduleFactory:
    """Transport accepts only execution tapes, never the correctness oracle.

    The supplied verdict tape is precompiled before either chain is executed.
    Solve uses a local attempt counter, and deliberately never inspects feedback.
    """

    def __init__(self, case, verdicts, *, verify_error=False):
        self.question = case["question"]
        self.solutions = tuple(case["solutions"])
        self.verdicts = tuple(verdicts)
        self.verify_error = verify_error
        self.ledger = []
        self.attempt = 0

    def __call__(self, tier):
        owner = self

        class Client:
            def generate(self, prompt):
                if owner.question not in prompt:
                    raise ValueError("wrong question")
                error = None
                if "Lời giải cần kiểm tra:\n" in prompt:
                    step = "verify"
                    text = json.dumps({"hop_le": owner.verdicts[owner.attempt - 1],
                                       "loi": FEEDBACK}, ensure_ascii=False)
                    if owner.verify_error:
                        error = "synthetic_verify_failure"
                elif "Lời giải tham khảo đã kiểm tra:\n" in prompt:
                    step = "tutor"
                    text = owner.solutions[owner.attempt - 1]
                elif "Phân tích & kế hoạch:\n" in prompt:
                    step = "solve"
                    owner.attempt += 1
                    text = owner.solutions[owner.attempt - 1]
                else:
                    step = "analyze"
                    text = json.dumps(ANALYSIS, ensure_ascii=False)
                response = dict(text=text, error=error, input_tokens=11,
                                output_tokens=7, thinking_tokens=2,
                                cost_usd=None, latency_s=0.25)
                owner.ledger.append(dict(step=step, tier=tier, prompt=prompt,
                                         response=deepcopy(response)))
                return response

        return Client()


def reconcile(factory, result):
    """Cross-check actual chain trace, transport ledger, gate and totals."""
    calls, traces = factory.ledger, result.traces
    assert result.total_calls == len(calls) == len(traces)
    solves = verifies = 0
    for index, (call, trace) in enumerate(zip(calls, traces)):
        step = call["step"]
        solves += step == "solve"
        verifies += step == "verify"
        assert (trace.step, trace.tier) == (step, call["tier"])
        assert trace.attempt == (solves if step in ("solve", "verify") else 1)
        assert trace.text == (call["response"]["text"] or "")
        if step == "solve":
            assert call["response"]["text"] == factory.solutions[solves - 1]
            if solves > 1:
                assert FEEDBACK in call["prompt"]
        if step == "verify":
            assert calls[index - 1]["step"] == "solve"
            assert calls[index - 1]["response"]["text"] in call["prompt"]
        if step == "tutor":
            previous = traces[index - 1]
            assert previous.step == "verify" and previous.error is None
            assert previous.parsed_json["hop_le"] is True
            assert result.verify_passed is True
        for metric in METRICS:
            assert getattr(trace, metric) == call["response"][metric]
    assert result.verify_loops == verifies
    assert sum(t.step == "tutor" for t in traces) == int(
        result.config == "C3" and result.verify_passed is True)
    for metric in METRICS:
        values = [call["response"][metric] for call in calls]
        total = getattr(result, metric)
        if any(v is None for v in values):
            assert total is None
        else:
            assert math.isclose(total, sum(values), abs_tol=1e-12)


def score_run(case, scoring, config, arm, factory, result, unit_cost):
    attempts = scoring["attempt_correctness"]
    events = []
    for trace in result.traces:
        if trace.step != "verify":
            continue
        value = (trace.parsed_json or {}).get("hop_le")
        # C3's terminal policy annotation is not a transport failure.
        valid = trace.error in (None, "verify_failed", "verify_unknown")
        verdict = value if valid and type(value) is bool else None
        correct = attempts[trace.attempt - 1]
        events.append(dict(attempt=trace.attempt, correct=correct, verdict=verdict,
                           false_accept=verdict is True and correct is False,
                           false_reject=verdict is False and correct is True))
    solves = [t for t in result.traces if t.step == "solve"]
    last = solves[-1] if solves else None
    correctness = None if last is None or last.error else attempts[last.attempt - 1]
    return dict(id=case["id"], config=config, arm=arm,
                final_solve_correct=correctness,
                delivered_correct=correctness if result.verify_passed is True else None,
                verify_passed=result.verify_passed,
                false_accept=sum(e["false_accept"] for e in events),
                false_reject=sum(e["false_reject"] for e in events),
                unknown_verdict=sum(e["verdict"] is None for e in events),
                retries=max(0, len(solves) - 1), calls=result.total_calls,
                verify_rounds=result.verify_loops,
                cost_usd=result.cost_usd,
                synthetic_cost_usd=result.total_calls * unit_cost,
                latency_s=result.latency_s, events=events)


def run_example(fixture=None):
    fixture = fixed_fixture() if fixture is None else deepcopy(fixture)
    # Lock & validate independent scoring BEFORE execution, never from final outcomes.
    for case in fixture["cases"]:
        grade = fixture["scoring"][case["id"]]
        assert grade["attempt_correctness"] == [
            None if s is None else s == "Đáp án: " + grade["gold"]
            for s in case["solutions"]]
    input_hash = digest(fixture)
    rows, runs, pairs = [], [], []
    for case in fixture["cases"]:
        grade = fixture["scoring"][case["id"]]
        # Compile both verdict tapes before either run; observed uses only its tape.
        tapes = dict(observed=list(case["observed_verdicts"]),
                     oracle=list(grade["attempt_correctness"]))
        for config in CONFIGS:
            paired = {}
            ledgers = {}
            for arm in ARMS:
                factory = ScheduleFactory(case, tapes[arm],
                    verify_error=arm == "observed" and case["verify_error"])
                result = run_chain(case["question"], config=config,
                    max_verify_retries=fixture["max_verify_retries"], client_factory=factory)
                reconcile(factory, result)
                row = score_run(case, grade, config, arm, factory, result,
                                fixture["synthetic_call_cost_usd"])
                rows.append(row)
                paired[arm] = row
                ledgers[arm] = factory.ledger
                runs.append(dict(id=case["id"], config=config, arm=arm,
                                 ledger=factory.ledger, result=result.to_dict()))
            # Shared attempts must have byte-identical non-Verify inputs/outputs.
            for step in ("analyze", "solve"):
                left = [c for c in ledgers["observed"] if c["step"] == step]
                right = [c for c in ledgers["oracle"] if c["step"] == step]
                for a, b in zip(left, right):
                    assert a == b
            pair = dict(id=case["id"], config=config,
                        observed=paired["observed"], oracle=paired["oracle"])
            for metric in ("retries", "calls", "synthetic_cost_usd", "latency_s"):
                pair["delta_" + metric] = paired["observed"][metric] - paired["oracle"][metric]
            pair["delta_cost_usd"] = None
            pairs.append(pair)
    assert digest(fixture) == input_hash
    return dict(seed=fixture["seed"], fixture=fixture, fixture_sha256=input_hash,
                scoring_sha256=digest(fixture["scoring"]), limitation=LIMITATION,
                delta_direction="observed minus oracle", rows=rows, pairs=pairs, runs=runs)


if __name__ == "__main__":
    payload = run_example()
    print(payload["limitation"])
    print("seed:", payload["seed"], "fixture_sha256:", payload["fixture_sha256"])
    print(pd.json_normalize(payload["pairs"]).to_string(index=False, na_rep="unknown"))
