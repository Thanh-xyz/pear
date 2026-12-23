"""Offline tests for Week 5 chain evaluation, Agg plots, and Tutor rubric/agreement."""
from __future__ import annotations

import csv
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

from eval.chain_eval import (
    RUBRIC_CRITERIA,
    SAME_FAMILY_BIAS_NOTE,
    TUTOR_RUBRIC,
    build_llm_judge_prompt,
    compute_judge_agreement,
    export_tutor_scoring_sheet,
    load_chain_records,
    main,
    parse_llm_judge_response,
    pearson_corr,
    plot_chain_accuracy_cost,
    plot_verify_rounds_histogram,
    quadratic_weighted_kappa,
    spearman_corr,
    summarize_chain_jsonl,
    summarize_chain_logs,
)

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _producer_record(**changes):
    # Shape emitted by run_chains._run_one; no model/API needed.
    row = dict(id="synthetic", split="val", label=3, config="C2",
               final_text="42", solved_text="42", correct=True, error=None,
               cost_usd=0.01, latency_s=1.5, verify_loops=2,
               verify_passed=True, total_calls=5, input_tokens=20,
               output_tokens=10, thinking_tokens=None)
    row.update(changes)
    return row


def test_producer_jsonl_summary_plot_roundtrip(tmp_path):
    records = [_producer_record(),
               _producer_record(id="failed", final_text=None, solved_text=None,
                                error="RuntimeError", correct=None, cost_usd=None,
                                verify_loops=None)]
    path = tmp_path / "producer.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in records), encoding="utf-8")
    loaded = load_chain_records(path)
    assert loaded == records
    summary = summarize_chain_jsonl(path)
    assert summary == summarize_chain_logs(loaded)
    overall = summary["overall"]
    assert (overall["n_total"], overall["n_valid"], overall["n_error"], overall["n_graded"]) == (2, 1, 1, 1)
    assert overall["total_cost_usd"] is None
    assert overall["unknown_cost_count"] == 1
    assert overall["known_cost_usd"] == 0.01
    counts = []
    for index, source in enumerate((summary, json.loads(json.dumps(summary)))):
        meta = plot_verify_rounds_histogram(source, tmp_path / f"hist{index}.png")
        counts.append({k: v for k, v in meta.items() if k != "path"})
        assert meta["loop_bins"] == [2]
        assert meta["total_samples"] == 1
        cost = plot_chain_accuracy_cost(source, tmp_path / f"cost{index}.png")
        assert cost["skipped_configs"] == ["C2"]
    assert counts[0] == counts[1]


def test_duplicate_scope_and_modes(tmp_path):
    row = _producer_record()
    path = tmp_path / "duplicates.jsonl"
    path.write_text(json.dumps(row) + "\n\n" + json.dumps(row), encoding="utf-8")
    with pytest.raises(ValueError, match=r"line 3: duplicate.*line 1"):
        load_chain_records(path, configs=["C0"])
    with pytest.raises(ValueError, match=r"record 2: duplicate.*record 1"):
        summarize_chain_logs([row, row])
    distinct = [row, _producer_record(config="C0"), _producer_record(split="test"),
                _producer_record(config="C3", mode="full"),
                _producer_record(config="C3", tutor_mode="hint")]
    assert summarize_chain_logs(distinct)["overall"]["n_total"] == 5


@pytest.mark.parametrize("field,value", [
    ("thinking_tokens", "broken"), ("thinking_tokens", -1),
    ("thinking_tokens", True), ("cost_usd", 10**400),
])
def test_producer_telemetry_validation_locations(tmp_path, field, value):
    row = _producer_record(**{field: value})
    with pytest.raises(ValueError, match=rf"record 1: {field}"):
        summarize_chain_logs([row])
    path = tmp_path / "telemetry.jsonl"
    path.write_text("\n" + json.dumps(row), encoding="utf-8")
    with pytest.raises(ValueError, match=rf"{path} line 2: {field}"):
        load_chain_records(path)


def test_histogram_roundtrip_preserves_each_bar_height(tmp_path, monkeypatch):
    from matplotlib.axes import Axes

    original_bar = Axes.bar
    heights = []

    def capture_bar(self, x, height, *args, **kwargs):
        heights.append(list(height))
        return original_bar(self, x, height, *args, **kwargs)

    monkeypatch.setattr(Axes, "bar", capture_bar)
    records = [_producer_record(id=f"bin-{index}", verify_loops=loop)
               for index, loop in enumerate([0, 1, 1, 3, 3, 3])]
    path = tmp_path / "multibin.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in records), encoding="utf-8")
    summary = summarize_chain_logs(load_chain_records(path))
    assert summary["configs"]["C2"]["verify_loops_distribution"] == {0: 1, 1: 2, 3: 3}
    for index, source in enumerate((summary, json.loads(json.dumps(summary)))):
        meta = plot_verify_rounds_histogram(source, tmp_path / f"bins-{index}.png")
        assert meta["loop_bins"] == [0, 1, 3]
        assert meta["total_samples"] == 6
    # Inspect data actually passed to the renderer, not only bins/totals metadata.
    assert heights == [[1, 2, 3], [1, 2, 3]]


@pytest.mark.parametrize("changes", [
    {"id": ""}, {"split": None}, {"config": "unknown"}, {"label": True},
    {"final_text": None}, {"final_text": "  "}, {"final_text": 42},
    {"error": "failure", "correct": True}, {"error": ""},
    {"correct": 1}, {"verify_passed": "true"},
    {"cost_usd": "unknown"}, {"cost_usd": -1}, {"cost_usd": True},
    {"latency_s": float("inf")}, {"latency_s": float("nan")},
    {"verify_loops": 1.5}, {"verify_loops": -1}, {"input_tokens": True},
    {"mode": "bad"}, {"mode": "full", "tutor_mode": "hint"},
])
def test_reject_malformed_outcomes_with_location(tmp_path, changes):
    row = _producer_record(**changes)
    with pytest.raises(ValueError, match="record 1"):
        summarize_chain_logs([row])
    path = tmp_path / "malformed.jsonl"
    path.write_text("\n" + json.dumps(row), encoding="utf-8")
    with pytest.raises(ValueError, match="line 2"):
        load_chain_records(path)


@pytest.mark.parametrize("raw", ['{"id":"x","id":"y"}', '[]', '{broken'])
def test_reject_broken_json(tmp_path, raw):
    path = tmp_path / "broken.jsonl"
    path.write_text(raw, encoding="utf-8")
    with pytest.raises(ValueError, match="line 1"):
        load_chain_records(path)


def test_missing_final_text_and_empty_dataset(tmp_path):
    row = _producer_record()
    del row["final_text"]
    with pytest.raises(ValueError, match="final_text"):
        summarize_chain_logs([row])
    path = tmp_path / "empty.jsonl"
    path.write_text("\n", encoding="utf-8")
    assert load_chain_records(path) == []
    summary = summarize_chain_jsonl(path)
    assert summary["overall"]["n_total"] == 0
    assert summary["overall"]["accuracy"] is None
    assert plot_verify_rounds_histogram(summary, tmp_path / "empty.png")["total_samples"] == 0
    assert plot_chain_accuracy_cost(summary, tmp_path / "cost.png")["plotted_configs"] == []


def _sample_records() -> list[dict]:
    return [
        {
            "id": "q1",
            "split": "val",
            "label": 2,
            "config": "C0",
            "final_text": "Đáp án: 10",
            "correct": True,
            "cost_usd": 0.001,
            "latency_s": 1.0,
            "verify_loops": 0,
            "verify_passed": None,
            "error": None,
        },
        {
            "id": "q2",
            "split": "val",
            "label": 3,
            "config": "C0",
            "final_text": "Đáp án: 0",
            "correct": False,
            "cost_usd": 0.001,
            "latency_s": 2.0,
            "verify_loops": 0,
            "verify_passed": None,
            "error": None,
        },
        {
            "id": "q1",
            "split": "val",
            "label": 2,
            "config": "C1",
            "final_text": "Đáp án: 10",
            "correct": True,
            "cost_usd": 0.002,
            "latency_s": 1.5,
            "verify_loops": 0,
            "verify_passed": None,
            "error": None,
        },
        {
            "id": "q2",
            "split": "val",
            "label": 3,
            "config": "C1",
            "final_text": "Đáp án: 42",
            "correct": True,
            "cost_usd": 0.004,
            "latency_s": 3.5,
            "verify_loops": 0,
            "verify_passed": None,
            "error": None,
        },
        {
            "id": "q1",
            "split": "val",
            "label": 2,
            "config": "C2",
            "final_text": "Đáp án: 10",
            "correct": True,
            "cost_usd": 0.006,
            "latency_s": 4.0,
            "verify_loops": 1,
            "verify_passed": True,
            "error": None,
        },
        {
            "id": "q2",
            "split": "val",
            "label": 3,
            "config": "C2",
            "final_text": "Đáp án: 42",
            "correct": True,
            "cost_usd": 0.008,
            "latency_s": 6.0,
            "verify_loops": 2,
            "verify_passed": True,
            "error": None,
        },
        {
            "id": "q3",
            "split": "val",
            "label": 3,
            "config": "C2",
            "final_text": "",
            "correct": None,
            "cost_usd": None,
            "latency_s": 5.0,
            "verify_loops": 2,
            "verify_passed": False,
            "error": "step_error",
        },
        {
            "id": "q2",
            "split": "val",
            "label": 3,
            "config": "C2-mix",
            "final_text": "Đáp án: 42",
            "correct": True,
            "cost_usd": 0.003,
            "latency_s": 2.5,
            "verify_loops": 1,
            "verify_passed": True,
            "error": None,
        },
        {
            "id": "q2",
            "split": "val",
            "label": 3,
            "config": "C3",
            "final_text": "Hướng dẫn từng bước...",
            "correct": True,
            "cost_usd": 0.005,
            "latency_s": 3.0,
            "verify_loops": 1,
            "verify_passed": True,
            "error": None,
        },
    ]


def test_import_and_cli_are_offline_in_fresh_interpreter(tmp_path):
    log_path = tmp_path / "chains.jsonl"
    log_path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in _sample_records()[:2]) + "\n",
        encoding="utf-8",
    )
    out_dir = tmp_path / "plots"
    probe = f"""
import sys
def block_network(event, args):
    if event in ('socket.connect', 'socket.getaddrinfo', 'socket.sendto'):
        raise SystemExit('unexpected network access')
sys.addaudithook(block_network)
from eval.chain_eval import main
assert main(['--records-jsonl', {str(log_path)!r}, '--output-dir', {str(out_dir)!r}]) == 0
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", probe],
        cwd=Path(__file__).resolve().parents[1],
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    payload = json.loads(result.stdout)
    assert payload["summary"]["configs"]["C0"]["n_total"] == 2
    assert (out_dir / "chain_accuracy_vs_cost.png").read_bytes().startswith(PNG_MAGIC)
    assert (out_dir / "chain_verify_rounds_hist.png").read_bytes().startswith(PNG_MAGIC)


def test_summarize_chain_logs_and_label3_rescue(tmp_path):
    jsonl_path = tmp_path / "run_chains.jsonl"
    jsonl_path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in _sample_records()) + "\n",
        encoding="utf-8",
    )
    loaded = load_chain_records(jsonl_path, split_name="val")
    assert len(loaded) == 9

    summary = summarize_chain_jsonl(jsonl_path, split_name="val")
    assert [row["config"] for row in summary["rows"]] == ["C0", "C1", "C2", "C2-mix", "C3"]

    c0 = summary["configs"]["C0"]
    assert c0["accuracy"] == pytest.approx(0.5)
    assert c0["mean_cost_usd"] == pytest.approx(0.001)
    assert c0["latency_s_p50"] == pytest.approx(1.5)
    assert c0["label3_total"] == 1
    assert c0["label3_rescue_count"] == 0
    assert c0["label3_rescue_rate"] == pytest.approx(0.0)
    assert c0["verify_loops_distribution"] == {0: 2}

    c2 = summary["configs"]["C2"]
    assert c2["n_total"] == 3
    assert c2["n_error"] == 1
    assert c2["n_graded"] == 2
    assert c2["accuracy"] == pytest.approx(1.0)
    assert c2["label3_total"] == 2
    assert c2["label3_graded"] == 1
    assert c2["label3_rescue_count"] == 1
    assert c2["label3_rescue_rate"] == pytest.approx(0.5)
    assert c2["label3_rescue_rate_graded"] == pytest.approx(1.0)
    # cost_usd=None on q3 must NOT be coerced to 0
    assert c2["total_cost_usd"] is None
    assert c2["mean_cost_usd"] is None
    assert c2["unknown_cost_count"] == 1
    assert c2["mean_cost_known_usd"] == pytest.approx(0.007)
    assert c2["mean_verify_loops"] == pytest.approx(5 / 3)
    assert c2["verify_loops_distribution"] == {1: 1, 2: 2}


def test_summarize_without_label3_samples():
    records = [r for r in _sample_records() if r["label"] != 3]
    summary = summarize_chain_logs(records)
    c0 = summary["configs"]["C0"]
    assert c0["label3_total"] == 0
    assert c0["label3_rescue_count"] == 0
    assert c0["label3_rescue_rate"] is None
    assert c0["label3_rescue_rate_graded"] is None


def test_plots_handle_missing_cost_and_empty_inputs(tmp_path):
    records = _sample_records()
    summary = summarize_chain_logs(records)

    acc_cost_png = tmp_path / "charts" / "chain_accuracy_vs_cost.png"
    meta = plot_chain_accuracy_cost(summary, acc_cost_png)
    assert acc_cost_png.read_bytes().startswith(PNG_MAGIC)
    # C2 has unknown cost on 1 row so it must be skipped, not coerced to 0
    assert "C2" in meta["skipped_configs"]
    assert "C0" in meta["plotted_configs"]
    assert "C3" in meta["plotted_configs"]

    hist_png = tmp_path / "charts" / "chain_verify_rounds_hist.png"
    hist_meta = plot_verify_rounds_histogram(summary, hist_png)
    assert hist_png.read_bytes().startswith(PNG_MAGIC)
    assert hist_meta["loop_bins"] == [0, 1, 2]
    assert hist_meta["total_samples"] == 9

    # All-missing cost and empty verify_loops should still render clean placeholder PNGs
    empty_acc_png = tmp_path / "empty_acc.png"
    empty_hist_png = tmp_path / "empty_hist.png"
    all_missing = [
        {"id": "x1", "split": "val", "config": "C0", "final_text": "ok", "correct": True, "cost_usd": None, "verify_loops": None}
    ]
    empty_meta = plot_chain_accuracy_cost(all_missing, empty_acc_png)
    assert empty_meta["plotted_configs"] == []
    assert empty_meta["skipped_configs"] == ["C0"]
    assert empty_acc_png.read_bytes().startswith(PNG_MAGIC)

    empty_hist_meta = plot_verify_rounds_histogram(all_missing, empty_hist_png)
    assert empty_hist_meta["total_samples"] == 0
    assert empty_hist_png.read_bytes().startswith(PNG_MAGIC)


def test_tutor_rubric_and_scoring_sheet_export(tmp_path):
    assert RUBRIC_CRITERIA == ("correctness", "clarity", "pedagogy", "natural_vi")
    assert set(TUTOR_RUBRIC.keys()) == set(RUBRIC_CRITERIA)
    for spec in TUTOR_RUBRIC.values():
        assert spec["scale"] == (1, 2, 3, 4, 5)

    samples = [
        {"id": "s1", "mode": "full", "question": "Giải x+1=2", "final_text": "x = 1", "answer": "1"},
        {"id": "s1", "mode": "hint", "question": "Giải x+1=2", "final_text": "Thử trừ 1 ở hai vế.", "answer": "1"},
    ]
    jsonl_sheet = export_tutor_scoring_sheet(samples, tmp_path / "sheet.jsonl")
    csv_sheet = export_tutor_scoring_sheet(samples, tmp_path / "sheet.csv")

    jsonl_rows = [json.loads(line) for line in jsonl_sheet.read_text(encoding="utf-8").splitlines()]
    assert len(jsonl_rows) == 2
    assert jsonl_rows[0]["mode"] == "full"
    assert jsonl_rows[1]["mode"] == "hint"
    assert all(jsonl_rows[0][c] is None for c in RUBRIC_CRITERIA)

    with csv_sheet.open(encoding="utf-8", newline="") as stream:
        csv_rows = list(csv.DictReader(stream))
    assert len(csv_rows) == 2
    assert all(csv_rows[1][c] == "" for c in RUBRIC_CRITERIA)


def test_llm_judge_prompt_and_strict_parser():
    hint_prompt = build_llm_judge_prompt("Tính 2+2", "Hãy cộng hai số lại.", mode="hint", gold_answer="4")
    assert "hint" in hint_prompt
    for criterion in RUBRIC_CRITERIA:
        assert criterion in hint_prompt

    fenced = '```json\n{"correctness": 5, "clarity": 4, "pedagogy": 5, "natural_vi": 4, "rationale": "Tốt"}\n```'
    parsed = parse_llm_judge_response(fenced)
    assert parsed["scores"] == {"correctness": 5, "clarity": 4, "pedagogy": 5, "natural_vi": 4}
    assert parsed["rationale"] == "Tốt"

    bad_payloads = [
        "not json at all",
        '{"correctness": 5, "clarity": 4, "pedagogy": 5}',  # missing natural_vi
        '{"correctness": 0, "clarity": 4, "pedagogy": 5, "natural_vi": 4}',  # < 1
        '{"correctness": 6, "clarity": 4, "pedagogy": 5, "natural_vi": 4}',  # > 5
        '{"correctness": 4.5, "clarity": 4, "pedagogy": 5, "natural_vi": 4}',  # float
        '{"correctness": true, "clarity": 4, "pedagogy": 5, "natural_vi": 4}',  # bool
        '{"correctness": "5", "clarity": 4, "pedagogy": 5, "natural_vi": 4}',  # str
    ]
    for bad in bad_payloads:
        with pytest.raises(ValueError):
            parse_llm_judge_response(bad)


def test_agreement_metrics_and_same_family_bias_note():
    assert pearson_corr([1, 2, 3, 4, 5], [1, 2, 3, 4, 5]) == pytest.approx(1.0)
    assert spearman_corr([1, 2, 3, 4, 5], [2, 3, 4, 5, 5]) > 0.9
    assert pearson_corr([3, 3, 3], [1, 2, 3]) is None
    assert spearman_corr([3, 3, 3], [1, 2, 3]) is None
    assert quadratic_weighted_kappa([1, 2, 3, 4, 5], [1, 2, 3, 4, 5]) == pytest.approx(1.0)
    assert quadratic_weighted_kappa([1, 2, 3, 4, 5], [5, 4, 3, 2, 1]) < 0.0

    human = [
        {"id": "q1", "mode": "full", "correctness": 5, "clarity": 4, "pedagogy": 4, "natural_vi": 5},
        {"id": "q2", "mode": "full", "correctness": 2, "clarity": 3, "pedagogy": 2, "natural_vi": 4},
        {"id": "q3", "mode": "hint", "correctness": 4, "clarity": 5, "pedagogy": 5, "natural_vi": 4},
        {"id": "q4", "mode": "hint", "correctness": 3, "clarity": 2, "pedagogy": 1, "natural_vi": 3},
    ]
    # Reversed order to verify (id, mode) alignment
    judge = [
        {"id": "q4", "mode": "hint", "correctness": 3, "clarity": 2, "pedagogy": 2, "natural_vi": 3},
        {"id": "q2", "mode": "full", "correctness": 2, "clarity": 2, "pedagogy": 2, "natural_vi": 4},
        {"id": "q3", "mode": "hint", "correctness": 4, "clarity": 5, "pedagogy": 5, "natural_vi": 5},
        {"id": "q1", "mode": "full", "correctness": 5, "clarity": 4, "pedagogy": 4, "natural_vi": 5},
    ]
    agreement = compute_judge_agreement(human, judge)
    assert agreement["n_samples"] == 4
    assert agreement["same_family_bias_note"] == SAME_FAMILY_BIAS_NOTE
    assert "Gemini" in agreement["same_family_bias_note"]
    assert agreement["by_criterion"]["correctness"]["qwk"] == pytest.approx(1.0)
    assert agreement["by_criterion"]["correctness"]["spearman"] == pytest.approx(1.0)
    assert agreement["overall"]["n_pairs"] == 16
    assert 0.8 <= agreement["overall"]["qwk"] <= 1.0
    assert not math.isnan(agreement["overall"]["pearson"])
