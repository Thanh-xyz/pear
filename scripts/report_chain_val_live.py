#!/usr/bin/env python3
"""Offline regrade and summarize a chain validation run (never calls a model)."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from src.answer_extract import grade_detailed


def read_jsonl(path: Path) -> list[dict]:
    result = []
    with path.open(encoding="utf-8") as stream:
        for line_no, line in enumerate(stream, 1):
            if not line.strip():
                continue
            item = json.loads(line)
            if not isinstance(item, dict):
                raise ValueError(f"{path}:{line_no}: expected JSON object")
            result.append(item)
    return result


def answer_type_for_id(value: str) -> str:
    ident = str(value)
    if ident.startswith("vigsm8k"):
        return "number"
    if ident.startswith("math-"):
        return "expr"
    return "mcq"


def _finite_number(value):
    try:
        x = float(value)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def _pctl(series, q):
    vals = pd.to_numeric(series, errors="coerce").dropna()
    return float(vals.quantile(q)) if len(vals) else None


def analyze(records_path: Path, questions_path: Path, output: Path,
            adjudication_path: Path | None = None, tail_chars: int = 500) -> dict:
    questions = read_jsonl(questions_path)
    records = read_jsonl(records_path)
    qmap = {}
    for q in questions:
        ident = str(q["id"])
        if ident in qmap:
            raise ValueError(f"duplicate question id: {ident}")
        if "gold" not in q:
            raise ValueError(f"missing gold for {ident}")
        qmap[ident] = q
    rows, seen = [], set()
    for r in records:
        ident, config = str(r.get("id", "")), str(r.get("config", ""))
        key = (config, ident)
        if key in seen:
            raise ValueError(f"duplicate record key: {key}")
        seen.add(key)
        if ident not in qmap:
            raise ValueError(f"record id absent from questions: {ident}")
        q = qmap[ident]
        status = str(r.get("status", "missing"))
        response = r.get("response")
        candidate = None
        grade = {"pred": None, "correct": None, "candidate": None, "status": "not_graded", "method": None}
        if status == "completed" and isinstance(response, str) and response.strip():
            grade = grade_detailed(response, str(q["gold"]), answer_type_for_id(ident))
            candidate = grade.get("candidate")
        row = {"config": config, "id": ident, "gold": str(q["gold"]), "label": q.get("label"),
               "answer_type": answer_type_for_id(ident), "record_status": status,
               "correct": grade.get("correct"), "pred": grade.get("pred"), "candidate": grade.get("candidate"),
               "grade_status": grade.get("status"), "grade_method": grade.get("method"),
               "response": response, "cost_usd": _finite_number(r.get("cost_usd")),
               "latency_s": _finite_number(r.get("latency_s")),
               "verify_loops": _finite_number(r.get("verify_loops"))}
        rows.append(row)
    frame = pd.DataFrame(rows)
    if adjudication_path:
        adjudications = read_jsonl(adjudication_path) if adjudication_path.suffix == ".jsonl" else pd.read_csv(adjudication_path, dtype=str).to_dict("records")
        adj_map = {}
        for a in adjudications:
            key = (str(a.get("config", "")), str(a.get("id", "")))
            verdict = str(a.get("verdict", "")).strip().lower()
            if verdict not in {"correct", "incorrect"}:
                continue
            if key in adj_map:
                raise ValueError(f"duplicate adjudication: {key}")
            if key not in seen:
                raise ValueError(f"adjudication does not match a record: {key}")
            reviewer = str(a.get("reviewer", a.get("reviewed_by", ""))).strip()
            if not reviewer:
                raise ValueError(f"adjudication reviewer is required: {key}")
            adj_map[key] = (verdict == "correct", reviewer)
        frame["adjudicated_correct"] = [adj_map.get((x.config, x.id), (None, None))[0] for x in frame.itertuples()]
        frame["adjudicator"] = [adj_map.get((x.config, x.id), (None, None))[1] for x in frame.itertuples()]
    else:
        frame["adjudicated_correct"] = None
        frame["adjudicator"] = None

    summary_rows = []
    for config, subset in frame.groupby("config", dropna=False, sort=True):
        for label_name, data in [("all", subset), ("label_3", subset[subset.label == 3])]:
            n = len(data)
            checked = data.correct.notna()
            correct = int((data.correct == True).sum())  # noqa: E712
            wrong = int((data.correct == False).sum())  # noqa: E712
            ungraded = int((~checked).sum())
            errors = int(data.record_status.isin(["error", "timeout"]).sum())
            known_cost = data.cost_usd.dropna()
            summary_rows.append({"config": config, "subset": label_name, "n": n,
                "correct": correct, "incorrect": wrong, "ungraded": ungraded, "errors_timeout": errors,
                "accuracy_graded": correct / (correct + wrong) if correct + wrong else None,
                "accuracy_lower_all": correct / n if n else None,
                "accuracy_upper_all": (correct + ungraded) / n if n else None,
                "cost_per_question_modeled_usd": float(known_cost.sum() / n) if len(known_cost) == n and n else None,
                "cost_values_known": int(len(known_cost)), "latency_p50_s": _pctl(data.latency_s, .5),
                "latency_p95_s": _pctl(data.latency_s, .95),
                "verify_loops_mean": float(data.verify_loops.mean()) if data.verify_loops.notna().any() else None,
                "adjudicated_n": int(data.adjudicated_correct.notna().sum()),
                "adjudicated_correct": int((data.adjudicated_correct == True).sum()),  # noqa: E712
                "adjudicated_incorrect": int((data.adjudicated_correct == False).sum())})  # noqa: E712
    summary = pd.DataFrame(summary_rows)
    output.mkdir(parents=True, exist_ok=False)
    frame.drop(columns=["response"]).to_csv(output / "graded_records.csv", index=False)
    summary.to_csv(output / "summary.csv", index=False)
    payload = {"records_rows": len(records), "question_rows": len(questions),
               "findings": int(frame.correct.isna().sum()), "summary": summary.replace({np.nan: None}).to_dict("records"),
               "cost_basis": "modeled values in records; billed cost unknown; null where unavailable",
               "answer_type_rule": "vigsm8k* -> number; math-* -> expr; all others -> mcq"}
    (output / "summary.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    manual = frame[frame.correct.isna()][["config", "id", "gold", "candidate", "response"]].copy()
    manual["response_tail"] = manual.response.fillna("").map(lambda s: s[-tail_chars:])
    manual = manual.drop(columns="response").assign(verdict="", reviewer="")
    manual.to_csv(output / "manual_review.csv", index=False)
    # accuracy-cost comparison: one point per config, based only on graded records.
    overall = summary[summary.subset == "all"]
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for row in overall.itertuples():
        if row.cost_per_question_modeled_usd is not None and row.accuracy_graded is not None:
            ax.scatter(row.cost_per_question_modeled_usd, row.accuracy_graded, label=row.config)
    ax.set(xlabel="Modeled cost / question (USD)", ylabel="Accuracy on graded", title="Validation accuracy vs modeled cost")
    if len(ax.collections): ax.legend()
    ax.grid(alpha=.25); fig.tight_layout(); fig.savefig(output / "accuracy_cost.png", dpi=160); plt.close(fig)
    fig, ax = plt.subplots(figsize=(7, 4.5))
    vals = pd.to_numeric(frame.verify_loops, errors="coerce").dropna()
    if len(vals): ax.hist(vals, bins=min(20, max(1, int(vals.nunique()))), edgecolor="white")
    ax.set(xlabel="Verify loops", ylabel="Records", title="Verify-loop histogram"); ax.grid(axis="y", alpha=.25)
    fig.tight_layout(); fig.savefig(output / "verify_histogram.png", dpi=160); plt.close(fig)
    return payload


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--records", type=Path, required=True)
    p.add_argument("--questions", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--adjudication", type=Path)
    p.add_argument("--tail-chars", type=int, default=500)
    args = p.parse_args(argv)
    if args.tail_chars < 1: p.error("--tail-chars must be positive")
    print(json.dumps(analyze(args.records, args.questions, args.output, args.adjudication, args.tail_chars), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
