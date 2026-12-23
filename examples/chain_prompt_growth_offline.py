"""AP344: deterministic input-size audit at the fake generate boundary (no API)."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import re

from src.chains.chain import run_chain


SCHEDULES = (("no_retry", 0, 1), ("one_retry", 1, 1),
             ("many_retry", 3, 1), ("long_feedback", 3, 80))
TELEMETRY = dict(input_tokens=11, output_tokens=7, thinking_tokens=2,
                 cost_usd=0.0003, latency_s=0.125)
METRICS = ("unicode_characters", "utf8_bytes")


def size(text):
    return dict(unicode_characters=len(text), utf8_bytes=len(text.encode("utf-8")))


def sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def marked(kind, text):
    return f"⟦AP344:{kind}⟧{text}⟦/AP344:{kind}⟧"


def make_case(retries, feedback_repeat):
    return dict(
        question=marked("question", "Tính tổng 2 và 3; giữ {question}, \\(x\\)."),
        analysis=dict(dang_bai=marked("analysis_type", "Tổng"),
                      kien_thuc=[marked("analysis_knowledge", "Phép cộng")],
                      ke_hoach=[marked("analysis_plan", "Cộng rồi kiểm tra")]),
        solutions=[marked(f"solution_{i}", f"Lời giải giả vòng {i}. Đáp án: 5")
                   for i in range(1, retries + 2)],
        feedback=[marked(f"feedback_{i}", f"Vòng {i}: " +
                         'Sửa bước giả; giữ {question} và dấu tiếng Việt. ' * feedback_repeat)
                  for i in range(1, retries + 1)],
        tutor=marked("tutor", "Hướng dẫn giả, không chấm chất lượng."))


def partition_prompt(prompt, payloads):
    """Locate whole rendered payloads; non-payload scaffolding is overhead.

    Analysis includes the complete serialized JSON, not just its plan marker.
    Marker delimiters count toward their payload; feedback wrapper is overhead.
    """
    spans = []
    parts = {}
    for name, text in payloads.items():
        if not text:
            parts[name] = size("")
            continue
        assert prompt.count(text) == 1, f"Missing/duplicated {name}"
        start = prompt.index(text)
        spans.append((start, start + len(text)))
        parts[name] = size(text)
    spans.sort()
    assert all(left[1] <= right[0] for left, right in zip(spans, spans[1:]))
    cursor, remaining = 0, []
    for start, end in spans:
        remaining.append(prompt[cursor:start])
        cursor = end
    remaining.append(prompt[cursor:])
    overhead = "".join(remaining)
    assert not re.search(r"⟦/?AP344:", overhead), "Unexpected/stale synthetic payload"
    parts["overhead"] = size(overhead)
    assert all(sum(part[m] for part in parts.values()) == size(prompt)[m] for m in METRICS)
    return parts


def expected_payloads(case, step, attempt):
    return dict(
        question=case["question"],
        analysis=json.dumps(case["analysis"], ensure_ascii=False) if step == "solve" else "",
        solution=case["solutions"][attempt - 1 if step == "verify" else -1]
                 if step in ("verify", "tutor") else "",
        feedback=case["feedback"][attempt - 2] if step == "solve" and attempt > 1 else "")


def run_scenario(name, retries, feedback_repeat, *, with_telemetry=True):
    case = make_case(retries, feedback_repeat)
    schedule = [("analyze", 1, json.dumps(case["analysis"], ensure_ascii=False))]
    for i, solution in enumerate(case["solutions"], start=1):
        verdict = dict(hop_le=i == retries + 1,
                       loi=case["feedback"][i - 1] if i <= retries else "")
        schedule.extend((("solve", i, solution),
                         ("verify", i, json.dumps(verdict, ensure_ascii=False))))
    schedule.append(("tutor", 1, case["tutor"]))
    ledger = []

    def factory(tier):
        class Client:
            def generate(self, prompt):
                assert len(ledger) < len(schedule), "Unexpected call"
                step, attempt, reply = schedule[len(ledger)]
                assert tier == ("flash" if step in ("analyze", "verify") else "pro")
                response = dict(text=reply)
                if with_telemetry:
                    response.update(TELEMETRY)
                ledger.append(dict(
                    call_index=len(ledger) + 1, step=step, tier=tier, attempt=attempt,
                    prompt=prompt, prompt_sha256=sha256(prompt), **size(prompt),
                    components=partition_prompt(prompt, expected_payloads(case, step, attempt)),
                    response=deepcopy(response),
                    telemetry_origin="synthetic_client_fixture" if with_telemetry else "unknown"))
                return response
        return Client()

    # Fixed budget across all schedules; these are semantic Verify retries, not transport retries.
    result = run_chain(case["question"], config="C3-mix", max_verify_retries=3,
                       solve_tier="pro", aux_tier="flash", client_factory=factory)
    assert len(ledger) == len(schedule) == result.total_calls
    assert result.verify_passed is True and result.final_text == case["tutor"]
    for row, trace in zip(ledger, result.traces):
        assert (row["step"], row["tier"], row["attempt"]) == (trace.step, trace.tier, trace.attempt)
        assert trace.error is None and trace.text == row["response"]["text"]
        for key in TELEMETRY:
            assert getattr(trace, key) == row["response"].get(key)
    return dict(name=name, retries=retries, feedback_repeat=feedback_repeat, case=case,
                ledger=ledger, result=result.to_dict(),
                totals={m: sum(row[m] for row in ledger) for m in METRICS},
                measured_real_tokens=None, measured_real_cost_usd=None,
                measured_real_latency_s=None)


def run_example():
    runs = [run_scenario(*schedule) for schedule in SCHEDULES]
    short, long = runs[-2:]
    assert short["result"]["total_calls"] == long["result"]["total_calls"]
    comparison = dict(short_schedule=short["name"], long_schedule=long["name"],
                      calls_each=short["result"]["total_calls"],
                      extra_input_utf8_bytes=long["totals"]["utf8_bytes"] - short["totals"]["utf8_bytes"],
                      extra_input_unicode_characters=long["totals"]["unicode_characters"] - short["totals"]["unicode_characters"],
                      synthetic_input_tokens_each=short["result"]["input_tokens"])
    assert comparison["extra_input_utf8_bytes"] > 0
    assert short["result"]["input_tokens"] == long["result"]["input_tokens"]
    return dict(task_id="AP344", runs=runs, comparison=comparison,
                calls=sum(run["result"]["total_calls"] for run in runs),
                limitation="UTF-8 bytes/Unicode characters are not tokens. All usage, USD and latency are synthetic fixtures; real values unknown. Scripted acceptance is not solution quality.")


if __name__ == "__main__":
    print(json.dumps(run_example(), ensure_ascii=False, indent=2))
