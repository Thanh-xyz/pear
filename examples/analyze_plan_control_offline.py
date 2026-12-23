"""AP193: content-dependent Analyze -> Solve control, entirely synthetic/offline."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import re

import pandas as pd

from src.chains.chain import run_chain


CONFIGS = ("C2", "C2-mix")
CONDITIONS = ("useful", "neutral", "wrong")
METRICS = ("input_tokens", "output_tokens", "thinking_tokens", "cost_usd", "latency_s")
# Locked before any run; Verify is deliberately NOT a correctness oracle.
VERIFY_SCHEDULE = (
    {"hop_le": False, "loi": "Kiểm tra lại phép tính theo kế hoạch đã nhận."},
    {"hop_le": True, "loi": ""},
)
PLANS = {
    "useful": ["Cộng hai số trong đề bài."],
    "neutral": ["Đọc lại hai số trong đề bài."],
    "wrong": ["Lấy số thứ nhất trừ số thứ hai trong đề bài."],
}
# The transport gets neither this table nor case IDs; scoring occurs after execution.
GOLD = {"sum-a": "5", "sum-b": "11", "sum-c": "13", "sum-d": "17"}
LIMITATION = (
    "Synthetic plan-transmission control, not real-model quality evidence. "
    "Verify is locked false/true independently of correctness. Token counts are "
    "artificial fixtures; real usage, prices and latency are unknown."
)


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode()).hexdigest()


def fixed_fixture():
    return {"version": "AP193-v1", "max_verify_retries": 1,
            "solve_tier": "pro", "aux_tier": "flash",
            "verify_schedule": deepcopy(VERIFY_SCHEDULE),
            "plans": deepcopy(PLANS),
            "cases": [
                {"id": "sum-a", "question": "Tính 2 + 3."},
                {"id": "sum-b", "question": "Tính 4 + 7."},
                {"id": "sum-c", "question": "Tính 5 + 8."},
                {"id": "sum-d", "question": "Tính 6 + 11."},
            ]}


def analysis_for(plan):
    return {"dang_bai": "số học", "kien_thuc": ["phép tính hai số"],
            "ke_hoach": deepcopy(plan)}


def read_analysis(prompt):
    tail = prompt.split("Phân tích & kế hoạch:\n", 1)[1]
    return json.JSONDecoder().raw_decode(tail)[0]


class PlanFactory:
    """Only receives Analyze JSON; Solve reads the actual rendered prompt.

    No gold, ID, condition label, result or question lookup is available on the
    instance. Neutral rule returns the first operand (an incomplete fallback).
    Retry feedback is recorded but intentionally does not change the Solve rule.
    """

    def __init__(self, analysis):
        self.analysis = deepcopy(analysis)
        self.ledger = []

    def __call__(self, tier):
        owner = self

        class Client:
            def generate(self, prompt):
                if "Lời giải cần kiểm tra:\n" in prompt:
                    step = "verify"
                    attempt = 1 + sum(c["step"] == step for c in owner.ledger)
                    text = json.dumps(VERIFY_SCHEDULE[attempt - 1], ensure_ascii=False)
                elif "Phân tích & kế hoạch:\n" in prompt:
                    step = "solve"
                    attempt = 1 + sum(c["step"] == step for c in owner.ledger)
                    question = prompt.split("Đề bài:\n", 1)[1].split(
                        "\n\nPhân tích & kế hoạch:", 1)[0]
                    match = re.fullmatch(r"Tính (\d+) \+ (\d+)\.", question)
                    if match is None:
                        raise ValueError("unsupported synthetic question")
                    a, b = map(int, match.groups())
                    plan = read_analysis(prompt)["ke_hoach"]
                    if plan == ["Cộng hai số trong đề bài."]:
                        answer = a + b
                    elif plan == ["Lấy số thứ nhất trừ số thứ hai trong đề bài."]:
                        answer = a - b
                    elif plan == ["Đọc lại hai số trong đề bài."]:
                        answer = a
                    else:
                        raise ValueError("unsupported synthetic plan")
                    text = f"Đáp án: {answer}"
                else:
                    step, attempt = "analyze", 1
                    text = json.dumps(owner.analysis, ensure_ascii=False)
                response = dict(text=text, input_tokens=11, output_tokens=7,
                                thinking_tokens=None, cost_usd=None, latency_s=None)
                owner.ledger.append(dict(step=step, tier=tier, attempt=attempt,
                                         prompt=prompt, response=deepcopy(response)))
                return response

        return Client()


def reconcile(question, config, analysis, ledger, result):
    """Check every transport response/measurement against production trace."""
    expected = [("analyze", 1), ("solve", 1), ("verify", 1),
                ("solve", 2), ("verify", 2)]
    assert result.question == question
    assert result.total_calls == len(ledger) == len(result.traces) == 5
    assert result.verify_loops == 2 and result.verify_passed is True
    serialized = json.dumps(analysis, ensure_ascii=False)
    for index, (call, trace, (step, attempt)) in enumerate(zip(ledger, result.traces, expected)):
        tier = "flash" if config == "C2-mix" and step != "solve" else "pro"
        assert (call["step"], call["tier"], call["attempt"]) == (step, tier, attempt)
        assert (trace.step, trace.tier, trace.attempt) == (step, tier, attempt)
        assert trace.error is None and trace.text == call["response"]["text"]
        assert question in call["prompt"]
        for metric in METRICS:
            assert getattr(trace, metric) == call["response"][metric]
        if step == "analyze":
            assert trace.parsed_json == analysis
        if step == "solve":
            assert serialized in call["prompt"] and read_analysis(call["prompt"]) == analysis
            marker = "Lưu ý sửa lỗi từ lần kiểm tra trước:\n"
            if attempt == 1:
                assert marker not in call["prompt"]
            else:
                feedback = json.loads(ledger[index - 1]["response"]["text"])["loi"]
                assert feedback == VERIFY_SCHEDULE[0]["loi"]
                assert call["prompt"].count(marker + feedback) == 1
        if step == "verify":
            assert trace.parsed_json == VERIFY_SCHEDULE[attempt - 1]
            solution = call["prompt"].split("Lời giải cần kiểm tra:\n", 1)[1].strip()
            assert solution == ledger[index - 1]["response"]["text"]
    assert result.final_text == result.solved_text == ledger[3]["response"]["text"]
    for metric in METRICS:
        values = [c["response"][metric] for c in ledger]
        assert getattr(result, metric) == (None if any(v is None for v in values) else sum(values))


def run_example(conditions=CONDITIONS):
    if len(conditions) != 3 or set(conditions) != set(CONDITIONS):
        raise ValueError("run exactly the three plan conditions")
    fixture = fixed_fixture()
    rows, runs = [], []
    for case in fixture["cases"]:
        for config in CONFIGS:
            for condition in conditions:
                analysis = analysis_for(fixture["plans"][condition])
                factory = PlanFactory(analysis)
                result = run_chain(case["question"], config=config,
                                   solve_tier=fixture["solve_tier"], aux_tier=fixture["aux_tier"],
                                   max_verify_retries=fixture["max_verify_retries"],
                                   client_factory=factory)
                reconcile(case["question"], config, analysis, factory.ledger, result)
                rows.append(dict(id=case["id"], question=case["question"], config=config,
                                 condition=condition, calls=result.total_calls,
                                 verify_outcomes=[False, True], verify_passed=result.verify_passed,
                                 answer=result.final_text,
                                 correct=result.final_text == "Đáp án: " + GOLD[case["id"]],
                                 **{m: getattr(result, m) for m in METRICS}))
                runs.append(dict(id=case["id"], config=config, condition=condition,
                                 ledger=factory.ledger, result=result.to_dict()))
    paired = []
    for case in fixture["cases"]:
        for config in CONFIGS:
            group = {r["condition"]: r for r in rows if r["id"] == case["id"] and r["config"] == config}
            paired.append(dict(id=case["id"], question=case["question"], config=config,
                               **{f"{c}_{key}": group[c][key] for c in CONDITIONS
                                  for key in ("calls", "verify_outcomes", "correct", "answer")}))
    return dict(fixture=fixture, fixture_sha256=digest(fixture), scoring_sha256=digest(GOLD),
                limitation=LIMITATION, rows=rows, paired_rows=paired, runs=runs)


if __name__ == "__main__":
    payload = run_example()
    print(payload["limitation"])
    print("fixture_sha256:", payload["fixture_sha256"])
    print(pd.DataFrame(payload["paired_rows"], dtype=object).to_string(index=False))
