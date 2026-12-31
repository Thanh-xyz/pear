from eval.plots_val_routers import _phobert, build


def test_phobert_keeps_cost_unknown_and_has_101_thresholds(tmp_path):
    source = tmp_path / "pred.jsonl"
    source.write_text(
        '{"id":"001","p_local":0.8,"p_flash":0.7,"p_pro":0.6,"correct_local":true,"correct_flash":true,"correct_pro":true}\n'
        '{"id":"002","p_local":0.2,"p_flash":0.8,"p_pro":0.9,"correct_local":false,"correct_flash":true,"correct_pro":true}\n',
        encoding="utf-8",
    )
    curve, metrics = _phobert(source)
    assert len(curve) == 101
    assert curve.cost_usd.isna().all()
    assert curve.loc[curve.tau.eq(0), "pro_tier_share"].iloc[0] == 0.0
    assert curve.loc[curve.tau.eq(1), "pro_tier_share"].iloc[0] == 1.0
    assert metrics["n"] == 2
    assert metrics["complete_tier_rows"] == 2
    assert metrics["baseline_local_accuracy_local_observed"] == 0.5
    assert metrics["baseline_local_accuracy_complete_tier"] == 0.5


def test_fixed_baseline_and_observed_denominator_when_selected_tier_is_missing(tmp_path):
    source = tmp_path / "mask.jsonl"
    source.write_text(
        '{"id":"a","p_local":0.8,"p_flash":0.1,"p_pro":0.1,"correct_local":true,"correct_flash":null,"correct_pro":null}\n'
        '{"id":"b","p_local":0.2,"p_flash":0.8,"p_pro":0.1,"correct_local":false,"correct_flash":true,"correct_pro":null}\n'
        '{"id":"c","p_local":0.2,"p_flash":0.1,"p_pro":0.9,"correct_local":true,"correct_flash":null,"correct_pro":true}\n',
        encoding="utf-8",
    )
    curve, metrics = _phobert(source)
    low = curve.loc[curve.tau.eq(0)].iloc[0]
    fallback = curve.loc[curve.tau.eq(1)].iloc[0]
    assert metrics["baseline_local_accuracy_local_observed"] == 2 / 3
    assert low.accuracy == metrics["baseline_local_accuracy_local_observed"]
    assert low.accuracy_denominator == low.n_total == 3
    assert fallback.n_total == 3
    assert fallback.correct_observed == fallback.accuracy_denominator == 1
    assert fallback.correct_missing == 2


def test_build_emits_hash_manifest_and_refreshes_outputs(tmp_path):
    out = tmp_path / "result"
    manifest = build(out)
    assert {"accuracy_by_tau.png", "threshold_metrics.csv", "router_metrics.csv", "manifest.json"} <= {p.name for p in out.iterdir()}
    assert all(len(value) == 64 for value in manifest["inputs"].values())
    assert build(out)["curve_rows"] == manifest["curve_rows"]


def test_build_includes_xlmr_and_explicit_baselines(tmp_path):
    out = tmp_path / "result"
    manifest = build(out)
    curves = __import__("pandas").read_csv(out / "threshold_metrics.csv")
    metrics = __import__("pandas").read_csv(out / "router_metrics.csv")
    assert "models/xlmr_router/val_predictions_xlmr.jsonl" in manifest["inputs"]
    assert {"XLM-R", "Random (expected)", "Always local", "Always pro"} <= set(curves.router)
    assert {"XLM-R", "Random (expected)", "Always local", "Always pro"} <= set(metrics.router)
    assert curves.loc[curves.router.eq("Random (expected)"), "accuracy"].notna().all()


def test_random_expectation_is_per_row_and_baselines_show_cohort_size(tmp_path):
    source = tmp_path / "random.jsonl"
    source.write_text(
        '{"id":"r1","p_local":0.3,"p_flash":0.3,"p_pro":0.3,"correct_local":true,"correct_flash":false,"correct_pro":false}\n'
        '{"id":"r2","p_local":0.3,"p_flash":0.3,"p_pro":0.3,"correct_local":false,"correct_flash":true,"correct_pro":true}\n'
        '{"id":"r3","p_local":0.3,"p_flash":0.3,"p_pro":0.3,"correct_local":true,"correct_flash":null,"correct_pro":null}\n',
        encoding="utf-8",
    )
    _, metrics = _phobert(source)
    # Per-row uniform-tier expectations: (1/3 + 2/3) / 2 = 1/2.
    assert metrics["random_expected_accuracy_complete_tier"] == 0.5
    from eval.plots_val_routers import _baselines
    baseline = __import__("pandas").DataFrame(_baselines("fixture", metrics))
    random = baseline.loc[baseline.router.eq("Random (expected)")].iloc[0]
    assert len(baseline) == 3
    assert __import__("pandas").isna(random.tau)
    assert random.n_total == 3 and random.cohort_n == 2
    assert random.rows_outside_cohort == 1
    assert __import__("pandas").isna(random.correct_missing)
