"""Synthetic grader contract audit; not dataset quality or model accuracy."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

import pandas as pd

from src.answer_extract import GRADER_VERSION, grade_detailed
from src.labeling import read_jsonl_strict


def case_hash(row):
    payload = {k: v for k, v in row.items() if k != "case_sha256"}
    return sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def load_cases(path):
    rows = read_jsonl_strict(path)
    if not rows:
        raise ValueError("Nonempty explicit synthetic cases are required")
    ids = [r.get("case_id") for r in rows]
    if any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != len(ids):
        raise ValueError("Case IDs must be unique nonempty strings")
    for row in rows:
        required = {"case_id", "case_sha256", "answer_type", "text", "gold", "expected_pred",
                    "expected_correct", "expected_status", "rationale"}
        if (not required.issubset(row) or row.get("case_sha256") != case_hash(row)
                or row.get("answer_type") not in {"number", "mcq", "expr"}
                or not all(isinstance(row.get(k), str) for k in ("text", "gold", "expected_status", "rationale"))
                or type(row.get("expected_correct")) not in (bool, type(None))
                or not (row.get("expected_pred") is None or isinstance(row["expected_pred"], str))):
            raise ValueError("Invalid or hash-drifted synthetic case")
        if (row["expected_correct"] is None) != (row["expected_pred"] is None):
            raise ValueError("Unknown verdict must have no accepted prediction")
    return pd.DataFrame(rows)


def audit_cases(cases, before=None):
    """Compare fixed hand expectations, keeping unknown as a valid outcome."""
    records = pd.DataFrame(cases).to_dict("records")
    prior = {}
    if before is not None:
        if not isinstance(before, list) or any(not isinstance(r, dict) for r in before):
            raise ValueError("Prior audit rows must be explicit records")
        for row in before:
            identifier = row.get("case_id")
            if not isinstance(identifier, str) or identifier in prior:
                raise ValueError("Prior audit IDs must be unique")
            prior[identifier] = row
        if set(prior) != {r["case_id"] for r in records}:
            raise ValueError("Prior audit scope differs from synthetic cases")
    result, findings = [], []
    for row in records:
        actual = grade_detailed(row["text"], row["gold"], row["answer_type"])
        out = {**row, **{"actual_"+k: actual[k] for k in ("pred", "correct", "status", "method", "candidate")}}
        for field in ("pred", "correct", "status"):
            if actual[field] != row["expected_"+field]:
                findings.append(dict(case_id=row["case_id"], case_sha256=row["case_sha256"],
                                     field=field, expected=row["expected_"+field], actual=actual[field]))
        out["contract_pass"] = all(actual[k] == row["expected_"+k] for k in ("pred", "correct", "status"))
        out["verdict_mismatch"] = actual["correct"] != row["expected_correct"]
        if before is not None:
            prev = prior[row["case_id"]]
            if not {"pred", "correct"}.issubset(prev) or prev.get("case_sha256") != row["case_sha256"]:
                raise ValueError("Prior case hash mismatch")
            if type(prev.get("correct")) not in (bool, type(None)):
                raise ValueError("Prior correctness must be boolean or null")
            out.update(before_pred=prev.get("pred"), before_correct=prev.get("correct"),
                       before_verdict_mismatch=prev.get("correct") != row["expected_correct"],
                       before_prediction_format_mismatch=prev.get("pred") != row["expected_pred"],
                       before_false_accept=prev.get("correct") is True and row["expected_correct"] is not True,
                       before_false_reject=prev.get("correct") is False and row["expected_correct"] is True,
                       before_unknown_as_wrong=prev.get("correct") is False and row["expected_correct"] is None)
        result.append(out)
    details = pd.DataFrame(result)
    summary = dict(status="PASS" if not findings else "FAIL", evidence_kind="synthetic_grader_contract",
                   grader_version=GRADER_VERSION, cases=len(details),
                   case_counts=details.groupby("answer_type").size().to_dict(),
                   contract_pass_cases=int(details["contract_pass"].sum()),
                   finding_records=len(findings), finding_case_ids=len({r["case_id"] for r in findings}),
                   verdict_deviations=int(details["verdict_mismatch"].sum()),
                   expected_correct_cases=sum(r["expected_correct"] is True for r in records),
                   expected_incorrect_cases=sum(r["expected_correct"] is False for r in records),
                   expected_unknown_cases=sum(r["expected_correct"] is None for r in records),
                   actual_status_counts=details.groupby("actual_status").size().to_dict(),
                   before_verdict_deviations=(int(details["before_verdict_mismatch"].sum()) if before is not None else None),
                   before_false_accepts=(int(details["before_false_accept"].sum()) if before is not None else None),
                   before_false_rejects=(int(details["before_false_reject"].sum()) if before is not None else None),
                   before_unknown_as_wrong=(int(details["before_unknown_as_wrong"].sum()) if before is not None else None),
                   before_prediction_format_deviations=(int(details["before_prediction_format_mismatch"].sum()) if before is not None else None),
                   dataset_quality="not_assessed", model_accuracy=None, generation_requests=0)
    return details, summary, findings


def audit_figure(details):
    """Count contract deviations; never present a grader fixture as model accuracy."""
    import matplotlib.pyplot as plt

    if "before_verdict_mismatch" not in details:
        raise ValueError("A hash-bound prior snapshot is required for a comparison")
    table = details.groupby("answer_type")[["before_verdict_mismatch", "verdict_mismatch"]].sum()
    fig, ax = plt.subplots(figsize=(8.8, 4.8))
    positions = list(range(len(table)))
    before = ax.barh([p+.18 for p in positions], table.before_verdict_mismatch, height=.33,
                     label="Prior grader snapshot", color="#b65c4b")
    after = ax.barh([p-.18 for p in positions], table.verdict_mismatch, height=.33,
                    label=f"Current {GRADER_VERSION}", color="#31688e")
    ax.bar_label(before, padding=4); ax.bar_label(after, padding=4)
    ax.set_yticks(positions, table.index)
    ax.set(xlim=(0, float(table.before_verdict_mismatch.max())+4),
           xlabel="Verdict deviations from hand-authored expectations (count)", ylabel="Answer type",
           title=f"SYNTHETIC GRADER CONTRACT — {len(details)} cases\nUnknown is an expected outcome, not a model error")
    ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=9)
    ax.grid(axis="x", alpha=.18); ax.set_axisbelow(True)
    fig.text(.02, .015, "No dataset/model accuracy or semantic quality claim. Formatting-only prediction changes counted separately.", fontsize=8)
    fig.tight_layout(rect=(0, .05, 1, 1))
    return fig
