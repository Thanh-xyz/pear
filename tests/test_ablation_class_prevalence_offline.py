import socket

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import average_precision_score, roc_auc_score

from examples.ablation_class_prevalence_offline import (
    PREVALENCES, THRESHOLD, VARIANTS, analyze, canonical, class_weights,
    digest, make_fixture, run_example,
)


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError("AP315 network prohibited")
    for name in ("connect", "connect_ex"):
        monkeypatch.setattr(socket.socket, name, deny)
    monkeypatch.setattr(socket, "create_connection", deny)
    monkeypatch.setattr(socket, "getaddrinfo", deny)


def test_fixture_locked_and_reproducible():
    frame = make_fixture()
    before = frame.copy(deep=True)
    assert digest(frame.to_dict("records")) == "6c313585daf96a5eec4dba684dc27883d4c334e1e5f71b81c0bbbecf3cf9686e"
    assert all(isinstance(x, str) for x in frame.id)
    assert THRESHOLD == 0.5 and PREVALENCES == (0.2, 0.5, 0.8)
    first = run_example()
    assert canonical(first) == canonical(run_example())
    assert first["fit_calls"] == 0 and first["winner_selected"] is False
    assert first["average_precision_is_apgr"] is False
    assert first["api_usage"] is None and first["cost_usd"] is None
    for p in PREVALENCES:
        analyze(frame, class_weights(frame, p))
    pd.testing.assert_frame_equal(frame, before)


def test_conditional_distributions_paired_ids_and_weights():
    frame = make_fixture()
    for p, scenario in zip(PREVALENCES, run_example()["scenarios"], strict=True):
        weights = class_weights(frame, p)
        assert scenario["original_id_count"] == 8
        assert scenario["original_class_counts"] == {"0": 4, "1": 4}
        assert scenario["effective_total_weight"] == pytest.approx(8)
        assert scenario["effective_class_weights"] == pytest.approx({"0": 8*(1-p), "1": 8*p})
        assert [r["id"] for r in scenario["id_weights"]] == frame.id.tolist()
        assert [r["variant"] for r in scenario["metrics"]] == list(VARIANTS)
        for c in (0, 1):
            mask = frame.target.eq(c).to_numpy()
            assert weights[mask] / weights[mask].sum() == pytest.approx(np.ones(4)/4)
        for variant, row in zip(VARIANTS, scenario["metrics"], strict=True):
            prediction = frame[variant].ge(THRESHOLD).to_numpy()
            y = frame.target.to_numpy()
            counts = {"tp": weights[(y == 1) & prediction].sum(),
                      "fp": weights[(y == 0) & prediction].sum(),
                      "tn": weights[(y == 0) & ~prediction].sum(),
                      "fn": weights[(y == 1) & ~prediction].sum()}
            for key, value in counts.items():
                assert row[key] == pytest.approx(value)
            assert row["accuracy"] == pytest.approx((counts["tp"] + counts["tn"])/8)
            assert row["precision"] == pytest.approx(counts["tp"]/(counts["tp"]+counts["fp"]))
            assert row["precision"] == pytest.approx(row["precision_from_rates"])
            assert row["baseline_majority_accuracy"] == pytest.approx(max(p, 1-p))


def test_auc_invariant_but_ap_precision_accuracy_change():
    scenarios = run_example()["scenarios"]
    for i in range(2):
        rows = [s["metrics"][i] for s in scenarios]
        assert [r["roc_auc"] for r in rows] == pytest.approx([0.75]*3)
        assert rows[0]["average_precision"] < rows[1]["average_precision"] < rows[2]["average_precision"]
        assert rows[0]["precision"] < rows[1]["precision"] < rows[2]["precision"]
        assert rows[0]["recall"] == pytest.approx(rows[2]["recall"])
    assert scenarios[0]["metrics"][0]["accuracy"] != scenarios[2]["metrics"][0]["accuracy"]


def test_integer_replication_independently_matches_weighted_metrics():
    frame = make_fixture()
    for p in PREVALENCES:
        # Scale to exact integer multiplicities: class proportions 1:4, 1:1, 4:1.
        repeats = np.where(frame.target.eq(1), round(p*5), round((1-p)*5))
        expanded = frame.loc[frame.index.repeat(repeats)]
        result = analyze(frame, repeats)
        for variant, row in zip(VARIANTS, result["metrics"], strict=True):
            assert row["roc_auc"] == pytest.approx(roc_auc_score(expanded.target, expanded[variant]))
            assert row["average_precision"] == pytest.approx(average_precision_score(expanded.target, expanded[variant]))


def test_undefined_metrics_are_explicit_not_zero():
    frame = make_fixture()
    negative = analyze(frame.loc[frame.target.eq(0)])
    for row in negative["metrics"]:
        assert row["roc_auc"] is None and row["roc_auc_reason"] == "single_effective_class"
        assert row["average_precision"] is None
        assert row["average_precision_reason"] == "no_positive_mass"
        assert row["recall"] is None
    for variant in VARIANTS:
        frame[variant] = 0.1
    for row in analyze(frame)["metrics"]:
        assert row["precision"] is None
        assert row["precision_reason"] == "no_predicted_positive_mass"
        assert row["precision_from_rates"] is None
    for p in (0, 1):
        for row in analyze(frame, class_weights(frame, p))["metrics"]:
            assert row["roc_auc"] is None


@pytest.mark.parametrize("bad", [-0.1, 1.1, float("nan"), True])
def test_invalid_prevalence_rejected(bad):
    with pytest.raises(ValueError):
        class_weights(make_fixture(), bad)


@pytest.mark.parametrize("bad", [[0]*8, [-1]*8, [1]*7, [float("nan")]*8])
def test_invalid_weights_rejected(bad):
    with pytest.raises(ValueError):
        analyze(make_fixture(), bad)


def test_invalid_observations_and_missing_class_rejected():
    frame = make_fixture()
    with pytest.raises(ValueError, match="both original classes"):
        class_weights(frame.loc[frame.target.eq(0)], 0.5)
    frame.loc[0, "embedding_only"] = np.nan
    with pytest.raises(ValueError, match="finite numeric"):
        analyze(frame)
    frame = make_fixture()
    frame.loc[0, "id"] = frame.loc[1, "id"]
    with pytest.raises(ValueError, match="unique nonempty strings"):
        analyze(frame)
