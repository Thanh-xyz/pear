"""Hand-computed synthetic replay, missingness and provenance tests."""
from copy import deepcopy
from hashlib import sha256
import json

import pandas as pd
import pytest

from scripts.run_baselines import main
from src.baseline_examples import synthetic_baseline_inputs
from src.baselines import baseline_figure, baseline_report
from src.labeling import TIERS


def replay(inputs=None, **kwargs):
    data, identity, contract, responses = inputs or synthetic_baseline_inputs()
    return baseline_report(data, identity, responses, contract=contract, **kwargs)


def by_policy(report):
    return {r["policy"]: r for r in report["results"]}


def test_hand_computed_baselines_and_oracle_are_not_provider_measurements():
    result = replay()
    rows = by_policy(result)
    assert result["status"] == "READY" and result["coverage"]["scope_rows"] == 4
    assert result["evidence_kind"] == "synthetic_fixture"
    assert [rows[f"B{i}_{t}"]["accuracy"] for i, t in enumerate(TIERS)] == [.25, .5, .5]
    assert rows["B0_local"]["cost_usd"] == pytest.approx(.043)
    assert rows["B1_flash"]["cost_usd"] == pytest.approx(.032)
    assert rows["B2_pro"]["cost_usd"] == pytest.approx(.2)
    assert rows["B0_local"]["latency_p50_s"] == 2.5
    assert rows["B0_local"]["latency_p95_s"] == pytest.approx(3.85)
    assert rows["B*_tier_order"]["accuracy"] == rows["B*_observed_cost"]["accuracy"] == .75
    assert rows["B*_tier_order"]["pgr"] == 2  # non-monotonic truth permits >1
    assert rows["B*_tier_order"]["cost_usd"] == pytest.approx(.101)
    assert rows["B*_observed_cost"]["cost_usd"] == pytest.approx(.063)
    assert rows["B*_observed_cost"]["latency_mean_s"] == 5.5
    assert result["routes"]["B*_tier_order"][0]["tier"] == "local"
    assert result["routes"]["B*_observed_cost"][0]["tier"] == "flash"
    for p in ["B*_tier_order", "B*_observed_cost"]:
        assert result["routes"][p][-1]["tier"] == "local"  # label3 not dropped or free
        assert rows[p]["rows"] == 4
    json.dumps(result, allow_nan=False)


def test_binary_random_endpoints_expectation_and_no_invented_quantiles():
    result = replay()
    actual, expected = result["random_realized"], result["random_expectation"]
    assert len(actual) == len(expected) == 11
    assert actual[0]["strong_call_share"] == 0 and actual[-1]["strong_call_share"] == 1
    assert expected[5]["accuracy"] == .375
    assert expected[5]["cost_usd"] == pytest.approx(.1215)
    assert expected[5]["latency_mean_s"] == 7.5
    assert expected[5]["latency_p50_s"] is expected[5]["latency_p95_s"] is None
    assert all(r["metric_kind"].startswith("analytic") for r in expected)
    metrics = result["curve_metrics"]["analytic_expectation"]
    assert metrics["apgr_trapezoid"] == pytest.approx(.5)
    assert metrics["cpt50_observed_grid"] == .5 and metrics["cpt80_observed_grid"] == .8
    assert any(r["strong_call_share"] != r["requested_pro_share"] for r in actual)
    assert all(r["strong_call_share"] <= s["strong_call_share"] for r, s in zip(actual, actual[1:]))


def test_random_routes_stable_by_id_not_input_order_or_answers():
    data, identity, contract, responses = synthetic_baseline_inputs()
    a = replay((data, identity, contract, responses), seed=42)
    b = replay((data.sample(frac=1, random_state=9), identity, contract, responses), seed=42)
    assert a == b
    reordered = {t: list(reversed(rows)) for t, rows in responses.items()}
    assert replay((data, identity, contract, reordered), seed=42) == a
    c = replay(seed=987)
    assert any(a["routes"][p] != c["routes"][p] for p in a["routes"] if p.startswith("B3"))


def test_missing_response_blocks_full_scope_instead_of_dropping_row():
    inputs = list(synthetic_baseline_inputs())
    inputs[3]["pro"] = inputs[3]["pro"][1:]
    result = replay(inputs)
    assert result["status"] == "INCOMPLETE"
    assert result["coverage"]["assigned_rows"] == 3 and result["coverage"]["unknown_rows"] == 1
    assert result["results"] == result["random_realized"] == []
    assert result["curve_metrics"] is None and result["routes"] == {}


def test_missing_cost_keeps_accuracy_but_blocks_usd_oracle_and_plot():
    inputs = list(synthetic_baseline_inputs())
    inputs[3]["flash"][0]["cost_usd"] = None
    result = replay(inputs)
    assert result["status"] == "READY"
    assert result["oracle_cost_status"] == "BLOCKED_UNKNOWN_CORRECT_COST"
    assert result["oracle_cost_ambiguous_ids"] == ["synthetic-val-000"]
    assert "B*_observed_cost" not in by_policy(result)
    assert by_policy(result)["B1_flash"]["cost_usd"] is None
    assert by_policy(result)["B1_flash"]["known_cost_subtotal_usd"] == .03
    assert by_policy(result)["B1_flash"]["accuracy"] == .5
    with pytest.raises(ValueError, match="costs"):
        baseline_figure(result)


def test_missing_false_tier_cost_does_not_block_correct_tier_oracle():
    inputs = list(synthetic_baseline_inputs())
    inputs[3]["pro"][0]["cost_usd"] = None  # pro wrong on this row
    result = replay(inputs)
    assert result["oracle_cost_status"] == "READY"
    assert by_policy(result)["B2_pro"]["cost_usd"] is None
    assert result["random_expectation"][0]["cost_usd"] == pytest.approx(.043)
    assert result["random_expectation"][1]["cost_usd"] is None


def test_all_wrong_fallback_unknown_cost_is_not_zero():
    inputs = list(synthetic_baseline_inputs())
    inputs[3]["local"][3]["cost_usd"] = None
    result = replay(inputs)
    assert result["oracle_cost_status"] == "READY"
    for p in ["B*_tier_order", "B*_observed_cost"]:
        assert by_policy(result)[p]["cost_usd"] is None
        assert by_policy(result)[p]["cost_missing"] == 1


def test_missing_latency_has_explicit_subset_denominator():
    inputs = list(synthetic_baseline_inputs())
    inputs[3]["local"][0]["extra"]["latency_scope"] = "legacy_unknown"
    row = by_policy(replay(inputs))["B0_local"]
    assert row["latency_missing"] == 1 and row["latency_observed"] == 3
    assert row["latency_mean_s"] is None and row["latency_p50_s"] == 3


@pytest.mark.parametrize("field,value", [("model", "wrong"), ("generation_config_sha256", "f"*64),
    ("question_content_sha256", "f"*64), ("dataset_sha256", "f"*64)])
def test_strict_identity_validation_precedes_metrics(field, value):
    inputs = list(synthetic_baseline_inputs())
    inputs[3]["local"][0][field] = value
    with pytest.raises(ValueError): replay(inputs)


def test_grade_mismatch_and_truncation_remain_unknown():
    inputs = list(synthetic_baseline_inputs())
    inputs[3]["pro"][0]["finish_reason"] = "MAX_TOKENS"
    inputs[3]["local"][1]["correct"] = True
    result = replay(inputs)
    assert result["coverage"]["unknown_rows"] == 2
    assert {f["code"] for f in result["findings"]} == {"incomplete_or_unverified_finish", "logged_grade_disagrees_with_shared_grader"}


def test_split_and_check_only_do_not_mix_denominators():
    report = replay(split="test")
    assert report["coverage"]["scope_rows"] == 4
    assert all(r["id"].startswith("synthetic-test-") for r in report["routes"]["B0_local"])
    blocked = replay(check_only=True)
    assert blocked["status"] == "READY" and blocked["results"] == []
    with pytest.raises(ValueError, match="declared split"):
        replay(scope_ids=["synthetic-val-000", "synthetic-test-000"])
    with pytest.raises(ValueError): replay(scope_ids=["synthetic-val-000"]*2)
    with pytest.raises(ValueError): replay(split="train")


def test_tied_cost_oracle_uses_declared_tier_order_and_nonpositive_gap_is_unknown():
    inputs = list(synthetic_baseline_inputs())
    inputs[3]["flash"][0]["cost_usd"] = .04
    result = replay(inputs, scope_ids=["synthetic-val-000"])
    assert result["routes"]["B*_observed_cost"][0]["tier"] == "local"
    assert by_policy(result)["B0_local"]["pgr"] is None  # local1 > pro0
    assert all(v is None for v in result["curve_metrics"]["realized"].values())


@pytest.mark.parametrize("shares", [[0,.5], [0,1,1], [0,True,1], [0,float('nan'),1], [0,-.1,1], []])
def test_invalid_share_grid(shares):
    with pytest.raises(ValueError): replay(shares=shares)


@pytest.mark.parametrize("seed", [-1, True, 1.2])
def test_invalid_seed(seed):
    with pytest.raises(ValueError): replay(seed=seed)


def test_small_scope_duplicate_realized_shares_have_explicit_policy():
    result = replay(scope_ids=["synthetic-val-001"])
    assert len(result["random_realized"]) == 11
    assert len({r["strong_call_share"] for r in result["random_realized"]}) == 2
    assert result["curve_metrics"]["realized"]["apgr_trapezoid"] == .5


def test_inputs_not_mutated_and_figure_is_synthetic_and_zero_based():
    inputs = synthetic_baseline_inputs()
    before_frame, before_rest = inputs[0].copy(deep=True), deepcopy(inputs[1:])
    result = replay(inputs)
    pd.testing.assert_frame_equal(inputs[0], before_frame)
    assert inputs[1:] == before_rest
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig = baseline_figure(result)
    assert "SYNTHETIC" in fig.axes[0].get_title()
    assert fig.axes[0].get_xlim()[0] == fig.axes[0].get_ylim()[0] == 0
    plt.close(fig)
    with pytest.raises(ValueError): baseline_figure(replay(check_only=True))


def test_cli_strict_readiness_export_and_overwrite_guard(tmp_path, capsys):
    data, _, contract, responses = synthetic_baseline_inputs()
    path = tmp_path / "dataset.jsonl"
    path.write_text(data.to_json(orient="records", lines=True, force_ascii=False))
    digest = sha256(path.read_bytes()).hexdigest()
    manifest = dict(version="synthetic-cli", files=[dict(path=path.name, size_bytes=path.stat().st_size, sha256=digest)])
    path.with_name("manifest.json").write_text(json.dumps(manifest))
    identity = dict(dataset_version="synthetic-cli", dataset_sha256=digest,
                    dataset_manifest_sha256=sha256(path.with_name("manifest.json").read_bytes()).hexdigest())
    contract.update(identity)
    cp = tmp_path / "contract.json"; cp.write_text(json.dumps(contract))
    root = tmp_path / "synthetic-responses"
    out = tmp_path / "summary.json"
    args = ["--data", str(path), "--contract", str(cp), "--responses-dir", str(root)]
    assert main(args + ["--summary-output", str(out)]) == 2
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "INCOMPLETE" and report["coverage"]["unknown_rows"] == 4
    assert report["results"] == [] and not root.exists()
    assert json.loads(out.read_text()) == report
    with pytest.raises(ValueError, match="overwrite"): main(args + ["--summary-output", str(out)])
    ns = root / (identity["dataset_version"] + "-" + digest[:12]); ns.mkdir(parents=True)
    for t, rows in responses.items():
        for r in rows: r.update(identity)
        (ns / (t+".jsonl")).write_text("".join(json.dumps(r)+"\n" for r in rows))
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["coverage"]["assigned_rows"] == 4
    assert main(args+["--check-only"]) == 0
    assert json.loads(capsys.readouterr().out)["results"] == []
    assert sha256(path.read_bytes()).hexdigest() == digest


def test_cli_rejects_unpinned_train_and_wrong_pilot_scope():
    args = ["--data","unused","--contract","unused","--responses-dir","unused"]
    with pytest.raises(SystemExit): main(args+["--split","train"])
    with pytest.raises(SystemExit): main(args+["--allow-train-pilot"])


def test_missing_contract_fails_before_empty_response_readiness():
    data, identity, _, _ = synthetic_baseline_inputs()
    with pytest.raises(ValueError, match="contract"):
        baseline_report(data, identity, {}, contract=None)


@pytest.mark.parametrize("defect", ["identity", "split", "unknown_id", "duplicate_ids"])
def test_cli_pinned_scope_validation(defect, monkeypatch, tmp_path):
    data, identity, contract, _ = synthetic_baseline_inputs()
    data = data.loc[data.split.eq("val")].copy()
    data["split"] = "train"
    monkeypatch.setattr("scripts.run_baselines.load_dataset", lambda path: (data, identity))
    cp = tmp_path / "contract.json"; cp.write_text(json.dumps(contract))
    selection = {**identity, "split":"train", "selected_ids":data.id.tolist()}
    if defect == "identity": selection["dataset_sha256"] = "f"*64
    elif defect == "split": selection["split"] = "test"
    elif defect == "unknown_id": selection["selected_ids"] = ["not-in-dataset"]
    else: selection["selected_ids"] = [data.iloc[0].id]*2
    sp = tmp_path / "selection.json"; sp.write_text(json.dumps(selection))
    with pytest.raises(ValueError):
        main(["--data","unused","--contract",str(cp),"--responses-dir",str(tmp_path/"absent"),
              "--split","train","--allow-train-pilot","--scope-selection",str(sp)])
