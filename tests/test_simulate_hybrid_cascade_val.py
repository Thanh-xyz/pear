from __future__ import annotations

import json

import pandas as pd

from scripts.simulate_hybrid_cascade_val import evaluate_policy, load_val_frame


def _frame() -> pd.DataFrame:
    return pd.DataFrame([
        {
            "id": "a", "source": "s", "split": "val", "question": "id:a", "label": 0,
            "p_local": 0.9, "p_flash": 0.1, "p_pro": 0.2,
            "correct_local": True, "correct_flash": None, "correct_pro": None,
            "cost_usd_local": None, "cost_usd_flash": None, "cost_usd_pro": None,
            "latency_s_local": None, "latency_s_flash": None, "latency_s_pro": None,
        },
        {
            "id": "b", "source": "s", "split": "val", "question": "id:b", "label": 1,
            "p_local": 0.4, "p_flash": 0.8, "p_pro": 0.2,
            "correct_local": False, "correct_flash": True, "correct_pro": None,
            "cost_usd_local": None, "cost_usd_flash": None, "cost_usd_pro": None,
            "latency_s_local": None, "latency_s_flash": None, "latency_s_pro": None,
        },
    ])


def test_unknown_skipped_is_bound_not_error():
    summary, details = evaluate_policy(_frame(), "always_pro")
    assert summary["correct_observed"] == 0
    assert summary["correct_missing"] == 2
    assert summary["accuracy_lower_bound"] == 0.0
    assert summary["accuracy_upper_bound"] == 1.0
    assert details["correctness_status"].tolist() == ["unknown_skipped", "unknown_skipped"]
    assert summary["cost_usd_total"] is None
    assert summary["latency_total_s"] is None


def test_hybrid_cascade_uses_cumulative_invocation_path():
    summary, details = evaluate_policy(_frame(), "hybrid_cascade", threshold=0.5)
    assert details["invoked_tiers"].tolist() == ["local", "flash"]
    assert details["final_tier"].tolist() == ["local", "flash"]
    assert summary["accuracy_lower_bound"] == 1.0
    assert summary["mean_tiers_invoked"] == 1.0


def test_loader_intersects_assigned_labels_and_predictions(tmp_path):
    labels = tmp_path / "labels-cascade.jsonl"
    labels.write_text("\n".join([
        json.dumps({"id": "a", "status": "assigned", "label": 0,
                    "correct_local": True, "correct_flash": None, "correct_pro": None}),
        json.dumps({"id": "test", "status": "assigned", "label": 3,
                    "correct_local": False, "correct_flash": False, "correct_pro": False}),
    ]) + "\n", encoding="utf-8")
    preds = tmp_path / "val_predictions_phobert.jsonl"
    preds.write_text(json.dumps({"id": "a", "source": "s", "p_local": 0.9,
                                 "p_flash": 0.1, "p_pro": 0.2}) + "\n", encoding="utf-8")
    frame = load_val_frame(labels, preds)
    assert frame.id.tolist() == ["a"]
    assert frame.split.tolist() == ["val"]
