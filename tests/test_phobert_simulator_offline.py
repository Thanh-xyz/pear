"""Integration parity of injected R4 inference and synthetic selected-tier replay."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

from examples.phobert_simulator_offline import (
    EXPECTED_ROUTES, EXPRESSIONS, PROBABILITIES, THRESHOLDS,
    fake_segmenter, make_router, run_example, synthetic_reviewed_join,
)
from src.labeling import TIERS


@pytest.mark.parametrize("batch_size", [1, 2, 3, 8])
def test_prediction_segmentation_batching_and_full_replay_parity(batch_size):
    result = run_example(batch_size=batch_size)
    rows = result["rows"]
    assert rows.id.tolist() == ["0001", "0002", "0003", "0004", "0005"]
    expected_text = [fake_segmenter(q) for q in rows.question]
    assert result["prediction_batches"] == [
        expected_text[start:start + batch_size] for start in range(0, 5, batch_size)]
    for text, expression in zip(expected_text, EXPRESSIONS):
        assert expression in text
        assert "Học_sinh" in text and "bao_nhiêu" in text
    np.testing.assert_allclose(result["probabilities"], PROBABILITIES)
    assert not np.allclose(result["probabilities"].sum(axis=1), 1)
    assert result["routes"] == EXPECTED_ROUTES
    assert result["details"].id.tolist() == rows.id.tolist() * len(THRESHOLDS)
    assert result["details"].question_sha256.tolist() == [
        sha256(q.encode()).hexdigest() for q in rows.question] * len(THRESHOLDS)


@pytest.mark.parametrize("threshold,accuracy,cost,mean_latency", [
    (0.0, .6, .15, 3), (.5, .8, 3.75, 75),
    (.6, .6, 5.64, 112.8), (1.0, .6, 15, 300),
])
def test_replay_agrees_with_hand_metrics_and_selected_columns(threshold, accuracy, cost, mean_latency):
    result = run_example()
    summary = result["summary"].set_index("threshold").loc[threshold]
    details = result["details"].query("threshold == @threshold")
    assert summary.accuracy == accuracy
    assert summary.cost_usd == pytest.approx(cost)
    assert summary.model_latency_mean_s == pytest.approx(mean_latency)
    assert summary.correct_observed == summary.cost_observed == summary.scope_rows == 5
    assert details.tier_index.tolist() == EXPECTED_ROUTES[threshold]
    for row, detail, tier_index in zip(result["rows"].to_dict("records"),
                                      details.to_dict("records"), EXPECTED_ROUTES[threshold]):
        tier = TIERS[tier_index]
        assert detail["correct"] == row[f"correct_{tier}"]
        assert detail["cost_usd"] == row[f"cost_usd_{tier}"]
        assert detail["model_latency_s"] == row[f"latency_s_{tier}"]
    assert details.router_overhead_s.isna().all()
    assert details.replay_plus_router_latency_s.isna().all()
    for prefix in ("router_overhead", "replay_plus_router"):
        assert summary[f"{prefix}_observed"] == 0
        assert summary[f"{prefix}_missing"] == 5
        for statistic in ("mean", "p50", "p95"):
            assert pd.isna(summary[f"{prefix}_{statistic}_s"])
    assert pd.isna(summary.billed_cost_usd)
    assert not summary.metrics_complete


def test_inference_does_not_mutate_join_or_depend_on_row_position():
    rows = synthetic_reviewed_join()
    before = rows.copy(deep=True)
    router, _ = make_router(rows, batch_size=2)
    order = [4, 0, 3, 1, 2]
    assert router.route(rows.iloc[order].question.tolist(), .5) == [1, 0, 0, 1, 2]
    pd.testing.assert_frame_equal(rows, before)


def test_fresh_process_runs_without_optional_ml_or_network():
    script = '''
import sys
class RejectOptional:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch', 'transformers', 'pyvi', 'onnxruntime'}:
            raise AssertionError(fullname)
def reject_network(event, args):
    if event in {'socket.connect', 'socket.getaddrinfo'}:
        raise AssertionError(event)
sys.meta_path.insert(0, RejectOptional())
sys.addaudithook(reject_network)
from examples.phobert_simulator_offline import main
main()
'''
    process = subprocess.run([sys.executable, "-B", "-c", script],
                             cwd=Path(__file__).resolve().parents[1],
                             capture_output=True, text=True, check=True)
    assert '"parity": "PASS"' in process.stdout
    assert '"phobert_cpu_latency_ms": null' in process.stdout
