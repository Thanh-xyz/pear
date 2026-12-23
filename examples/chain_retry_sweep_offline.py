"""AP189: paired, locked-schedule retry-budget experiment; no network or real data."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math

import pandas as pd

from src.chains.chain import run_chain


CONFIGS = ("C2", "C2-mix")
BUDGETS = (0, 1, 2)
METRICS = ("input_tokens", "output_tokens", "thinking_tokens", "cost_usd", "latency_s")
# Scoring is intentionally outside the transport fixture and factory.
GOLD = {"immediate": "2", "repair": "4", "late_repair": "6", "stubborn": "8",
        "false_accept": "10", "malformed": "12", "empty": "14"}
LIMITATION = (
    "Locked synthetic schedules and artificial telemetry, not model accuracy, billing "
    "or measured wall-clock latency. Real provider prices unknown. No production budget selected."
)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def fixed_fixture():
    """Complete potential responses are fixed before ANY budget is executed."""
    specifications = (
        ("immediate", "1 + 1", ("2", "2", "2"), (True, True, True)),
        ("repair", "2 + 2", ("3", "4", "4"), (False, True, True)),
        ("late_repair", "3 + 3", ("5", "5", "6"), (False, False, True)),
        ("stubborn", "4 + 4", ("7", "7", "7"), (False, False, False)),
        ("false_accept", "5 + 5", ("9", "9", "9"), (True, True, True)),
        ("malformed", "6 + 6", ("11", "11", "11"), (None, None, None)),
        ("empty", "7 + 7", ("", "", ""), (False, False, False)),
    )
    cases = []
    for case_id, expression, answers, verdicts in specifications:
        schedule = {"analyze": [json.dumps(dict(dang_bai="cộng", kien_thuc=["cộng"],
                                                ke_hoach=["tính tổng"]), ensure_ascii=False)],
                    "solve": ["Đáp án: " + a if a else "" for a in answers],
                    "verify": [json.dumps(dict(hop_le=v, loi=f"kiểm tra lại {case_id}/{i}"),
                                          ensure_ascii=False) if v is not None else "not-json"
                               for i, v in enumerate(verdicts, 1)]}
        cases.append(dict(id=case_id, question=f"[AP189:{case_id}] Tính {expression}.",
                          schedule=schedule,
                          missing_telemetry=case_id in ("malformed", "empty")))
    return dict(version="AP189-v1", cases=cases)


class ScheduledFactory:
    """Reads only ID/prompt step and its precommitted response schedule, never budget/gold.

    Step occurrence indexes the schedule. Tier affects synthetic accounting only,
    never response text. A new factory is constructed for every paired run.
    """

    def __init__(self, case):
        self.case = deepcopy(case)
        self.counts = dict(analyze=0, solve=0, verify=0)
        self.ledger = []

    def __call__(self, tier):
        owner = self

        class Client:
            def generate(self, prompt):
                if owner.case["question"] not in prompt:
                    raise ValueError("wrong synthetic question")
                step = ("verify" if "Lời giải cần kiểm tra:\n" in prompt else
                        "solve" if "Phân tích & kế hoạch:\n" in prompt else "analyze")
                index = owner.counts[step]
                text = owner.case["schedule"][step][index]
                owner.counts[step] += 1
                # Arbitrary illustrative units, NOT provider pricing or a clock.
                response = dict(text=text, input_tokens=10, output_tokens=5,
                                thinking_tokens=1, cost_usd=0.003 if tier == "pro" else 0.001,
                                latency_s=0.3 if tier == "pro" else 0.1)
                if owner.case["missing_telemetry"] and step == "analyze":
                    response.update({m: None for m in METRICS})
                owner.ledger.append(dict(step=step, attempt=index + 1, tier=tier,
                                         prompt=prompt, response=deepcopy(response)))
                return response

        return Client()


def strict_sum(values):
    """Partial totals must not masquerade as complete cost/latency/usage."""
    return None if not values or any(v is None for v in values) else sum(values)


def reconcile(factory, result, config):
    ledger = factory.ledger
    assert result.total_calls == len(ledger) == len(result.traces)
    assert result.verify_loops == sum(c["step"] == "verify" for c in ledger)
    for call, trace in zip(ledger, result.traces):
        tier = "flash" if config == "C2-mix" and call["step"] != "solve" else "pro"
        assert (trace.step, trace.attempt, trace.tier, trace.text) == (
            call["step"], call["attempt"], tier, call["response"]["text"])
        assert call["tier"] == tier
        for metric in METRICS:
            assert getattr(trace, metric) == call["response"][metric]
    for metric in METRICS:
        expected = strict_sum([c["response"][metric] for c in ledger])
        actual = getattr(result, metric)
        assert actual is None if expected is None else math.isclose(actual, expected)
    solves = [c for c in ledger if c["step"] == "solve"]
    for previous, current in zip(solves, solves[1:]):
        feedback = json.loads(factory.case["schedule"]["verify"][previous["attempt"] - 1])["loi"]
        assert "Lưu ý sửa lỗi từ lần kiểm tra trước:\n" + feedback in current["prompt"]


def check_prefixes(runs):
    """Compare complete calls (including prompts, tiers and responses), not only counts."""
    checks = 0
    for case_id in sorted({r["id"] for r in runs}):
        for config in CONFIGS:
            paired = sorted((r for r in runs if r["id"] == case_id and r["config"] == config),
                            key=lambda r: r["budget"])
            for lower, higher in zip(paired, paired[1:]):
                assert lower["ledger"] == higher["ledger"][:len(lower["ledger"])]
                assert lower["result"]["traces"] == higher["result"]["traces"][:len(lower["ledger"])]
                checks += 1
    return checks


def run_example(fixture=None):
    fixture = fixed_fixture() if fixture is None else deepcopy(fixture)
    rows, runs = [], []
    for case in fixture["cases"]:
        for config in CONFIGS:
            for budget in BUDGETS:
                factory = ScheduledFactory(case)
                result = run_chain(case["question"], config=config, max_verify_retries=budget,
                                   client_factory=factory)
                reconcile(factory, result, config)
                errors = [t.error for t in result.traces if t.error]
                # C2 can stop on an unparseable/unknown verdict without assigning
                # a trace.error. Preserve traces verbatim; expose that unknown
                # separately as a harness diagnostic, never a false rejection.
                if result.verify_passed is None and not errors:
                    errors.append("harness_verify_unknown")
                # Missing/failed responses are not scored as incorrect answers.
                correct = None if errors or result.final_text is None else (
                    result.final_text == "Đáp án: " + GOLD[case["id"]])
                key = dict(id=case["id"], config=config, budget=budget)
                rows.append(dict(**key, correct=correct, verify_passed=result.verify_passed,
                                 errors=errors, total_calls=result.total_calls,
                                 verify_loops=result.verify_loops,
                                 **{m: getattr(result, m) for m in METRICS}))
                runs.append(dict(**key, ledger=factory.ledger, result=result.to_dict()))
    summaries = []
    table = pd.DataFrame(rows, dtype=object)
    for (config, budget), group in table.groupby(["config", "budget"], sort=True):
        valid = [v for v in group["correct"] if v is not None]
        latencies = [v for v in group["latency_s"] if v is not None]
        summaries.append(dict(config=config, budget=int(budget), n=len(group), scored=len(valid),
                              correct=sum(valid), accuracy=sum(valid) / len(valid) if valid else None,
                              total_calls=sum(group["total_calls"]),
                              mean_verify_loops=float(group["verify_loops"].mean()),
                              cost_usd=strict_sum(list(group["cost_usd"])),
                              cost_per_question=(strict_sum(list(group["cost_usd"])) / len(group)
                                                 if all(v is not None for v in group["cost_usd"]) else None),
                              latency_known=len(latencies),
                              latency_p50_known=float(pd.Series(latencies).quantile(.5)) if latencies else None,
                              latency_p95_known=float(pd.Series(latencies).quantile(.95)) if latencies else None,
                              latency_s=strict_sum(list(group["latency_s"]))))
    return dict(fixture=fixture, fixture_sha256=digest(fixture), scoring_sha256=digest(GOLD),
                limitation=LIMITATION, rows=rows, summaries=summaries, runs=runs,
                prefix_checks=check_prefixes(runs))


if __name__ == "__main__":
    payload = run_example()
    print(LIMITATION)
    print("fixture_sha256:", payload["fixture_sha256"])
    print(pd.DataFrame(payload["rows"], dtype=object).to_string(index=False, na_rep="unknown"))
    print(pd.DataFrame(payload["summaries"], dtype=object).to_string(index=False, na_rep="unknown"))
