"""Locked synthetic A/B schedules executed by the real run_chain runtime.

Run with .venv/bin/python -m examples.chain_mix_policy_offline (offline).
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math

import pandas as pd

from src.chains.chain import run_chain


METRICS = ("input_tokens", "output_tokens", "thinking_tokens", "cost_usd", "latency_s")
LIMITATION = (
    "Synthetic locked responses and metadata only; latency is not wall-clock, "
    "cost is not billing, Verify is not correctness. Real validation remains pending."
)
ANALYSIS = json.dumps({"dang_bai": "cộng", "kien_thuc": ["phép cộng"],
                       "ke_hoach": ["tính tổng"]}, ensure_ascii=False)


def fixed_fixture() -> dict:
    """Fresh fixed schedules, never selected using an observed runtime result."""
    def schedule(config, answers, verdicts):
        calls = []

        def add(step, attempt, text):
            tier = "flash" if config == "C2-mix" and step != "solve" else "pro"
            calls.append(dict(step=step, attempt=attempt, tier=tier, response=dict(
                text=text, input_tokens=20, output_tokens=10, thinking_tokens=2,
                cost_usd=.01 if tier == "flash" else .1,
                latency_s=.2 if tier == "flash" else 1.)))

        add("analyze", 1, ANALYSIS)
        for attempt, (answer, verdict) in enumerate(zip(answers, verdicts), 1):
            add("solve", attempt, "Đáp án: " + answer)
            add("verify", attempt, json.dumps({"hop_le": verdict,
                "loi": "" if verdict else f"Sửa phép cộng vòng {attempt}"}, ensure_ascii=False))
        return calls

    # Both configurations use the same questions and independent explicit gold.
    # Different lengths are deliberate locked scenarios, NOT measured model behavior.
    specs = [
        ("first_pass", "Tính 2 + 2.", "4", (["4"], [True]), (["4"], [True])),
        ("repair_once", "Tính 3 + 3.", "6", (["5", "6"], [False, True]),
         (["5", "6"], [False, True])),
        ("retry_exhausted", "Tính 4 + 4.", "8", (["8"] * 3, [False] * 3),
         (["7"] * 3, [False] * 3)),
        ("missing_telemetry", "Tính 5 + 5.", "10", (["10"], [True]),
         (["10"], [True])),
        ("mix_not_cheaper", "Tính 6 + 6.", "12", (["12"], [True]),
         (["11", "13", "13"], [False, False, True])),
    ]
    cases = [dict(id=id_, question=q, gold=gold, schedules={
        "C2": schedule("C2", *a), "C2-mix": schedule("C2-mix", *b)})
        for id_, q, gold, a, b in specs]
    for config in ("C2", "C2-mix"):
        for key in METRICS:
            cases[3]["schedules"][config][1]["response"].pop(key)
    return dict(version="chain-mix-synthetic-v1", max_verify_retries=2, cases=cases)


def fixture_hash(fixture: dict) -> str:
    return hashlib.sha256(json.dumps(fixture, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


class ScheduledFactory:
    """Fake transport records actual dispatch tier/prompt before returning metadata.

    Expected step/attempt comes from the schedule, not from ChainResult/trace.
    finish/reconcile run outside run_chain, whose transport exception guard can
    otherwise swallow assertion failures inside generate.
    """

    def __init__(self, question, schedule):
        self.question = question
        self.schedule = deepcopy(schedule)
        self.ledger = []
        self.factory_tiers = []

    def __call__(self, tier):
        self.factory_tiers.append(tier)
        owner = self

        class Client:
            def generate(self, prompt):
                index = len(owner.ledger)
                expected = owner.schedule[index]
                owner.ledger.append({**deepcopy(expected), "actual_tier": tier, "prompt": prompt})
                return deepcopy(expected["response"])

        return Client()

    def reconcile(self, result):
        assert len(self.ledger) == len(self.schedule) == result.total_calls == len(result.traces)
        assert self.factory_tiers == [call["tier"] for call in self.schedule]
        for index, (call, trace) in enumerate(zip(self.ledger, result.traces)):
            assert (trace.step, trace.attempt, trace.tier) == (
                call["step"], call["attempt"], call["tier"])
            assert call["actual_tier"] == call["tier"]
            assert self.question in call["prompt"]
            assert trace.text == call["response"]["text"]
            assert trace.error is None
            for key in METRICS:
                assert getattr(trace, key) == call["response"].get(key)
            if call["step"] == "verify":
                assert self.ledger[index - 1]["response"]["text"] in call["prompt"]
            if call["step"] == "solve" and call["attempt"] > 1:
                feedback = json.loads(self.ledger[index - 1]["response"]["text"])["loi"]
                assert feedback in call["prompt"]
        totals = {}
        for key in METRICS:
            values = [call["response"].get(key) for call in self.ledger]
            known = [value for value in values if value is not None]
            totals[key] = sum(known) if len(known) == len(values) else None
            totals[key + "_unknown_calls"] = len(values) - len(known)
            actual = getattr(result, key)
            if totals[key] is None:
                assert actual is None
            else:
                assert actual is not None and math.isclose(actual, totals[key], abs_tol=1e-12)
        return totals


def comparison_tables(payload):
    return (pd.DataFrame(payload["paired"], dtype=object),
            pd.DataFrame(payload["summary"], dtype=object))


def run_example() -> dict:
    fixture = fixed_fixture()
    rows, runs = [], []
    for case in fixture["cases"]:
        for config, schedule in case["schedules"].items():
            factory = ScheduledFactory(case["question"], schedule)
            result = run_chain(case["question"], config=config, solve_tier="pro",
                aux_tier="flash", max_verify_retries=fixture["max_verify_retries"],
                client_factory=factory)
            totals = factory.reconcile(result)
            # Exact synthetic answer contract; independent of Verify's verdict.
            correct = (None if result.final_text is None else
                       result.final_text == "Đáp án: " + case["gold"])
            rows.append(dict(id=case["id"], config=config, correct=correct,
                verify_passed=result.verify_passed, verify_loops=result.verify_loops,
                calls=result.total_calls, **totals))
            runs.append(dict(id=case["id"], config=config, ledger=factory.ledger,
                             result=result.to_dict()))
    paired = []
    for case in fixture["cases"]:
        a, b = [row for row in rows if row["id"] == case["id"]]
        pair = dict(id=case["id"], gold=case["gold"])
        for row in (a, b):
            pair.update({f"{row['config']}_{key}": value for key, value in row.items()
                         if key not in ("id", "config")})
        pair["mix_minus_c2_cost_usd"] = (None if a["cost_usd"] is None or b["cost_usd"] is None
                                            else b["cost_usd"] - a["cost_usd"])
        paired.append(pair)
    summary = []
    for config in ("C2", "C2-mix"):
        subset = [row for row in rows if row["config"] == config]
        latencies = [row["latency_s"] for row in subset if row["latency_s"] is not None]
        costs = [row["cost_usd"] for row in subset if row["cost_usd"] is not None]
        known_correct = [row["correct"] for row in subset if row["correct"] is not None]
        summary.append(dict(config=config, n=len(subset), accuracy=sum(known_correct) / len(known_correct)
            if known_correct else None, correctness_known_n=len(known_correct),
            correctness_unknown_n=len(subset) - len(known_correct),
            mean_cost_known_usd=sum(costs) / len(costs) if costs else None,
            cost_known_n=len(costs), cost_unknown_n=len(subset) - len(costs),
            synthetic_latency_p50_s=float(pd.Series(latencies).quantile(.5)) if latencies else None,
            synthetic_latency_p95_s=float(pd.Series(latencies).quantile(.95)) if latencies else None,
            latency_known_n=len(latencies), latency_unknown_n=len(subset) - len(latencies),
            verify_loops_total=sum(row["verify_loops"] for row in subset)))
    return dict(fixture_sha256=fixture_hash(fixture), limitation=LIMITATION,
                rows=rows, paired=paired, summary=summary, runs=runs)


if __name__ == "__main__":
    payload = run_example()
    print(payload["limitation"])
    print("fixture_sha256:", payload["fixture_sha256"])
    for table in comparison_tables(payload):
        print(table.to_string(index=False, na_rep="unknown"))
