"""Tests for scripts/check_report_numbers.py."""

from __future__ import annotations

import json
from pathlib import Path

from scripts import check_report_numbers as crn


def _write_report(root: Path, rel_path: str, content: str) -> Path:
    target = root / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target


def test_pending_counts_default_vs_strict(tmp_path: Path) -> None:
    _write_report(
        tmp_path,
        "report/draft.md",
        "\n".join(
            [
                "# Draft",
                "| B0 | [PENDING_VAL_RESULT] | [PENDING_VAL_RESULT] |",
                "| B1 | [PENDING_TEST_RESULT] |",
            ]
        ),
    )
    _write_report(
        tmp_path,
        "report/slides_outline.md",
        "# Slides\n- Item TODO\n- Item [PENDING_CUSTOM]\n",
    )

    res_default = crn.run_report_check(tmp_path, strict=False)
    assert res_default["overall_status"] == "PASS"
    assert res_default["reconciliation"]["status"] == "results_dir_missing"
    assert "results_dir_missing" in res_default["warnings"]
    assert "pending_or_todo_remaining" in res_default["warnings"]
    assert res_default["pending"]["total"] == 5
    assert res_default["pending"]["by_group"] == {"VAL": 2, "TEST": 1, "other": 2}
    assert res_default["pending"]["by_file"]["report/draft.md"]["total"] == 3
    assert res_default["pending"]["by_file"]["report/slides_outline.md"]["total"] == 2
    assert crn.main(["--root", str(tmp_path)]) == 0

    res_strict = crn.run_report_check(tmp_path, strict=True)
    assert res_strict["overall_status"] == "FAIL"
    assert "pending_or_todo_remaining" in res_strict["blocking_issues"]
    assert crn.main(["--root", str(tmp_path), "--strict"]) == 2


def test_image_links_valid_broken_and_fenced(tmp_path: Path) -> None:
    img = tmp_path / "report" / "figs" / "pareto.png"
    img.parent.mkdir(parents=True, exist_ok=True)
    img.write_bytes(b"PNG")

    _write_report(
        tmp_path,
        "report/draft.md",
        "\n".join(
            [
                "![Valid](figs/pareto.png \"Pareto\")",
                "![External](https://example.com/chart.png)",
                "```markdown",
                "![Ignored in fence](figs/does_not_exist.png)",
                "```",
            ]
        ),
    )
    _write_report(
        tmp_path,
        "report/slides_outline.md",
        "![Missing](figs/missing_chart.png)\n",
    )

    exit_code = crn.main(["--root", str(tmp_path)])
    assert exit_code == 2

    res = crn.run_report_check(tmp_path)
    assert res["overall_status"] == "FAIL"
    assert res["images"]["checked_count"] == 2
    assert res["images"]["valid_count"] == 1
    assert res["images"]["broken_count"] == 1
    assert res["images"]["broken"][0]["file"] == "report/slides_outline.md"
    assert res["images"]["broken"][0]["target"] == "figs/missing_chart.png"


def test_reconcile_numbers_within_tolerance_and_pending_cells(tmp_path: Path) -> None:
    results_dir = tmp_path / "report" / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    (results_dir / "val_summary.csv").write_text(
        "system,accuracy,apgr\nB0,0.71234,0.5000\nR3,0.84472,0.77644\n",
        encoding="utf-8",
    )
    (results_dir / "test_metrics.json").write_text(
        json.dumps({"router": {"latency_p50_s": 21.784}}),
        encoding="utf-8",
    )

    _write_report(
        tmp_path,
        "report/draft.md",
        "\n".join(
            [
                "<!-- metric_table: val_summary.csv key_col=system scale=1.0 tol=0.001 -->",
                "| system | apgr |",
                "|---|---:|",
                "| `R3` | **0,7764** |",
                "| `B0` | [PENDING_VAL_RESULT] |",
                "",
                "Latency p50 = 21,78 s <!-- metric: test_metrics.json path=router.latency_p50_s tol=0.01 -->",
            ]
        ),
    )
    _write_report(
        tmp_path,
        "report/slides_outline.md",
        "\n".join(
            [
                "### Slide 12",
                "| Hệ thống | Accuracy |",
                "|---|---:|",
                "| R3 | 84,47% |",
            ]
        ),
    )
    mapping_path = results_dir / "metrics_map.json"
    mapping_path.write_text(
        json.dumps(
            [
                {
                    "id": "slide_r3_acc",
                    "report_file": "report/slides_outline.md",
                    "table_heading": "Slide 12",
                    "row_key": "R3",
                    "column": "Accuracy",
                    "source_file": "val_summary.csv",
                    "source_key_col": "system",
                    "source_key_val": "R3",
                    "source_col": "accuracy",
                    "scale": 100.0,
                    "tol": 0.01,
                }
            ]
        ),
        encoding="utf-8",
    )

    res = crn.run_report_check(tmp_path, tol=0.001)
    assert res["overall_status"] == "PASS"
    assert res["reconciliation"]["status"] == "ok"
    assert res["reconciliation"]["matched_count"] == 3
    assert res["reconciliation"]["pending_skipped_count"] == 1
    assert res["reconciliation"]["mismatch_count"] == 0
    assert crn.main(["--root", str(tmp_path), "--tol", "0.001"]) == 0


def test_reconcile_detects_hand_copied_mismatch(tmp_path: Path) -> None:
    results_dir = tmp_path / "report" / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    (results_dir / "test_summary.csv").write_text(
        "system,accuracy\nB2,0.9120\n",
        encoding="utf-8",
    )
    _write_report(
        tmp_path,
        "report/draft.md",
        "<!-- metric_table: test_summary.csv key_col=system scale=100 -->\n"
        "| system | accuracy |\n|---|---:|\n| B2 | 95.00% |\n",
    )
    _write_report(tmp_path, "report/slides_outline.md", "# Slides\n")

    res = crn.run_report_check(tmp_path, tol=0.05)
    assert res["overall_status"] == "FAIL"
    assert "number_mismatch" in res["blocking_issues"]
    assert res["reconciliation"]["mismatch_count"] == 1
    mm = res["reconciliation"]["mismatches"][0]
    assert mm["actual"] == 95.0
    assert mm["expected"] == 91.2
    assert crn.main(["--root", str(tmp_path), "--tol", "0.05"]) == 2


def test_empty_results_dir_is_handled_gracefully(tmp_path: Path) -> None:
    (tmp_path / "report" / "results").mkdir(parents=True, exist_ok=True)
    _write_report(tmp_path, "report/draft.md", "# Draft\n")
    _write_report(tmp_path, "report/slides_outline.md", "# Slides\n")

    res = crn.run_report_check(tmp_path)
    assert res["overall_status"] == "PASS"
    assert res["reconciliation"]["status"] == "results_dir_empty"
    assert "results_dir_empty" in res["warnings"]


def test_live_repo_reports_smoke() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    res_default = crn.run_report_check(repo_root, strict=False)
    assert res_default["overall_status"] == "PASS"
    assert res_default["images"]["broken_count"] == 0
    assert res_default["reconciliation"]["mismatch_count"] == 0
    assert res_default["pending"]["total"] > 0
    assert crn.main(["--root", str(repo_root)]) == 0
    assert crn.main(["--root", str(repo_root), "--strict"]) == 2
