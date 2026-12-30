"""Offline unit & regression tests for scripts/run_heldout_eval.py."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from scripts.run_heldout_eval import (
    ALLOWED_ROUTERS,
    _baseline_rows_and_oracle,
    _evaluate_choices,
    _load_assigned_split_df,
    _select_tau,
    inspect_split_coverage,
    main,
    run_heldout_eval,
)


def _write_jsonl(path: Path, rows: list[dict]) -> Path:
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    return path


def _make_synthetic_bundle(
    tmp_path: Path,
    *,
    val_unknown_count: int = 0,
    test_unknown_count: int = 0,
    overlap_group: bool = False,
    missing_pro_cost: bool = False,
) -> tuple[Path, Path]:
    dataset_rows = []
    label_rows = []
    split_specs = [("train", 16), ("val", 8), ("test", 8)]
    sources = ["ViGSM8K", "ViMathQA", "MATH", "VNHSGE"]
    idx = 0
    for split, count in split_specs:
        for i in range(count):
            rid = f"{split}-{i:03d}"
            gid = "shared-leak-group" if (overlap_group and i == 0 and split in ("train", "val", "test")) else f"g-{split}-{i}"
            easy = (i % 2 == 0)
            q = (f"Tính tổng đơn giản {i} + {i + 1}" if easy else f"Giải phương trình phức tạp tích phân x^{i + 2} = {i + 5}")
            dataset_rows.append({"id": rid, "split": split, "group_id": gid, "source": sources[i % 4], "question": q, "gold": str(i)})

            is_unknown = (split == "val" and i < val_unknown_count) or (split == "test" and i < test_unknown_count)
            if is_unknown:
                label_rows.append({
                    "id": rid, "split": split, "group_id": gid, "source": sources[i % 4],
                    "label_status": "unknown", "label": None,
                    "correct_local": None, "correct_flash": None, "correct_pro": None,
                    "cost_usd_local": 0.0, "cost_usd_flash": None, "cost_usd_pro": None,
                })
            else:
                c_local = easy
                c_flash = True if easy else (i % 4 == 1)
                c_pro = True
                lbl = 0 if c_local else (1 if c_flash else 2)
                cost_pro = None if (missing_pro_cost and split == "val" and i == 0) else 0.004
                label_rows.append({
                    "id": rid, "split": split, "group_id": gid, "source": sources[i % 4],
                    "label_status": "assigned", "label": lbl,
                    "correct_local": c_local, "correct_flash": c_flash, "correct_pro": c_pro,
                    "cost_usd_local": 0.0, "cost_usd_flash": 0.001, "cost_usd_pro": cost_pro,
                })
            idx += 1

    ds_path = _write_jsonl(tmp_path / "dataset.jsonl", dataset_rows)
    lbl_path = _write_jsonl(tmp_path / "labels.jsonl", label_rows)
    return ds_path, lbl_path


def test_incomplete_val_or_test_fails_closed_exit_2(tmp_path):
    ds_path, lbl_path = _make_synthetic_bundle(tmp_path, val_unknown_count=1, test_unknown_count=0)
    out = tmp_path / "results"
    rc_check, rep_check = run_heldout_eval(mode="check", labels_path=lbl_path, dataset_path=ds_path)
    assert rc_check == 2
    assert rep_check["status"] == "LABELS_INCOMPLETE"
    assert rep_check["coverage"]["val_ready"] is False
    assert rep_check["coverage"]["test_ready"] is False

    rc_val, rep_val = run_heldout_eval(mode="val", labels_path=lbl_path, dataset_path=ds_path, output_dir=out)
    assert rc_val == 2
    assert rep_val["status"] == "BLOCKED_VAL_LABELS_INCOMPLETE"
    assert not (out / "val_summary.csv").exists()


def test_test_mode_requires_confirm_flag_and_val_lock(tmp_path):
    ds_path, lbl_path = _make_synthetic_bundle(tmp_path)
    out = tmp_path / "results"

    rc_no_flag, rep_no_flag = run_heldout_eval(
        mode="test", labels_path=lbl_path, dataset_path=ds_path, output_dir=out, confirm_test_once=False
    )
    assert rc_no_flag == 2
    assert rep_no_flag["status"] == "BLOCKED_TEST_GUARD"

    rc_no_lock, rep_no_lock = run_heldout_eval(
        mode="test", labels_path=lbl_path, dataset_path=ds_path, output_dir=out, confirm_test_once=True, val_lock_file=None
    )
    assert rc_no_lock == 2
    assert rep_no_lock["status"] == "BLOCKED_TEST_GUARD"


def test_full_val_lock_then_one_shot_test_and_block_second_run(tmp_path):
    ds_path, lbl_path = _make_synthetic_bundle(tmp_path)
    out = tmp_path / "results"

    assert main(["--mode", "check", "--labels", str(lbl_path), "--dataset", str(ds_path), "--json"]) == 0

    rc_val, rep_val = run_heldout_eval(
        mode="val", labels_path=lbl_path, dataset_path=ds_path, output_dir=out, seed=42, n_bootstrap=50
    )
    assert rc_val == 0
    assert rep_val["status"] == "COMPLETED"
    lock_path = Path(rep_val["val_lock_file"])
    assert lock_path.is_file()
    val_df = pd.read_csv(out / "val_summary.csv")
    assert {"B0_local", "B1_flash", "B2_pro", "B_star_oracle", "R2_tfidf_binary"}.issubset(set(val_df["system"]))
    assert {"tau_selection_reason", "tau_fallback_used"}.issubset(val_df.columns)
    val_by_sys = val_df.set_index("system")
    assert pd.isna(val_by_sys.loc["B0_local", "tau_selection_reason"])
    assert pd.isna(val_by_sys.loc["B0_local", "tau_fallback_used"])
    assert rep_val["val_lock"]["tau_selection_reason"] in {
        "target_accuracy_met",
        "fallback_max_tau_no_threshold_met_target",
    }
    assert isinstance(rep_val["val_lock"]["tau_fallback_used"], bool)
    selected_router = rep_val["val_lock"]["selected_router"]
    assert val_by_sys.loc[selected_router, "tau_selection_reason"] == rep_val["val_lock"]["tau_selection_reason"]
    assert bool(val_by_sys.loc[selected_router, "tau_fallback_used"]) is rep_val["val_lock"]["tau_fallback_used"]

    rc_test, rep_test = run_heldout_eval(
        mode="test",
        labels_path=lbl_path,
        dataset_path=ds_path,
        output_dir=out,
        val_lock_file=lock_path,
        confirm_test_once=True,
        seed=42,
        n_bootstrap=50,
    )
    assert rc_test == 0
    assert rep_test["status"] == "COMPLETED"
    assert (out / "test_summary.csv").is_file()
    assert (out / "test_manifest.json").is_file()

    # Second run on same output_dir MUST be blocked so test is evaluated strictly once
    rc_second, rep_second = run_heldout_eval(
        mode="test",
        labels_path=lbl_path,
        dataset_path=ds_path,
        output_dir=out,
        val_lock_file=lock_path,
        confirm_test_once=True,
    )
    assert rc_second == 2
    assert rep_second["status"] == "BLOCKED_TEST_ALREADY_EVALUATED"


def test_group_overlap_between_train_and_val_is_rejected(tmp_path):
    ds_path, lbl_path = _make_synthetic_bundle(tmp_path, overlap_group=True)
    with pytest.raises(ValueError, match="overlap"):
        run_heldout_eval(mode="val", labels_path=lbl_path, dataset_path=ds_path, output_dir=tmp_path / "out")


def test_missing_pro_cost_stays_none_never_zero(tmp_path):
    ds_path, lbl_path = _make_synthetic_bundle(tmp_path, missing_pro_cost=True)
    out = tmp_path / "results"
    rc, _ = run_heldout_eval(
        mode="val", labels_path=lbl_path, dataset_path=ds_path, output_dir=out, seed=42, n_bootstrap=20
    )
    assert rc == 0
    val_df = pd.read_csv(out / "val_summary.csv").set_index("system")
    assert pd.isna(val_df.loc["B2_pro", "total_cost_usd"])
    assert pd.isna(val_df.loc["R2_tfidf_binary", "apgr"])


def test_bootstrap_ci_is_deterministic_for_fixed_seed(tmp_path):
    ds_path, lbl_path = _make_synthetic_bundle(tmp_path)
    out1, out2 = tmp_path / "r1", tmp_path / "r2"
    run_heldout_eval(mode="val", labels_path=lbl_path, dataset_path=ds_path, output_dir=out1, seed=42, n_bootstrap=80)
    run_heldout_eval(mode="val", labels_path=lbl_path, dataset_path=ds_path, output_dir=out2, seed=42, n_bootstrap=80)
    df1 = pd.read_csv(out1 / "val_summary.csv")
    df2 = pd.read_csv(out2 / "val_summary.csv")
    # router_latency_ms_p50 is physical wall-clock timing; verify deterministic columns separately.
    pd.testing.assert_frame_equal(
        df1.drop(columns=["router_latency_ms_p50"]),
        df2.drop(columns=["router_latency_ms_p50"]),
    )
    for df in (df1, df2):
        by_sys = df.set_index("system")
        for rname in ("R1_rule", "R1_tree", "R2_tfidf_binary", "R2_tfidf_multiclass", "R7_cost_aware"):
            lat = by_sys.loc[rname, "router_latency_ms_p50"]
            assert np.isfinite(lat) and lat >= 0.0


def test_real_repo_snapshot_check_fails_closed_cleanly():
    ds = Path("data/processed/versions/150506-226498-data-registry-v2/dataset.jsonl")
    lbl = Path("data/responses/resumable-labels-v1/snapshots/fb66585bc4ad4e42be4dc9eb4e096e90/labels.jsonl")
    if not (ds.is_file() and lbl.is_file()):
        pytest.skip("Local snapshot not present")
    cov = inspect_split_coverage(lbl, ds)
    assert cov["splits"]["train"]["assigned_rows"] == 532
    assert cov["splits"]["val"]["assigned_rows"] == 0
    assert cov["splits"]["test"]["assigned_rows"] == 0
    assert cov["val_ready"] is False
    assert cov["test_ready"] is False
    assert main(["--mode", "check", "--labels", str(lbl), "--dataset", str(ds), "--json"]) == 2


def test_inconsistent_assigned_row_and_orphan_ids_block_readiness(tmp_path):
    """Regression test for H-F02: assigned row missing correct_* booleans or orphan IDs fail closed."""
    ds_path, lbl_path = _make_synthetic_bundle(tmp_path)
    rows = [json.loads(line) for line in lbl_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    # Corrupt one val assigned row by dropping correct_pro
    for r in rows:
        if r["split"] == "val":
            r["correct_pro"] = None
            break
    rows.append({"id": "orphan-999", "split": "val", "label_status": "assigned", "label": 0,
                 "correct_local": True, "correct_flash": True, "correct_pro": True})
    lbl_path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    cov = inspect_split_coverage(lbl_path, ds_path)
    assert cov["orphan_label_ids_count"] == 1
    assert cov["splits"]["val"]["inconsistent_assigned_rows"] == 1
    assert cov["val_ready"] is False
    assert cov["test_ready"] is False


def test_invalid_val_lock_router_or_tau_is_rejected(tmp_path):
    """Regression test for H-F01: invalid selected_router or out-of-range/bool selected_tau fails closed."""
    ds_path, lbl_path = _make_synthetic_bundle(tmp_path)
    cov = inspect_split_coverage(lbl_path, ds_path)
    bad_lock = tmp_path / "bad_lock.json"
    bad_lock.write_text(json.dumps({
        "dataset_sha256": cov["dataset_sha256"],
        "selected_router": "R99_unknown",
        "selected_tau": 0.5,
    }), encoding="utf-8")
    rc, rep = run_heldout_eval(
        mode="test", labels_path=lbl_path, dataset_path=ds_path,
        output_dir=tmp_path / "out", val_lock_file=bad_lock, confirm_test_once=True,
    )
    assert rc == 2
    assert rep["status"] == "BLOCKED_INVALID_VAL_LOCK"

    bad_tau_lock = tmp_path / "bad_tau_lock.json"
    bad_tau_lock.write_text(json.dumps({
        "dataset_sha256": cov["dataset_sha256"],
        "selected_router": "R2_tfidf_binary",
        "selected_tau": True,
    }), encoding="utf-8")
    rc2, rep2 = run_heldout_eval(
        mode="test", labels_path=lbl_path, dataset_path=ds_path,
        output_dir=tmp_path / "out2", val_lock_file=bad_tau_lock, confirm_test_once=True,
    )
    assert rc2 == 2
    assert rep2["status"] == "BLOCKED_INVALID_VAL_LOCK"


def test_oracle_returns_none_when_any_tier_correctness_missing():
    """Regression test for H-F03: Oracle B* never falls through silently on missing correctness."""
    from scripts.run_heldout_eval import _baseline_rows_and_oracle

    df = pd.DataFrame([
        {"correct_local": None, "correct_flash": True, "correct_pro": True,
         "cost_usd_local": 0.0, "cost_usd_flash": 0.001, "cost_usd_pro": 0.004},
    ])
    rows, _ = _baseline_rows_and_oracle(df, seed=42, n_bootstrap=10)
    oracle = next(r for r in rows if r["system"] == "B_star_oracle")
    assert oracle["accuracy"] is None
    assert oracle["total_cost_usd"] is None


def _make_synthetic_cascade_bundle(
    tmp_path: Path,
    *,
    overlap_group: bool = False,
    include_executed_costs: bool = False,
) -> tuple[Path, Path]:
    dataset_rows = []
    label_rows = []
    split_specs = [("train", 16), ("val", 8), ("test", 8)]
    sources = ["ViGSM8K", "ViMathQA", "MATH", "VNHSGE"]
    for split, count in split_specs:
        for i in range(count):
            rid = f"{split}-{i:03d}"
            gid = "shared-leak-group" if (overlap_group and i == 0 and split in ("train", "val", "test")) else f"g-{split}-{i}"
            lbl = i % 4
            if lbl == 0:
                q = f"Tính tổng đơn giản {i} + {i + 1}"
            elif lbl == 1:
                q = f"Giải phương trình bậc nhất {i + 2}x + 3 = {i + 7}"
            elif lbl == 2:
                q = f"Giải phương trình phức tạp tích phân x^{i + 2} = {i + 5}"
            else:
                q = f"Bài toán chứng minh nâng cao bất đẳng thức bậc {i + 3}"
            dataset_rows.append({
                "id": rid, "split": split, "group_id": gid, "source": sources[i % 4],
                "question": q, "gold": str(i),
            })
            # Mirror scripts/collect_cascade.py:export_cascade() schema (no split/group_id/source)
            tiers = ("local", "flash", "pro")
            grades = {t: (None if idx > lbl else (idx == lbl)) for idx, t in enumerate(tiers)}
            slot_status = {t: ("skipped_cascade" if idx > lbl else "complete") for idx, t in enumerate(tiers)}
            skipped = [t for idx, t in enumerate(tiers) if idx > lbl]
            rec = {
                "id": rid,
                "label": lbl,
                "status": "assigned",
                "reason": None,
                "slot_status": slot_status,
                "skipped": skipped,
                "correct_local": grades["local"],
                "correct_flash": grades["flash"],
                "correct_pro": grades["pro"],
            }
            if include_executed_costs:
                costs = {"local": 0.0, "flash": 0.001, "pro": 0.004}
                for idx, t in enumerate(tiers):
                    rec[f"cost_usd_{t}"] = None if idx > lbl else costs[t]
            label_rows.append(rec)

    ds_path = _write_jsonl(tmp_path / "dataset.jsonl", dataset_rows)
    lbl_path = _write_jsonl(tmp_path / "labels-cascade.jsonl", label_rows)
    return ds_path, lbl_path


def test_cascade_valid_coverage_val_and_one_shot_test(tmp_path):
    ds_path, lbl_path = _make_synthetic_cascade_bundle(tmp_path, include_executed_costs=False)
    cov = inspect_split_coverage(lbl_path, ds_path)
    assert cov["label_format"] == "cascade"
    assert cov["val_ready"] is True
    assert cov["test_ready"] is True
    assert cov["splits"]["val"]["assigned_rows"] == 8
    assert cov["splits"]["val"]["cascade_assigned_rows"] == 8
    assert cov["splits"]["val"]["inconsistent_assigned_rows"] == 0
    assert cov["splits"]["val"]["label_counts"] == {"0": 2, "1": 2, "2": 2, "3": 2}
    assert cov["splits"]["val"]["skipped_tier_counts"] == {"local": 0, "flash": 2, "pro": 4}

    val_loaded = _load_assigned_split_df(lbl_path, ds_path, "val")
    assert len(val_loaded) == 8
    assert set(val_loaded["split"]) == {"val"}

    out = tmp_path / "cascade_results"
    rc_val, rep_val = run_heldout_eval(
        mode="val", labels_path=lbl_path, dataset_path=ds_path, output_dir=out, seed=42, n_bootstrap=20
    )
    assert rc_val == 0
    assert rep_val["status"] == "COMPLETED"
    assert rep_val["val_lock"]["selected_router"] == "R2_tfidf_multiclass"
    assert rep_val["val_lock"]["label_format"] == "cascade"
    assert rep_val["val_lock"]["selected_tau"] == 0.5
    assert rep_val["val_lock"]["tau_selection_reason"] == "fallback_default_missing_b2_or_nan_sweep"
    assert rep_val["val_lock"]["tau_fallback_used"] is True

    val_df = pd.read_csv(out / "val_summary.csv").set_index("system")
    # B0_local and B_star_oracle are fully observed in accuracy, never fabricate missing costs as 0.0
    assert val_df.loc["B0_local", "correct_observed"] == 8
    assert val_df.loc["B0_local", "correct_missing"] == 0
    assert val_df.loc["B0_local", "accuracy"] == pytest.approx(0.25)
    assert pd.isna(val_df.loc["B0_local", "total_cost_usd"])

    assert val_df.loc["B1_flash", "correct_missing"] == 2
    assert pd.isna(val_df.loc["B1_flash", "accuracy"])
    assert pd.isna(val_df.loc["B1_flash", "total_cost_usd"])

    assert val_df.loc["B2_pro", "correct_missing"] == 4
    assert pd.isna(val_df.loc["B2_pro", "accuracy"])
    assert pd.isna(val_df.loc["B2_pro", "total_cost_usd"])

    assert val_df.loc["B_star_oracle", "accuracy"] == pytest.approx(0.75)
    assert pd.isna(val_df.loc["B_star_oracle", "total_cost_usd"])

    assert pd.isna(val_df.loc["R2_tfidf_binary", "accuracy"])
    assert val_df.loc["R2_tfidf_binary", "evaluation_note"] == "unavailable_in_cascade_requires_all_tier_correctness"
    assert pd.isna(val_df.loc["R2_tfidf_binary", "tau_selection_reason"])
    assert pd.isna(val_df.loc["R2_tfidf_binary", "tau_fallback_used"])
    assert val_df.loc["R2_tfidf_multiclass", "selected_tau"] == pytest.approx(0.5)
    assert val_df.loc["R2_tfidf_multiclass", "tau_selection_reason"] == "fallback_default_missing_b2_or_nan_sweep"
    assert bool(val_df.loc["R2_tfidf_multiclass", "tau_fallback_used"]) is True

    # Guard --confirm-test-once and one-shot test still hold in cascade mode
    rc_no_flag, rep_no_flag = run_heldout_eval(
        mode="test", labels_path=lbl_path, dataset_path=ds_path,
        output_dir=out, val_lock_file=Path(rep_val["val_lock_file"]), confirm_test_once=False,
    )
    assert rc_no_flag == 2
    assert rep_no_flag["status"] == "BLOCKED_TEST_GUARD"

    rc_test, rep_test = run_heldout_eval(
        mode="test", labels_path=lbl_path, dataset_path=ds_path,
        output_dir=out, val_lock_file=Path(rep_val["val_lock_file"]), confirm_test_once=True,
        seed=42, n_bootstrap=20,
    )
    assert rc_test == 0
    assert rep_test["manifest"]["label_format"] == "cascade"
    assert (out / "test_summary.csv").is_file()

    rc_second, rep_second = run_heldout_eval(
        mode="test", labels_path=lbl_path, dataset_path=ds_path,
        output_dir=out, val_lock_file=Path(rep_val["val_lock_file"]), confirm_test_once=True,
    )
    assert rc_second == 2
    assert rep_second["status"] == "BLOCKED_TEST_ALREADY_EVALUATED"


@pytest.mark.parametrize(
    "corrupt_patch",
    [
        # label=0 requires correct_local=True and flash/pro skipped
        {"label": 0, "correct_local": False, "correct_flash": None, "correct_pro": None},
        {"label": 0, "correct_local": None, "correct_flash": None, "correct_pro": None},
        {"label": 0, "correct_local": True, "correct_flash": False, "correct_pro": None},
        # label=1 requires correct_local=False, correct_flash=True, pro skipped
        {"label": 1, "correct_local": True, "correct_flash": True, "correct_pro": None},
        {"label": 1, "correct_local": None, "correct_flash": True, "correct_pro": None},
        {"label": 1, "correct_local": False, "correct_flash": False, "correct_pro": None},
        # label=2 requires local=False, flash=False, pro=True
        {"label": 2, "correct_local": False, "correct_flash": True, "correct_pro": True},
        {"label": 2, "correct_local": False, "correct_flash": False, "correct_pro": None},
        # label=3 requires all three False
        {"label": 3, "correct_local": False, "correct_flash": False, "correct_pro": None},
        {"label": 3, "correct_local": False, "correct_flash": True, "correct_pro": False},
        # slot_status / skipped mismatch
        {"label": 0, "correct_local": True, "correct_flash": None, "correct_pro": None, "skipped": ["pro"]},
        {
            "label": 0,
            "correct_local": True,
            "correct_flash": None,
            "correct_pro": None,
            "slot_status": {"local": "complete", "flash": "pending", "pro": "skipped_cascade"},
        },
    ],
)
def test_cascade_invalid_prefix_or_suffix_rejected_everywhere(tmp_path, corrupt_patch):
    ds_path, lbl_path = _make_synthetic_cascade_bundle(tmp_path)
    rows = [json.loads(line) for line in lbl_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    target_id = "val-000"
    for r in rows:
        if r["id"] == target_id:
            r.update(corrupt_patch)
            break
    lbl_path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    cov = inspect_split_coverage(lbl_path, ds_path)
    assert cov["splits"]["val"]["inconsistent_assigned_rows"] == 1
    assert cov["splits"]["val"]["unknown_rows"] == 1
    assert cov["splits"]["val"]["assigned_rows"] == 7
    assert cov["val_ready"] is False
    assert cov["test_ready"] is False

    val_df = _load_assigned_split_df(lbl_path, ds_path, "val")
    assert target_id not in set(val_df["id"])
    assert len(val_df) == 7


def test_cascade_unknown_review_and_group_overlap_fail_closed(tmp_path):
    ds_path, lbl_path = _make_synthetic_cascade_bundle(tmp_path, overlap_group=True)
    with pytest.raises(ValueError, match="overlap"):
        run_heldout_eval(mode="val", labels_path=lbl_path, dataset_path=ds_path, output_dir=tmp_path / "out")

    u_dir = tmp_path / "u"
    u_dir.mkdir()
    ds_path2, lbl_path2 = _make_synthetic_cascade_bundle(u_dir)
    rows = [json.loads(line) for line in lbl_path2.read_text(encoding="utf-8").splitlines() if line.strip()]
    for r in rows:
        if r["id"] == "val-000":
            r.update({
                "status": "unknown_review",
                "label": None,
                "correct_local": None,
                "correct_flash": None,
                "correct_pro": None,
                "skipped": [],
                "slot_status": {"local": "unknown_review", "flash": "pending", "pro": "pending"},
            })
            break
    lbl_path2.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    cov = inspect_split_coverage(lbl_path2, ds_path2)
    assert cov["splits"]["val"]["unknown_rows"] == 1
    assert cov["splits"]["val"]["inconsistent_assigned_rows"] == 0
    assert cov["val_ready"] is False
    assert len(_load_assigned_split_df(lbl_path2, ds_path2, "val")) == 7


def test_skipped_tier_never_fabricates_cost_or_boolean():
    # Even if a bogus cost=0.0 is present on a skipped tier, _row_cost/_row_correct return None.
    df = pd.DataFrame([
        {
            "id": "c-0",
            "status": "assigned",
            "label": 0,
            "slot_status": {"local": "complete", "flash": "skipped_cascade", "pro": "skipped_cascade"},
            "skipped": ["flash", "pro"],
            "correct_local": True,
            "correct_flash": None,
            "correct_pro": None,
            "cost_usd_local": 0.0,
            "cost_usd_flash": 0.0,
            "cost_usd_pro": 0.0,
        },
        {
            "id": "c-1",
            "status": "assigned",
            "label": 1,
            "slot_status": {"local": "complete", "flash": "complete", "pro": "skipped_cascade"},
            "skipped": ["pro"],
            "correct_local": False,
            "correct_flash": True,
            "correct_pro": None,
            "cost_usd_local": 0.0,
            "cost_usd_flash": 0.001,
            "cost_usd_pro": 0.0,
        },
    ])
    flash_eval = _evaluate_choices(df, [1, 1], name="B1_flash", seed=42, n_bootstrap=10)
    assert flash_eval["correct_observed"] == 1
    assert flash_eval["correct_missing"] == 1
    assert flash_eval["cost_observed"] == 1
    assert flash_eval["cost_missing"] == 1
    assert flash_eval["accuracy"] is None
    assert flash_eval["total_cost_usd"] is None

    rows, _ = _baseline_rows_and_oracle(df, seed=42, n_bootstrap=10)
    oracle = next(r for r in rows if r["system"] == "B_star_oracle")
    assert oracle["accuracy"] == pytest.approx(1.0)
    assert oracle["total_cost_usd"] == pytest.approx(0.001)

    # Cascade row missing required prefix boolean fails Oracle certification
    bad_df = pd.DataFrame([
        {
            "id": "bad-c",
            "status": "assigned",
            "slot_status": {"local": "complete", "flash": "unknown_review", "pro": "pending"},
            "correct_local": False,
            "correct_flash": None,
            "correct_pro": None,
            "cost_usd_local": 0.0,
        }
    ])
    bad_rows, _ = _baseline_rows_and_oracle(bad_df, seed=42, n_bootstrap=10)
    bad_oracle = next(r for r in bad_rows if r["system"] == "B_star_oracle")
    assert bad_oracle["accuracy"] is None
    assert bad_oracle["total_cost_usd"] is None


def test_three_tier_mismatched_label_definition_is_rejected(tmp_path):
    ds_path, lbl_path = _make_synthetic_bundle(tmp_path)
    rows = [json.loads(line) for line in lbl_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    for r in rows:
        if r["split"] == "val":
            r["label"] = 1 if r["label"] == 0 else 0
            break
    lbl_path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    cov = inspect_split_coverage(lbl_path, ds_path)
    assert cov["splits"]["val"]["inconsistent_assigned_rows"] == 1
    assert cov["val_ready"] is False
    assert len(_load_assigned_split_df(lbl_path, ds_path, "val")) == 7


def test_select_tau_branches():
    sweep_ok = pd.DataFrame([
        {"threshold": 0.2, "accuracy": 0.96, "cost_usd": 0.01},
        {"threshold": 0.5, "accuracy": 0.90, "cost_usd": 0.02},
        {"threshold": 0.8, "accuracy": 0.80, "cost_usd": 0.03},
    ])
    tau, reason, fallback = _select_tau(sweep_ok, b2_accuracy=1.0)
    assert tau == pytest.approx(0.2)
    assert reason == "target_accuracy_met"
    assert fallback is False

    # Branch 2a: missing b2_accuracy -> 0.5 fallback
    tau_none, reason_none, fb_none = _select_tau(sweep_ok, b2_accuracy=None)
    assert (tau_none, reason_none, fb_none) == (0.5, "fallback_default_missing_b2_or_nan_sweep", True)

    # Branch 2b: NaN b2_accuracy -> 0.5 fallback
    tau_nan_b2, reason_nan_b2, fb_nan_b2 = _select_tau(sweep_ok, b2_accuracy=float("nan"))
    assert (tau_nan_b2, reason_nan_b2, fb_nan_b2) == (0.5, "fallback_default_missing_b2_or_nan_sweep", True)

    # Branch 2c: NaN in sweep_df accuracy/cost_usd -> 0.5 fallback
    sweep_nan = pd.DataFrame([
        {"threshold": 0.2, "accuracy": 0.96, "cost_usd": None},
        {"threshold": 0.5, "accuracy": 0.90, "cost_usd": 0.02},
    ])
    tau_nan_sw, reason_nan_sw, fb_nan_sw = _select_tau(sweep_nan, b2_accuracy=1.0)
    assert (tau_nan_sw, reason_nan_sw, fb_nan_sw) == (0.5, "fallback_default_missing_b2_or_nan_sweep", True)

    # Branch 3: no threshold meets 0.95 * b2_accuracy -> 1.0 fallback
    sweep_low = pd.DataFrame([
        {"threshold": 0.2, "accuracy": 0.70, "cost_usd": 0.01},
        {"threshold": 0.5, "accuracy": 0.80, "cost_usd": 0.02},
    ])
    tau_high, reason_high, fb_high = _select_tau(sweep_low, b2_accuracy=1.0)
    assert (tau_high, reason_high, fb_high) == (1.0, "fallback_max_tau_no_threshold_met_target", True)


def _offline_hash_encoder(questions: list[str], dim: int = 16) -> np.ndarray:
    """Deterministic offline embedding encoder (no network / HuggingFace downloads)."""
    out = np.zeros((len(questions), dim), dtype=np.float64)
    for row_idx, q in enumerate(questions):
        digest = sha256(q.encode("utf-8")).digest()
        for col_idx in range(dim):
            out[row_idx, col_idx] = (digest[col_idx] / 255.0) - 0.5
        if "đơn giản" in q:
            out[row_idx, 0] += 1.5
        if "tích phân" in q or "chứng minh" in q:
            out[row_idx, 1] += 1.5
    return out


def test_r1_r3_r7_and_new_metrics_3tier_offline(tmp_path):
    ds_path, lbl_path = _make_synthetic_bundle(tmp_path)
    out = tmp_path / "three_tier"
    rc_val, rep_val = run_heldout_eval(
        mode="val",
        labels_path=lbl_path,
        dataset_path=ds_path,
        output_dir=out,
        seed=42,
        n_bootstrap=20,
        embed_encoder=_offline_hash_encoder,
    )
    assert rc_val == 0
    assert rep_val["status"] == "COMPLETED"
    val_df = pd.read_csv(out / "val_summary.csv").set_index("system")

    expected_systems = {"B0_local", "B1_flash", "B2_pro", "B_star_oracle", *ALLOWED_ROUTERS}
    assert expected_systems.issubset(set(val_df.index))
    assert {"router_latency_ms_p50", "acc_at_30pct_b2_cost"}.issubset(val_df.columns)

    for baseline in ("B0_local", "B1_flash", "B2_pro", "B_star_oracle"):
        assert pd.isna(val_df.loc[baseline, "router_latency_ms_p50"])
        assert pd.isna(val_df.loc[baseline, "acc_at_30pct_b2_cost"])

    for rname in ALLOWED_ROUTERS:
        assert pd.isna(val_df.loc[rname, "evaluation_note"])
        assert np.isfinite(val_df.loc[rname, "accuracy"])
        assert np.isfinite(val_df.loc[rname, "total_cost_usd"])
        lat = val_df.loc[rname, "router_latency_ms_p50"]
        assert np.isfinite(lat) and lat >= 0.0

    # On _make_synthetic_bundle: B2_pro cost = 0.032 -> 30% = 0.0096.
    # Easy rows routed to local (0.0) and hard to pro (0.004 * 4 = 0.016) or flash (0.001)
    # Check at least R1_rule/R2/R3/R7 yield valid acc_at_30pct_b2_cost when <= 30% B2 cost is reached,
    # and never coerce missing to 0.
    r7_acc30 = val_df.loc["R7_cost_aware", "acc_at_30pct_b2_cost"]
    assert pd.isna(r7_acc30) or (0.0 <= float(r7_acc30) <= 1.0)

    # Verify one-shot test works for every new router family via val_lock.json
    cov = inspect_split_coverage(lbl_path, ds_path)
    for idx, router_name in enumerate(("R1_rule", "R1_tree", "R3_embed", "R7_cost_aware")):
        lock_file = tmp_path / f"lock_{idx}.json"
        lock_file.write_text(json.dumps({
            "dataset_sha256": cov["dataset_sha256"],
            "selected_router": router_name,
            "selected_tau": 0.5,
        }), encoding="utf-8")
        test_out = tmp_path / f"test_{idx}"
        rc_test, rep_test = run_heldout_eval(
            mode="test",
            labels_path=lbl_path,
            dataset_path=ds_path,
            output_dir=test_out,
            val_lock_file=lock_file,
            confirm_test_once=True,
            seed=42,
            n_bootstrap=20,
            embed_encoder=_offline_hash_encoder,
        )
        assert rc_test == 0
        assert rep_test["status"] == "COMPLETED"
        test_df = pd.read_csv(test_out / "test_summary.csv").set_index("system")
        assert router_name in test_df.index
        assert np.isfinite(test_df.loc[router_name, "router_latency_ms_p50"])
        assert "acc_at_30pct_b2_cost" in test_df.columns


def test_r3_embed_offline_cache_cli_and_missing_source_fails_closed(tmp_path):
    ds_path, lbl_path = _make_synthetic_bundle(tmp_path)
    ds_rows = [json.loads(line) for line in ds_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    ids = [str(r["id"]) for r in ds_rows]
    questions = [str(r["question"]) for r in ds_rows]
    emb_matrix = _offline_hash_encoder(questions, dim=12)

    emb_npy = tmp_path / "offline_emb.npy"
    emb_ids = tmp_path / "offline_emb_ids.json"
    np.save(emb_npy, emb_matrix)
    emb_ids.write_text(json.dumps(ids), encoding="utf-8")

    out_cli = tmp_path / "cli_out"
    rc = main([
        "--mode", "val",
        "--labels", str(lbl_path),
        "--dataset", str(ds_path),
        "--output-dir", str(out_cli),
        "--embeddings", str(emb_npy),
        "--embedding-ids", str(emb_ids),
        "--n-bootstrap", "20",
    ])
    assert rc == 0
    val_df = pd.read_csv(out_cli / "val_summary.csv").set_index("system")
    assert pd.isna(val_df.loc["R3_embed", "evaluation_note"])
    assert np.isfinite(val_df.loc["R3_embed", "accuracy"])
    assert np.isfinite(val_df.loc["R3_embed", "router_latency_ms_p50"])

    # Without encoder or cache: val marks R3_embed unavailable (no HuggingFace download),
    # and test mode blocks R3_embed fail-closed.
    out_no_emb = tmp_path / "no_emb_out"
    rc_val, rep_val = run_heldout_eval(
        mode="val", labels_path=lbl_path, dataset_path=ds_path, output_dir=out_no_emb, seed=42, n_bootstrap=20
    )
    assert rc_val == 0
    val_no_emb = pd.read_csv(out_no_emb / "val_summary.csv").set_index("system")
    assert val_no_emb.loc["R3_embed", "evaluation_note"] == "unavailable_requires_embedding_cache_or_encoder"
    assert pd.isna(val_no_emb.loc["R3_embed", "accuracy"])
    assert pd.isna(val_no_emb.loc["R3_embed", "router_latency_ms_p50"])

    r3_lock = tmp_path / "r3_lock.json"
    r3_lock.write_text(json.dumps({
        "dataset_sha256": rep_val["coverage"]["dataset_sha256"],
        "selected_router": "R3_embed",
        "selected_tau": 0.5,
    }), encoding="utf-8")
    rc_blk, rep_blk = run_heldout_eval(
        mode="test",
        labels_path=lbl_path,
        dataset_path=ds_path,
        output_dir=tmp_path / "blk_test",
        val_lock_file=r3_lock,
        confirm_test_once=True,
    )
    assert rc_blk == 2
    assert rep_blk["status"] == "BLOCKED_INCOMPATIBLE_ROUTER"


def test_r1_r3_r7_and_new_metrics_in_cascade_and_missing_b2_cost(tmp_path):
    # Part 1: 3-tier with missing B2 cost -> acc_at_30pct_b2_cost must be NaN/None, never 0.0
    ds3, lbl3 = _make_synthetic_bundle(tmp_path / "mcost" if False else tmp_path, missing_pro_cost=True)
    out_m = tmp_path / "missing_b2"
    rc_m, _ = run_heldout_eval(
        mode="val", labels_path=lbl3, dataset_path=ds3, output_dir=out_m, seed=42, n_bootstrap=20
    )
    assert rc_m == 0
    df_m = pd.read_csv(out_m / "val_summary.csv").set_index("system")
    for rname in ALLOWED_ROUTERS:
        assert pd.isna(df_m.loc[rname, "acc_at_30pct_b2_cost"])

    # Part 2: cascade dataset
    cas_dir = tmp_path / "cascade"
    cas_dir.mkdir()
    ds_cas, lbl_cas = _make_synthetic_cascade_bundle(cas_dir, include_executed_costs=False)
    out_cas = cas_dir / "out"
    rc_cas, rep_cas = run_heldout_eval(
        mode="val",
        labels_path=lbl_cas,
        dataset_path=ds_cas,
        output_dir=out_cas,
        seed=42,
        n_bootstrap=20,
        embed_encoder=_offline_hash_encoder,
    )
    assert rc_cas == 0
    df_cas = pd.read_csv(out_cas / "val_summary.csv").set_index("system")
    for unavail in ("R1_tree", "R2_tfidf_binary", "R3_embed"):
        assert df_cas.loc[unavail, "evaluation_note"] == "unavailable_in_cascade_requires_all_tier_correctness"
        assert pd.isna(df_cas.loc[unavail, "accuracy"])
        assert pd.isna(df_cas.loc[unavail, "router_latency_ms_p50"])
        assert pd.isna(df_cas.loc[unavail, "acc_at_30pct_b2_cost"])

    for avail in ("R1_rule", "R2_tfidf_multiclass", "R7_cost_aware"):
        lat = df_cas.loc[avail, "router_latency_ms_p50"]
        assert np.isfinite(lat) and lat >= 0.0
        assert pd.isna(df_cas.loc[avail, "acc_at_30pct_b2_cost"])

    # Cascade test blocks R1_tree / R3_embed, allows R1_rule / R7_cost_aware
    cov_cas = rep_cas["coverage"]
    for blocked_router in ("R1_tree", "R3_embed"):
        lock_b = cas_dir / f"lock_{blocked_router}.json"
        lock_b.write_text(json.dumps({
            "dataset_sha256": cov_cas["dataset_sha256"],
            "selected_router": blocked_router,
            "selected_tau": 0.5,
        }), encoding="utf-8")
        rc_b, rep_b = run_heldout_eval(
            mode="test",
            labels_path=lbl_cas,
            dataset_path=ds_cas,
            output_dir=cas_dir / f"test_{blocked_router}",
            val_lock_file=lock_b,
            confirm_test_once=True,
            embed_encoder=_offline_hash_encoder,
        )
        assert rc_b == 2
        assert rep_b["status"] == "BLOCKED_INCOMPATIBLE_ROUTER"

    for ok_router in ("R1_rule", "R7_cost_aware"):
        lock_ok = cas_dir / f"lock_{ok_router}.json"
        lock_ok.write_text(json.dumps({
            "dataset_sha256": cov_cas["dataset_sha256"],
            "selected_router": ok_router,
            "selected_tau": 0.5,
        }), encoding="utf-8")
        rc_ok, rep_ok = run_heldout_eval(
            mode="test",
            labels_path=lbl_cas,
            dataset_path=ds_cas,
            output_dir=cas_dir / f"test_{ok_router}",
            val_lock_file=lock_ok,
            confirm_test_once=True,
            n_bootstrap=20,
        )
        assert rc_ok == 0
        assert rep_ok["status"] == "COMPLETED"
        t_df = pd.read_csv(cas_dir / f"test_{ok_router}" / "test_summary.csv").set_index("system")
        assert np.isfinite(t_df.loc[ok_router, "router_latency_ms_p50"])
        assert pd.isna(t_df.loc[ok_router, "acc_at_30pct_b2_cost"])


def test_acc_at_30pct_b2_cost_exact_value_and_latency_clock_monkeypatch(tmp_path, monkeypatch):
    # Construct 3-tier bundle where local is free and accurate on 7/8 val rows,
    # so cost <= 30% of B2_pro cost is easily achieved and measurable.
    dataset_rows = []
    label_rows = []
    for split, count in (("train", 12), ("val", 8)):
        for i in range(count):
            rid = f"{split}-{i:03d}"
            easy = i < (count - 1)
            q = (f"Tính tổng đơn giản {i} + {i + 1}" if easy else f"Bài toán tích phân phức tạp x^{i + 2}")
            dataset_rows.append({"id": rid, "split": split, "group_id": f"g-{split}-{i}", "source": "ViGSM8K", "question": q, "gold": "1"})
            c_local = easy
            c_flash = True
            c_pro = True
            label_rows.append({
                "id": rid, "split": split, "group_id": f"g-{split}-{i}", "source": "ViGSM8K",
                "label_status": "assigned", "label": 0 if c_local else 1,
                "correct_local": c_local, "correct_flash": c_flash, "correct_pro": c_pro,
                "cost_usd_local": 0.0, "cost_usd_flash": 0.001, "cost_usd_pro": 0.010,
            })
    ds_path = _write_jsonl(tmp_path / "ds.jsonl", dataset_rows)
    lbl_path = _write_jsonl(tmp_path / "lbl.jsonl", label_rows)

    # Deterministic clock: each route call increments by 0.0025 s -> 2.5 ms
    clock = [0.0]

    def _fake_perf_counter() -> float:
        val = clock[0]
        clock[0] += 0.0025
        return val

    monkeypatch.setattr("scripts.run_heldout_eval.perf_counter", _fake_perf_counter)
    out = tmp_path / "out"
    rc, _ = run_heldout_eval(
        mode="val", labels_path=lbl_path, dataset_path=ds_path, output_dir=out, seed=42, n_bootstrap=20
    )
    assert rc == 0
    df = pd.read_csv(out / "val_summary.csv").set_index("system")
    assert df.loc["R1_rule", "router_latency_ms_p50"] == pytest.approx(2.5)
    assert df.loc["R1_rule", "acc_at_30pct_b2_cost"] == pytest.approx(1.0)
    assert df.loc["R7_cost_aware", "router_latency_ms_p50"] == pytest.approx(2.5)
    assert df.loc["R7_cost_aware", "acc_at_30pct_b2_cost"] >= 0.875


def test_labeled_subset_is_opt_in_and_reports_exclusions(tmp_path):
    ds_path, lbl_path = _make_synthetic_bundle(tmp_path, val_unknown_count=2, test_unknown_count=1)
    # default stays strictly fail-closed
    rc, rep = run_heldout_eval(mode="check", labels_path=lbl_path, dataset_path=ds_path)
    assert rc == 2 and rep["coverage"]["allow_labeled_subset"] is False
    # explicit subset mode: unknown rows excluded and listed, never guessed
    rc, rep = run_heldout_eval(
        mode="check", labels_path=lbl_path, dataset_path=ds_path, allow_labeled_subset=True
    )
    assert rc == 0 and rep["status"] == "READY"
    cov = rep["coverage"]["splits"]
    assert len(cov["val"]["excluded_unknown_ids"]) == 2
    assert len(cov["test"]["excluded_unknown_ids"]) == 1
    assert cov["val"]["complete"] is False and cov["val"]["labeled_subset_usable"] is True


def test_labeled_subset_lock_is_bound_to_labels_and_flag(tmp_path):
    ds_path, lbl_path = _make_synthetic_bundle(tmp_path, val_unknown_count=1, test_unknown_count=1)
    out = tmp_path / "results"
    rc, rep = run_heldout_eval(
        mode="val", labels_path=lbl_path, dataset_path=ds_path, output_dir=out,
        n_bootstrap=20, measure_latency=False, allow_labeled_subset=True,
    )
    assert rc == 0
    lock = rep["val_lock"]
    assert lock["allow_labeled_subset"] is True
    assert lock["excluded_unknown_counts"] == {"val": 1, "test": 1}
    # a test run that does not repeat the explicit flag must be refused
    rc2, rep2 = run_heldout_eval(
        mode="test", labels_path=lbl_path, dataset_path=ds_path, output_dir=out,
        val_lock_file=Path(rep["val_lock_file"]), confirm_test_once=True,
        n_bootstrap=20, measure_latency=False,
    )
    assert rc2 == 2
    assert rep2["status"] == "BLOCKED_TEST_LABELS_INCOMPLETE"
    assert not (out / "test_summary.csv").exists()
