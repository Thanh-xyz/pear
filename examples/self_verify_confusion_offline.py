"""AP207: fixed-tape replay of the real Way B cascade, with post-hoc scoring.

Run with ``.venv/bin/python -m examples.self_verify_confusion_offline``.
No API, chain runner, self-consistency voting, or oracle-driven dispatch.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json

import pandas as pd

from src.routers.cascade import TIERS, run_self_verify_cascade


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    allow_nan=False).encode()).hexdigest()


def fixed_fixture():
    """Execution tapes and independent answer grades; missing answers are unknown.

    Grades are keyed by case/tier, not parsed verdict. They represent synthetic
    external review of the generated answer, not real gold or a model judge.
    """
    specs = [
        ("false_accept", [("11", "CÓ")], [False]),
        ("false_reject_harm", [("42", "KHÔNG"), ("12", "CÓ")], [True, False]),
        ("unparseable", [("42", "maybe"), ("42", "CÓ")], [True, True]),
        ("empty_positive", [("", "CÓ"), ("42", "CÓ")], [None, True]),
        ("pro_wrong", [("11", "KHÔNG"), ("12", "KHÔNG"), ("13", None)],
         [False, False, False]),
        ("unknown_accepted", [("opaque", "CÓ")], [None]),
        ("repair", [("11", "KHÔNG"), ("42", "CÓ")], [False, True]),
        ("pro_unknown", [("11", "KHÔNG"), ("12", "unclear"), ("opaque", None)],
         [False, False, None]),
    ]
    cases, oracle = [], {}
    for identity, stages, grades in specs:
        tape = []
        oracle[identity] = {}
        for tier, (answer, verdict), grade in zip(TIERS, stages, grades):
            meta = {"latency_s": {"local": 1, "flash": 2, "pro": 4}[tier]}
            tape.append(dict(tier=tier, kind="generate", response=answer, meta=meta))
            if tier != "pro":
                tape.append(dict(tier=tier, kind="verify", response=verdict, meta=meta))
            oracle[identity][tier] = grade
        cases.append(dict(id=identity, prompt=f"[AP207 synthetic {identity}]", tape=tape))
    return dict(version="AP207-v1", seed=None, cases=cases, oracle=oracle)


def execute(cases):
    """Run all fixed tapes without receiving correctness/oracle information."""
    rows = []
    for case in deepcopy(cases):
        calls = []
        last_solution = None

        def generate(*, tier, prompt):
            nonlocal last_solution
            if len(calls) >= len(case["tape"]):
                raise AssertionError("Unexpected dispatch beyond fixed tape")
            expected = case["tape"][len(calls)]
            assert tier == expected["tier"]
            expected_prompt = case["prompt"] if expected["kind"] == "generate" else (
                f'Đề bài gốc:\n{case["prompt"]}\n\nLời giải đang xét:\n{last_solution}\n\n'
                'Lời giải trên có đúng với đề bài gốc không? Trả lời CÓ/KHÔNG')
            assert prompt == expected_prompt
            calls.append(dict(tier=tier, kind=expected["kind"], prompt=prompt))
            if expected["kind"] == "generate":
                last_solution = expected["response"]
            return expected["response"], dict(expected["meta"])

        result = run_self_verify_cascade(generate, case["prompt"])
        assert len(calls) == len(case["tape"]), "Unconsumed fixed-tape calls"
        rows.append(dict(id=case["id"], calls=calls, result=result))
    return rows


def score(rows, oracle):
    """Attach independent correctness only after execution; never rerun the router.

    Matrix denominator counts verification events at a reached cheap tier only.
    Unknown/unparseable is not KHÔNG; missing correctness is not incorrect.
    Empty solutions remain unknown even with a mistakenly positive verifier.
    Pro has no verdict and is excluded from the verification matrix.
    """
    events, finals, calls = [], [], []
    for row in rows:
        identity, result = row["id"], row["result"]
        grades = oracle.get(identity, {})
        last_response = None
        for step in result["trace"]:
            tier = step["tier"]
            kind = step.get("kind", "generate")
            calls.append(dict(tier=tier, kind=kind))
            if kind == "generate":
                last_response = step["response"]
                continue
            grade = grades.get(tier) if last_response.strip() else None
            if grade is not None and type(grade) is not bool:
                raise ValueError("Correctness must be bool or None")
            events.append(dict(id=identity, tier=tier,
                               verdict={True: "yes", False: "no", None: "unparseable"}[step["verdict"]],
                               correctness="unknown" if grade is None else "correct" if grade else "incorrect"))
        grade = grades.get(result["final_tier"]) if result["answer"] is not None else None
        if grade is not None and type(grade) is not bool:
            raise ValueError("Correctness must be bool or None")
        finals.append(dict(id=identity, final_tier=result["final_tier"],
                           correctness="unknown" if grade is None else "correct" if grade else "incorrect",
                           latency_s=result["latency_s"], cost_usd=result["cost_usd"]))
    frame = pd.DataFrame(events)
    matrix, denominators = [], []
    for tier in ("local", "flash"):
        subset = frame[frame.tier == tier]
        unknown = int((subset.correctness == "unknown").sum())
        denominators.append(dict(tier=tier, total=len(subset), known=len(subset) - unknown,
                                 unknown=unknown))
        for verdict in ("yes", "no", "unparseable"):
            for correctness in ("correct", "incorrect", "unknown"):
                count = int(((subset.verdict == verdict) &
                             (subset.correctness == correctness)).sum())
                matrix.append(dict(tier=tier, verdict=verdict, correctness=correctness, count=count))
    call_frame = pd.DataFrame(calls)
    call_counts = {tier: {kind: int(((call_frame.tier == tier) &
                                    (call_frame.kind == kind)).sum())
                          for kind in ("generate", "verify")} for tier in TIERS}
    final_frame = pd.DataFrame(finals)
    counts = {label: int((final_frame.correctness == label).sum())
              for label in ("correct", "incorrect", "unknown")}
    known = counts["correct"] + counts["incorrect"]
    return dict(matrix=matrix, denominators=denominators, call_counts=call_counts,
                verification_events=events, final_rows=finals,
                final=dict(**counts, total=len(finals), known=known,
                           accuracy_known=counts["correct"] / known if known else None),
                cumulative_synthetic_latency_s=(sum(r["latency_s"] for r in finals)
                                                if all(r["latency_s"] is not None for r in finals)
                                                else None),
                cost_usd=None, usage=None)


def run_example(oracle=None):
    fixture = fixed_fixture()
    rows = execute(fixture["cases"])
    scoring = fixture["oracle"] if oracle is None else oracle
    return dict(version=fixture["version"], fixture_sha256=digest(fixture),
                execution_sha256=digest(rows), oracle_sha256=digest(scoring),
                rows=rows, diagnostics=score(rows, scoring),
                limitation="Fixed synthetic replay only; not self-verify validation evaluation. "
                           "Latency is synthetic cumulative metadata; pricing and usage unknown.")


if __name__ == "__main__":
    print(json.dumps(run_example(), ensure_ascii=False, indent=2, allow_nan=False))
