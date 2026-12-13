"""Offline unit & regression tests for scripts/run_heldout_eval.py."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from scripts.run_heldout_eval import inspect_split_coverage, main, run_heldout_eval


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
    pd.testing.assert_frame_equal(pd.read_csv(out1 / "val_summary.csv"), pd.read_csv(out2 / "val_summary.csv"))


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
