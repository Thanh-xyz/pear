import json

import pandas as pd

from scripts.report_chain_val_live import analyze


def _write(path, rows):
    path.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows), encoding="utf-8")


def test_offline_report_keeps_errors_ungraded_and_unit_for_review(tmp_path):
    questions = tmp_path / "questions.jsonl"
    records = tmp_path / "records.jsonl"
    output = tmp_path / "out"
    _write(questions, [
        {"id": "vigsm8k-a", "gold": "5", "label": 3},
        {"id": "math-a", "gold": "5", "label": 2},
        {"id": "other-a", "gold": "B", "label": 3},
    ])
    _write(records, [
        {"config": "x", "id": "vigsm8k-a", "status": "completed", "response": "Final answer: 5 giờ", "cost_usd": .03, "latency_s": 2, "verify_loops": 1},
        {"config": "x", "id": "math-a", "status": "completed", "response": "Final answer: 5", "cost_usd": .01, "latency_s": 4, "verify_loops": 0},
        {"config": "x", "id": "other-a", "status": "timeout", "response": None},
    ])
    result = analyze(records, questions, output)
    all_row = next(x for x in result["summary"] if x["subset"] == "all")
    assert (all_row["n"], all_row["correct"], all_row["incorrect"], all_row["ungraded"], all_row["errors_timeout"]) == (3, 1, 0, 2, 1)
    assert all_row["accuracy_lower_all"] == 1 / 3 and all_row["accuracy_upper_all"] == 1
    review = pd.read_csv(output / "manual_review.csv", dtype=str)
    assert set(review.id) == {"vigsm8k-a", "other-a"}
    assert "5 giờ" in review.loc[review.id == "vigsm8k-a", "response_tail"].iloc[0]
    assert (output / "accuracy_cost.png").is_file() and (output / "verify_histogram.png").is_file()


def test_adjudication_is_separate_and_identifies_reviewer(tmp_path):
    q, r, a = tmp_path / "q.jsonl", tmp_path / "r.jsonl", tmp_path / "a.csv"
    _write(q, [{"id": "vigsm8k-a", "gold": "5", "label": 3}])
    _write(r, [{"config": "x", "id": "vigsm8k-a", "status": "completed", "response": "5 hours"}])
    a.write_text("config,id,verdict,reviewer\nx,vigsm8k-a,correct,Human A\n", encoding="utf-8")
    out = tmp_path / "out"
    result = analyze(r, q, out, a)
    row = next(x for x in result["summary"] if x["subset"] == "all")
    assert row["ungraded"] == 1 and row["adjudicated_correct"] == 1
    saved = pd.read_csv(out / "graded_records.csv", dtype=str)
    assert saved.adjudicator.iloc[0] == "Human A"
