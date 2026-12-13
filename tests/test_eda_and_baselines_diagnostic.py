"""Unit tests for scripts/audit_eda_and_baselines_diagnostic.py."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from scripts.audit_eda_and_baselines_diagnostic import (
    compute_baselines_b0_b3_oracle,
    compute_non_monotonicity,
    run_audit,
)


def _sample_rows() -> list[dict]:
    return [
        {
            "id": "q1",
            "group_id": "g1",
            "source": "vimathqa",
            "split": "train",
            "label": 0,
            "label_status": "assigned",
            "correct_local": True,
            "correct_flash": True,
            "correct_pro": True,
            "cost_usd_local": 0.0,
            "cost_usd_flash": 0.0001,
            "cost_usd_pro": 0.0010,
            "latency_s_local": 1.0,
            "latency_s_flash": 2.0,
            "latency_s_pro": 3.0,
            "output_tokens_local": 50,
            "output_tokens_flash": 40,
            "output_tokens_pro": 80,
            "thinking_tokens_local": None,
            "thinking_tokens_flash": 100,
            "thinking_tokens_pro": 300,
            "question_content_sha256": "h1",
        },
        {
            "id": "q2",
            "group_id": "g2",
            "source": "math_vi",
            "split": "train",
            "label": 0,
            "label_status": "assigned",
            "correct_local": True,
            "correct_flash": False,
            "correct_pro": False,  # non-monotonic: local ok, pro wrong
            "cost_usd_local": 0.0,
            "cost_usd_flash": 0.0002,
            "cost_usd_pro": 0.0020,
            "latency_s_local": 2.0,
            "latency_s_flash": 3.0,
            "latency_s_pro": 5.0,
            "output_tokens_local": 60,
            "output_tokens_flash": 50,
            "output_tokens_pro": 90,
            "thinking_tokens_local": None,
            "thinking_tokens_flash": 150,
            "thinking_tokens_pro": 500,
            "question_content_sha256": "h2",
        },
        {
            "id": "q3",
            "group_id": "g3",
            "source": "math_vi",
            "split": "train",
            "label": 1,
            "label_status": "assigned",
            "correct_local": False,
            "correct_flash": True,
            "correct_pro": True,
            "cost_usd_local": 0.0,
            "cost_usd_flash": 0.0003,
            "cost_usd_pro": 0.0030,
            "latency_s_local": 3.0,
            "latency_s_flash": 4.0,
            "latency_s_pro": 6.0,
            "output_tokens_local": 70,
            "output_tokens_flash": 60,
            "output_tokens_pro": 100,
            "thinking_tokens_local": None,
            "thinking_tokens_flash": 200,
            "thinking_tokens_pro": 600,
            "question_content_sha256": "h3",
        },
        {
            "id": "q4",
            "group_id": "g4",
            "source": "math_vi",
            "split": "train",
            "label": 3,
            "label_status": "assigned",
            "correct_local": False,
            "correct_flash": False,
            "correct_pro": False,  # all wrong -> Oracle falls back to local
            "cost_usd_local": 0.0,
            "cost_usd_flash": 0.0004,
            "cost_usd_pro": 0.0040,
            "latency_s_local": 4.0,
            "latency_s_flash": 5.0,
            "latency_s_pro": 7.0,
            "output_tokens_local": 80,
            "output_tokens_flash": 70,
            "output_tokens_pro": 110,
            "thinking_tokens_local": None,
            "thinking_tokens_flash": 250,
            "thinking_tokens_pro": 700,
            "question_content_sha256": "h4",
        },
        {
            # Val row must NEVER be loaded
            "id": "q_val",
            "group_id": "g_val",
            "source": "vimathqa",
            "split": "val",
            "label": 0,
            "label_status": "assigned",
            "correct_local": True,
            "correct_flash": True,
            "correct_pro": True,
            "cost_usd_local": 0.0,
            "cost_usd_flash": 0.0001,
            "cost_usd_pro": 0.0010,
            "latency_s_local": 1.0,
            "latency_s_flash": 2.0,
            "latency_s_pro": 3.0,
            "output_tokens_local": 50,
            "output_tokens_flash": 40,
            "output_tokens_pro": 80,
            "thinking_tokens_local": None,
            "thinking_tokens_flash": 100,
            "thinking_tokens_pro": 300,
            "question_content_sha256": "hv",
        },
    ]


def test_non_monotonicity_counts():
    df = pd.DataFrame([r for r in _sample_rows() if r["split"] == "train"])
    nm = compute_non_monotonicity(df)
    assert nm["n_rows"] == 4
    assert nm["overall"]["local_ok_pro_wrong"] == 1
    assert nm["overall"]["local_ok_pro_wrong_ids"] == ["q2"]
    assert nm["overall"]["local_ok_flash_wrong"] == 1
    assert nm["overall"]["flash_ok_pro_wrong"] == 0


def test_oracle_fallback_local_and_b3():
    df = pd.DataFrame([r for r in _sample_rows() if r["split"] == "train"])
    bdf, summary = compute_baselines_b0_b3_oracle(df, seed=42)
    # Oracle: q1->local(0), q2->local(0), q3->flash(0.0003), q4->local(0)
    assert summary["B_star_Oracle_tier_order"]["correct_count"] == 3
    assert summary["B_star_Oracle_tier_order"]["cost_total_usd"] == pytest.approx(0.0003)
    assert summary["oracle_tier_counts"] == {"local": 3, "flash": 1, "pro": 0}
    # B2 total cost = 0.001 + 0.002 + 0.003 + 0.004 = 0.010
    assert summary["B2_pro"]["cost_total_usd"] == pytest.approx(0.010)
    assert summary["b2_vs_oracle_cost_savings_pct"] == pytest.approx(0.97)
    assert len(bdf[bdf["policy"].str.startswith("B3_expected_")]) == 11
    assert len(bdf[bdf["policy"].str.startswith("B3_realized_")]) == 11


def test_run_audit_end_to_end_excludes_val(tmp_path: Path):
    labels_p = tmp_path / "labels.jsonl"
    ds_p = tmp_path / "dataset.jsonl"
    with labels_p.open("w", encoding="utf-8") as f:
        for r in _sample_rows():
            f.write(json.dumps(r) + "\n")
    with ds_p.open("w", encoding="utf-8") as f:
        for idx, r in enumerate(_sample_rows()):
            f.write(json.dumps({
                "id": r["id"],
                "source": r["source"],
                "split": r["split"],
                "question": f"Câu hỏi toán số {idx}",
                "level": 3.0 if r["source"] == "math_vi" else None,
            }) + "\n")

    out_dir = tmp_path / "out"
    summary = run_audit(labels_p, ds_p, out_dir, seed=42)
    assert summary["inputs"]["train_assigned_rows"] == 4
    assert summary["inputs"]["val_rows_loaded"] == 0
    assert summary["inputs"]["test_rows_loaded"] == 0
    assert summary["diagnostic_only"] is True
    for artifact_path in summary["artifacts"].values():
        assert Path(artifact_path).exists()
