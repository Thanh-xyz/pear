"""AP179: prompt-dependent synthetic feedback mechanism, never a model benchmark."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math

import pandas as pd

from src.chains.chain import run_chain


CONFIGS = ("C2", "C2-mix")
ARMS = ("responsive", "ignore_feedback")
METRICS = ("input_tokens", "output_tokens", "thinking_tokens", "cost_usd", "latency_s")
# Independent scoring table: the fake transport never consults this table.
GOLD = {"repair": "6", "stubborn": "8", "unknown": "10"}
LIMITATION = (
    "Locked synthetic rules only. Both arms receive feedback; the negative control "
    "ignores it. This is not a feedback-removal experiment or causal evidence on real "
    "models. Telemetry is synthetic, not billing or measured latency; real prices unknown."
)


def fixed_fixture():
    return {"version": "AP179-v1", "max_verify_retries": 1, "cases": [
        {"id": "repair", "question": "[AP179:repair] Tính 3 + 3.",
         "initial": "5", "replacement": "6", "repairable": True,
         "feedback": "AP179_REPAIR: 3 + 3 bằng 6, không phải 5."},
        {"id": "stubborn", "question": "[AP179:stubborn] Tính 4 + 4.",
         "initial": "7", "replacement": "8", "repairable": False,
         "feedback": "AP179_STUBBORN: 4 + 4 bằng 8, không phải 7."},
        {"id": "unknown", "question": "[AP179:unknown] Tính 5 + 5.",
         "initial": "9", "replacement": "10", "repairable": False,
         "feedback": "AP179_UNKNOWN: chưa quyết định."},
    ]}


def fixture_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(",", ":")).encode()).hexdigest()


class RuleFactory:
    """Rules fixed before execution; outputs depend on ID, prompt and arm only.

    Ledger validation happens outside run_chain (transport guards catch errors).
    No reading of runtime results or correctness table to choose a response.
    """

    def __init__(self, case, arm):
        if arm not in ARMS:
            raise ValueError("unknown synthetic arm")
        self.case, self.arm = deepcopy(case), arm
        self.ledger = []

    def __call__(self, tier):
        owner = self

        class Client:
            def generate(self, prompt):
                c = owner.case
                if c["question"] not in prompt:
                    raise ValueError("wrong synthetic ID/question")
                if "Lời giải cần kiểm tra:\n" in prompt:
                    step = "verify"
                    solution = prompt.split("Lời giải cần kiểm tra:\n", 1)[1].strip()
                    if c["id"] == "unknown":
                        text = '{"hop_le": null, "loi": "chưa quyết định"}'
                    else:
                        accepted = c["id"] == "repair" and solution == "Đáp án: 6"
                        text = json.dumps({"hop_le": accepted,
                                           "loi": "" if accepted else c["feedback"]},
                                          ensure_ascii=False)
                elif "Phân tích & kế hoạch:\n" in prompt:
                    step = "solve"
                    use_feedback = (owner.arm == "responsive" and c["repairable"]
                                    and c["feedback"] in prompt)
                    text = "Đáp án: " + (c["replacement"] if use_feedback else c["initial"])
                else:
                    step = "analyze"
                    text = json.dumps({"dang_bai": "cộng", "kien_thuc": ["cộng"],
                                       "ke_hoach": ["tính tổng"]}, ensure_ascii=False)
                # Explicit artificial measurements, independent of real provider prices.
                response = dict(text=text, input_tokens=11, output_tokens=7,
                                thinking_tokens=2, cost_usd=None, latency_s=0.25)
                owner.ledger.append(dict(step=step, tier=tier, prompt=prompt,
                                         response=deepcopy(response)))
                return response

        return Client()


def reconcile(case, config, factory, result):
    calls = factory.ledger
    expected_steps = ["analyze", "solve", "verify"]
    if case["id"] != "unknown":
        expected_steps += ["solve", "verify"]
    assert [c["step"] for c in calls] == expected_steps
    assert result.total_calls == len(calls) == len(result.traces)
    assert result.verify_loops == (1 if case["id"] == "unknown" else 2)
    for index, (call, trace) in enumerate(zip(calls, result.traces)):
        step = call["step"]
        tier = "flash" if config == "C2-mix" and step != "solve" else "pro"
        assert (trace.step, trace.tier, trace.attempt) == (step, tier, 2 if index >= 3 else 1)
        assert call["tier"] == tier and trace.error is None
        assert trace.text == call["response"]["text"]
        for metric in METRICS:
            assert getattr(trace, metric) == call["response"][metric]
        if step == "verify":
            assert calls[index - 1]["response"]["text"] in call["prompt"]
    solves = [c for c in calls if c["step"] == "solve"]
    assert case["feedback"] not in solves[0]["prompt"]
    if len(solves) == 2:
        feedback = json.loads(calls[2]["response"]["text"])["loi"]
        assert feedback == case["feedback"]
        assert solves[1]["prompt"].count(feedback) == 1
        assert "Lưu ý sửa lỗi từ lần kiểm tra trước:\n" + feedback in solves[1]["prompt"]
    for metric in METRICS:
        values = [c["response"][metric] for c in calls]
        actual = getattr(result, metric)
        if any(v is None for v in values):
            assert actual is None
        else:
            assert math.isclose(actual, sum(values), abs_tol=1e-12)


def run_example(fixture=None):
    fixture = fixed_fixture() if fixture is None else deepcopy(fixture)
    runs, rows = [], []
    for case in fixture["cases"]:
        for config in CONFIGS:
            for arm in ARMS:
                factory = RuleFactory(case, arm)
                result = run_chain(case["question"], config=config,
                                   max_verify_retries=fixture["max_verify_retries"],
                                   client_factory=factory)
                reconcile(case, config, factory, result)
                solves = [c for c in factory.ledger if c["step"] == "solve"]
                first_verdict = result.traces[2].parsed_json or {}
                rows.append(dict(id=case["id"], config=config, arm=arm,
                    error_detected=first_verdict.get("hop_le") is False,
                    feedback_delivered=len(solves) == 2 and case["feedback"] in solves[1]["prompt"],
                    answer_changed=solves[0]["response"]["text"] != result.solved_text,
                    correct=result.final_text == "Đáp án: " + GOLD[case["id"]],
                    verify_passed=result.verify_passed, calls=result.total_calls,
                    **{m: getattr(result, m) for m in METRICS}))
                runs.append(dict(id=case["id"], config=config, arm=arm,
                                 ledger=factory.ledger, result=result.to_dict()))
    return dict(fixture=fixture, fixture_sha256=fixture_hash(fixture),
                scoring_sha256=fixture_hash(GOLD), limitation=LIMITATION, rows=rows, runs=runs)


if __name__ == "__main__":
    payload = run_example()
    print(payload["limitation"])
    print("fixture_sha256:", payload["fixture_sha256"])
    print(pd.DataFrame(payload["rows"], dtype=object).to_string(index=False, na_rep="unknown"))
