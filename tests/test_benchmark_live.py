"""Offline checks for the week 6 benchmark runner, analysis and CLI."""
import json
from operator import eq
from unittest.mock import Mock, call

import numpy as np
import pandas as pd
import pytest
from PIL import Image

from eval.benchmark_live import (
    bootstrap_ci,
    compare_sim_vs_live,
    main,
    plot_live_benchmark_figures,
    run_live_benchmark,
    summarize_config_records,
)


CONFIG = "router_main"


def _question(number, split="val"):
    return {"id": f"q{number}", "question": f"{number} + 1", "answer": str(number + 1), "split": split}


def _read_records(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


@pytest.mark.parametrize("split_name, rows", [
    ("test", []),
    ("test", [_question(1, "test")]),
    ("val", [_question(1), _question(2, "test")]),
])
def test_unconfirmed_test_split_blocks_entire_batch_before_dispatch(tmp_path, split_name, rows):
    path = tmp_path / "records.jsonl"
    requester, grader = Mock(), Mock()
    with pytest.raises(PermissionError, match="confirm_live_test"):
        run_live_benchmark(rows, CONFIG, path, requester, grader, split_name=split_name, confirm_live_test=False)
    requester.assert_not_called()
    grader.assert_not_called()
    assert not path.exists()


def test_explicit_confirmation_allows_test_split(tmp_path):
    row = _question(1, "test")
    path = tmp_path / "records.jsonl"
    requester = Mock(return_value={"answer_text": "2", "tier": "flash", "cost_usd": 0.01})
    grader = Mock(side_effect=eq)
    records = run_live_benchmark([row], CONFIG, path, requester, grader, split_name="test", confirm_live_test=True)

    requester.assert_called_once_with({k: v for k, v in row.items() if k != "answer"}, CONFIG)
    grader.assert_called_once_with("2", "2")
    assert _read_records(path) == records
    assert records[0]["split"] == "test"
    assert records[0]["correct"] is True
    assert records[0]["tier"] == "flash"
    assert records[0]["cost_usd"] == 0.01


def test_cli_requires_confirmation_even_for_test_dry_run(capsys):
    with pytest.raises(SystemExit) as failure:
        main(["--split", "test"])
    assert failure.value.code == 2
    rejected = capsys.readouterr()
    assert not rejected.out
    assert "confirm_live_test" in rejected.err

    assert main(["--split", "test", "--confirm-live-test"]) == 0
    confirmed = capsys.readouterr()
    assert not confirmed.err
    plan = json.loads(confirmed.out)
    assert plan["split"] == "test"
    assert plan["dry_run"] is True


def test_resume_appends_only_remaining_ids_including_no_retry_of_errors(tmp_path):
    rows = [_question(number) for number in range(1, 5)]
    path = tmp_path / "records.jsonl"
    grader = Mock(side_effect=eq)
    first = Mock(side_effect=[{"answer_text": "2"}, {"error": "timeout"}])
    initial = run_live_benchmark(rows, CONFIG, path, first, grader, max_questions=2)
    assert first.call_args_list == [
        call({k: v for k, v in rows[0].items() if k != "answer"}, CONFIG),
        call({k: v for k, v in rows[1].items() if k != "answer"}, CONFIG),
    ]
    assert _read_records(path) == initial
    assert [record["id"] for record in initial] == ["q1", "q2"]
    assert initial[1]["error"] == "timeout"

    remaining = Mock(side_effect=[{"answer_text": "4"}, {"answer_text": "5"}])
    resumed = run_live_benchmark(rows, CONFIG, path, remaining, grader)
    assert remaining.call_args_list == [
        call({k: v for k, v in rows[2].items() if k != "answer"}, CONFIG),
        call({k: v for k, v in rows[3].items() if k != "answer"}, CONFIG),
    ]
    assert resumed[:2] == initial
    assert _read_records(path) == resumed
    assert [record["id"] for record in resumed] == ["q1", "q2", "q3", "q4"]


@pytest.mark.parametrize("failure, error", [
    ({"error": "timeout"}, "timeout"),
    (TimeoutError("request expired"), "TimeoutError"),
    ({"answer_text": ""}, "missing_answer"),
    ({"answer": "  \n"}, "missing_answer"),
    ({"error": "timeout", "answer_text": "2"}, "timeout"),
])
def test_errors_stay_ungraded_and_out_of_accuracy(tmp_path, failure, error):
    path = tmp_path / "records.jsonl"
    requester = Mock(side_effect=[failure, {"answer_text": "3"}, {"answer_text": "9"}])
    grader = Mock(side_effect=eq)
    rows = [_question(1), _question(2), _question(3)]
    records = run_live_benchmark(rows, CONFIG, path, requester, grader)

    assert grader.call_args_list == [call("3", "3"), call("9", "4")]
    assert records[0]["error"] == error
    assert records[0]["correct"] is None
    assert records[1]["correct"] is True
    assert records[2]["correct"] is False
    saved = _read_records(path)
    assert saved == records
    summary = summarize_config_records(saved, config_name=CONFIG, n_bootstrap=64)
    assert summary["n_total"] == 3
    assert summary["n_error"] == 1
    assert summary["n_graded"] == 2
    assert summary["accuracy"] == 0.5


def test_one_unknown_cost_preserves_subtotal_but_invalidates_total_and_interval():
    records = [{"cost_usd": cost} for cost in (0.01, None, 0.02)]
    summary = summarize_config_records(records, config_name=CONFIG)
    assert summary["unknown_cost_count"] == 1
    assert summary["known_cost_usd"] == pytest.approx(0.03)
    assert summary["total_cost_usd"] is None
    assert summary["cost_ci95_low"] is None
    assert summary["cost_ci95_high"] is None


def test_bootstrap_default_95_percent_interval_is_reproducible():
    values = [1, 2, 4, 8, 16, 32, 64]
    low, high = bootstrap_ci(values, stat_fn=np.mean, n_bootstrap=256, seed=42)
    assert (low, high) == bootstrap_ci(values, stat_fn=np.mean, n_bootstrap=256, seed=42, alpha=0.05)
    assert min(values) <= low < np.mean(values) < high <= max(values)


def test_bootstrap_empty_or_undefined_statistic_has_no_interval():
    assert bootstrap_ci([], stat_fn=np.mean) == (None, None)
    assert bootstrap_ci([1, 2], stat_fn=lambda values: None) == (None, None)
    assert bootstrap_ci([1, 2], stat_fn=lambda values: np.nan) == (None, None)


def test_comparison_pairs_shared_configs_and_subtracts_simulation_in_ms():
    simulation = {
        "always_pro": {"accuracy": 1.0},
        CONFIG: {"accuracy": 0.75, "cost_usd": 0.25, "replay_plus_router_p50_s": 0.125},
        "cascade": {"accuracy": None, "cost_usd": 0.40, "replay_plus_router_p50_s": np.nan},
    }
    live = {
        "cascade": {"accuracy": 0.9, "total_cost_usd": None, "latency_ms_p50": 500},
        CONFIG: {"accuracy": 0.8, "total_cost_usd": 0.15, "latency_ms_p50": 160},
        "always_flash": {"accuracy": 0.7},
    }
    comparison = compare_sim_vs_live(simulation, live).set_index("config_name", verify_integrity=True)
    assert set(comparison.index) == {CONFIG, "cascade"}
    known = comparison.loc[CONFIG]
    assert known["sim_latency_p50_ms"] == 125
    assert known["live_latency_p50_ms"] == 160
    assert known["delta_latency_p50_ms"] == 35
    assert known["delta_accuracy"] == pytest.approx(0.05)
    assert known["delta_cost_usd"] == pytest.approx(-0.10)

    partial = comparison.loc["cascade"]
    assert pd.isna(partial["sim_accuracy"])
    assert pd.isna(partial["live_cost_usd"])
    assert pd.isna(partial["sim_latency_p50_ms"])
    assert pd.isna(partial["delta_accuracy"])
    assert pd.isna(partial["delta_cost_usd"])
    assert pd.isna(partial["delta_latency_p50_ms"])


def test_figures_are_valid_pngs_with_unknown_cost(tmp_path):
    summaries = []
    for config_name, cost in [(CONFIG, 0.03), ("always_flash", None)]:
        records = [
            {"tier": "flash", "correct": True, "cost_usd": 0.01, "latency_ms": 100},
            {"tier": "pro", "correct": False, "cost_usd": cost, "latency_ms": 300},
        ]
        summaries.append(summarize_config_records(records, config_name=config_name, n_bootstrap=64))
    directory = tmp_path / "figures"
    paths = plot_live_benchmark_figures(pd.DataFrame(summaries), directory)
    assert set(paths) == {"pareto_final", "latency_final", "tier_distribution"}
    for name, path in paths.items():
        assert path == directory / f"{name}.png"
        assert path.stat().st_size > 0
        with Image.open(path) as image:
            assert image.format == "PNG"
            image.verify()


def test_cli_summarizes_only_requested_config_and_split(tmp_path, capsys):
    path = tmp_path / "records.jsonl"
    records = [
        {"id": "q1", "config_name": "always_pro", "split": "val", "correct": True, "cost_usd": 0.02},
        {"id": "q2", "config_name": "always_pro", "split": "val", "correct": False, "cost_usd": 0.02},
        {"id": "q3", "config_name": "always_pro", "split": "train", "correct": True, "cost_usd": 1.0},
        {"id": "q1", "config_name": CONFIG, "split": "val", "correct": False, "cost_usd": None},
    ]
    path.write_text("".join(json.dumps(row) + "\n" for row in records), encoding="utf-8")

    assert main(["--records-jsonl", str(path), "--config", "always_pro", "--split", "val"]) == 0
    captured = capsys.readouterr()
    assert not captured.err
    summary = json.loads(captured.out)
    assert summary["config_name"] == "always_pro"
    assert summary["split"] == "val"
    assert summary["n_total"] == summary["n_graded"] == 2
    assert summary["accuracy"] == 0.5
    assert summary["total_cost_usd"] == summary["cost_ci95_low"] == summary["cost_ci95_high"] == 0.04
    assert _read_records(path) == records


def test_checkpoint_split_isolation_duplicate_and_schema_guards(tmp_path):
    # F01: test records in checkpoint must not leak into val run, and invalid split rejected
    log_path = tmp_path / "mixed.jsonl"
    log_path.write_text(
        json.dumps({"id": "t1", "config_name": CONFIG, "split": "test", "correct": True, "cost_usd": 0.1}) + "\n",
        encoding="utf-8",
    )
    records = run_live_benchmark([], CONFIG, log_path, requester=lambda r, c: {}, split_name="val")
    assert records == []
    with pytest.raises(ValueError, match="split_name"):
        run_live_benchmark([], CONFIG, log_path, requester=lambda r, c: {}, split_name="TEST")

    # F02: duplicate IDs and incomplete records in checkpoint raise ValueError
    dup_path = tmp_path / "dup.jsonl"
    line = json.dumps({"id": "q1", "config_name": CONFIG, "split": "val", "correct": True}) + "\n"
    dup_path.write_text(line + line, encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate id"):
        run_live_benchmark([], CONFIG, dup_path, requester=lambda r, c: {}, split_name="val")

    bad_path = tmp_path / "bad.jsonl"
    bad_path.write_text(json.dumps({"id": "q1", "config_name": CONFIG, "split": "val"}) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing outcome fields"):
        run_live_benchmark([], CONFIG, bad_path, requester=lambda r, c: {}, split_name="val")


def test_runtime_grader_and_serialization_errors_checkpoint_once_and_strip_gold(tmp_path):
    # F03 + F04: gold never sent to requester; RuntimeError/grader/serialization errors checkpointed once
    seen_payloads = []

    def flaky_requester(row, config_name):
        seen_payloads.append(dict(row))
        if row["id"] == "q1":
            raise RuntimeError("proxy HTTP 500")
        if row["id"] == "q2":
            return {"answer": "42", "tier": "flash", "cost_usd": 0.01}
        return {"answer": "99", "tier": "pro", "cost_usd": float("nan")}

    def flaky_grader(text, gold):
        if text == "42":
            raise ValueError("grader crash")
        return True

    rows = [
        {"id": "q1", "split": "val", "question": "1+1?", "gold": "2", "answer": "2"},
        {"id": "q2", "split": "val", "question": "6*7?", "gold": "42"},
        {"id": "q3", "split": "val", "question": "9*11?", "gold": "99"},
    ]
    out = tmp_path / "errors.jsonl"
    first = run_live_benchmark(rows, CONFIG, out, requester=flaky_requester, grader=flaky_grader, split_name="val")
    second = run_live_benchmark(rows, CONFIG, out, requester=flaky_requester, grader=flaky_grader, split_name="val")
    assert len(seen_payloads) == 3  # no duplicate calls on resume
    assert all("gold" not in p and "answer" not in p for p in seen_payloads)
    assert [r["error"] for r in first] == ["RuntimeError", "grader_ValueError", "serialization_error"]
    assert all(r["correct"] is None for r in first)
    assert second == first


def test_bootstrap_ci_handles_missing_and_tier_plot_handles_nan(tmp_path):
    # F05: bootstrap_ci filters None before stat_fn
    low, high = bootstrap_ci([True, False, None, True], stat_fn=np.mean, n_bootstrap=50, seed=42)
    assert low is not None and high is not None and 0.0 <= low <= high <= 1.0
    assert bootstrap_ci([None, None], stat_fn=np.mean, n_bootstrap=50, seed=42) == (None, None)

    # F06: missing tier_pct_local or NaN tier_pct_flash must not hide subsequent bars
    df = pd.DataFrame([
        {
            "config_name": "router_main",
            "accuracy": 0.8,
            "total_cost_usd": 0.05,
            "latency_ms_p50": 100.0,
            "latency_ms_p95": 200.0,
            "tier_pct_local": np.nan,
            "tier_pct_flash": 40.0,
            "tier_pct_pro": 60.0,
        },
        {
            "config_name": "always_pro",
            "accuracy": 0.9,
            "total_cost_usd": 0.10,
            "latency_ms_p50": 300.0,
            "latency_ms_p95": 500.0,
            "tier_pct_local": 20.0,
            "tier_pct_flash": np.nan,
            "tier_pct_pro": 80.0,
        },
    ])
    paths = plot_live_benchmark_figures(df, tmp_path / "nan_figs")
    assert paths["tier_distribution"].stat().st_size > 0
