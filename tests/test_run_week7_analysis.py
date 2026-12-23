"""Offline tests for scripts/run_week7_analysis.py (3-tier, cascade, guards, leakage, dry-run)."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import pandas as pd
from PIL import Image
import pytest

from scripts.run_heldout_eval import sha256_file
from scripts.run_week7_analysis import main, run_week7_analysis


def _write_jsonl(path: Path, rows: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    return path


def _make_three_tier_bundle(
    tmp_path: Path,
    *,
    overlap_group: bool = False,
    val_unknown: bool = False,
    missing_group_id: bool = False,
) -> tuple[Path, Path]:
    dataset_rows = []
    label_rows = []
    sources = ("ViGSM8K", "ViMathQA", "MATH", "VNHSGE")
    splits = (("train", 24), ("val", 12), ("test", 12))

    for split, count in splits:
        for i in range(count):
            rid = f"{split}-{i:03d}"
            if missing_group_id and split == "val" and i == 0:
                gid = ""
            elif overlap_group and i == 0 and split in ("train", "val", "test"):
                gid = "leaked-group-000"
            else:
                gid = f"g-{split}-{i}"

            easy = (i % 2 == 0)
            non_mono = (split == "val" and i in (2, 6))
            # Distinct mathematical content, not just split-specific IDs/groups.
            n = i + {"train": 0, "val": 1000, "test": 2000}[split]
            if easy:
                q = f"Tính tổng đơn giản {n} + {n + 1} bằng bao nhiêu?"
            elif i % 4 == 1:
                q = f"Giải phương trình bậc nhất {n + 2}x + 3 = {n + 7}"
            else:
                q = f"Chứng minh tích phân phức tạp \\int_0^1 x^{n + 2} dx"

            dataset_rows.append({
                "id": rid,
                "split": split,
                "group_id": gid,
                "source": sources[i % 4],
                "question": q,
                "gold": str(i),
            })

            if val_unknown and split == "val" and i == 0:
                label_rows.append({
                    "id": rid,
                    "split": split,
                    "group_id": gid,
                    "source": sources[i % 4],
                    "label_status": "unknown",
                    "label": None,
                    "correct_local": None,
                    "correct_flash": None,
                    "correct_pro": None,
                    "cost_usd_local": 0.0,
                    "cost_usd_flash": None,
                    "cost_usd_pro": None,
                })
                continue

            if non_mono:
                c_local, c_flash, c_pro = True, False, False
                lbl = 0
            elif easy:
                c_local, c_flash, c_pro = True, True, True
                lbl = 0
            elif i % 4 == 1:
                c_local, c_flash, c_pro = False, True, True
                lbl = 1
            elif i % 8 == 3:
                c_local, c_flash, c_pro = False, False, True
                lbl = 2
            else:
                c_local, c_flash, c_pro = False, False, False
                lbl = 3

            label_rows.append({
                "id": rid,
                "split": split,
                "group_id": gid,
                "source": sources[i % 4],
                "label_status": "assigned",
                "label": lbl,
                "correct_local": c_local,
                "correct_flash": c_flash,
                "correct_pro": c_pro,
                "cost_usd_local": 0.0,
                "cost_usd_flash": 0.001,
                "cost_usd_pro": 0.004,
            })

    ds_path = _write_jsonl(tmp_path / "dataset.jsonl", dataset_rows)
    lbl_path = _write_jsonl(tmp_path / "labels.jsonl", label_rows)
    return ds_path, lbl_path


def _make_cascade_bundle(
    tmp_path: Path, *, include_executed_costs: bool = True
) -> tuple[Path, Path]:
    dataset_rows = []
    label_rows = []
    sources = ("ViGSM8K", "ViMathQA", "MATH", "VNHSGE")
    splits = (("train", 24), ("val", 12), ("test", 12))
    tiers = ("local", "flash", "pro")
    costs = {"local": 0.0, "flash": 0.001, "pro": 0.004}

    for split, count in splits:
        for i in range(count):
            rid = f"{split}-{i:03d}"
            gid = f"g-{split}-{i}"
            lbl = i % 4
            n = i + {"train": 0, "val": 1000, "test": 2000}[split]
            if lbl == 0:
                q = f"Tính nhẩm nhanh {n} + {n + 2}"
            elif lbl == 1:
                q = f"Giải phương trình bậc nhất {n + 1}x + 4 = 10"
            elif lbl == 2:
                q = f"Tính tích phân \\int_0^1 x^{n + 2} dx"
            else:
                q = f"Chứng minh bất đẳng thức nâng cao bậc {n + 3}"

            dataset_rows.append({
                "id": rid,
                "split": split,
                "group_id": gid,
                "source": sources[i % 4],
                "question": q,
                "gold": str(i),
            })

            grades = {t: (None if idx > lbl else (idx == lbl)) for idx, t in enumerate(tiers)}
            slot_status = {
                t: ("skipped_cascade" if idx > lbl else "complete") for idx, t in enumerate(tiers)
            }
            skipped = [t for idx, t in enumerate(tiers) if idx > lbl]
            rec: dict = {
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
                for idx, t in enumerate(tiers):
                    rec[f"cost_usd_{t}"] = None if idx > lbl else costs[t]
            label_rows.append(rec)

    ds_path = _write_jsonl(tmp_path / "dataset.jsonl", dataset_rows)
    lbl_path = _write_jsonl(tmp_path / "labels-cascade.jsonl", label_rows)
    return ds_path, lbl_path


@pytest.mark.parametrize("builder", [_make_three_tier_bundle, _make_cascade_bundle])
def test_synthetic_bundle_questions_are_disjoint_across_splits(tmp_path, builder):
    dataset, _ = builder(tmp_path)
    frame = pd.read_json(dataset, lines=True)
    questions = {split: set(rows.question) for split, rows in frame.groupby("split")}
    assert set(questions) == {"train", "val", "test"}
    for left, right in (("train", "val"), ("train", "test"), ("val", "test")):
        assert questions[left].isdisjoint(questions[right])


def test_source_identity_survives_week7_csv_export(tmp_path, monkeypatch):
    """Exercise export from normalized frames, independently of source adapters."""
    import scripts.run_week7_analysis as runner

    ds_path, lbl_path = _make_three_tier_bundle(tmp_path)
    normalize = runner._normalize_split_df

    def with_missing_sources(frame):
        result = normalize(frame)
        if result["split"].eq("val").all():
            result["source"] = [None, pd.NA, "<missing>"] * 4
        return result

    monkeypatch.setattr(runner, "_normalize_split_df", with_missing_sources)
    out_dir = tmp_path / "source-export"
    rc, report = runner.run_week7_analysis(
        dataset_path=ds_path, labels_path=lbl_path, eval_split="val", out_dir=out_dir,
    )
    assert rc == 0 and report["status"] == "COMPLETED"
    overall = json.loads((out_dir / "error_analysis_summary.json").read_text())
    for filename, total_col, summary_key in (
        ("route_errors_by_source.csv", "n_total", "route_errors_overall"),
        ("non_monotonicity_by_source.csv", "n_rows", "non_monotonicity_overall"),
    ):
        table = pd.read_csv(out_dir / filename, keep_default_na=False)
        assert len(table) == 2
        assert table.source.tolist() == ["<missing>", "<missing>"]
        assert table.source_is_missing.tolist() == [True, False]
        assert table[total_col].tolist() == [8, 4]
        assert table[total_col].sum() == overall[summary_key][total_col]
        if total_col == "n_total":
            for col in ("n_valid", "under_route", "over_route", "exact", "unsolvable_label3"):
                assert table[col].sum() == overall[summary_key][col]


def test_three_tier_end_to_end_outputs_and_manifest_hashes(tmp_path):
    ds_path, lbl_path = _make_three_tier_bundle(tmp_path)
    out_dir = tmp_path / "report" / "results"
    rc, report = run_week7_analysis(
        dataset_path=ds_path,
        labels_path=lbl_path,
        eval_split="val",
        out_dir=out_dir,
        seed=42,
    )
    assert rc == 0
    assert report["status"] == "COMPLETED"
    assert report["label_format"] == "3-tier"

    expected_csvs = [
        "confusion_matrix.csv",
        "route_errors_by_source.csv",
        "error_samples_under_route.csv",
        "error_samples_over_route.csv",
        "non_monotonicity_by_source.csv",
        "non_monotonic_cases.csv",
        "ablation_train_size.csv",
        "ablation_features.csv",
        "ablation_tier_count.csv",
        "ablation_tier_count_three_tier.csv",
        "ablation_tier_count_two_tier.csv",
        "ablation_loso.csv",
        "ablation_price_sensitivity.csv",
    ]
    expected_pngs = [
        "confusion_matrix.png",
        "error_rates_by_source.png",
        "train_size_ablation.png",
        "tier_count_ablation.png",
        "loso_ablation.png",
        "price_sensitivity_ablation.png",
    ]
    for name in [*expected_csvs, *expected_pngs, "error_analysis_summary.json", "manifest.json"]:
        assert (out_dir / name).is_file(), f"Missing output artifact: {name}"

    cm = pd.read_csv(out_dir / "confusion_matrix.csv", index_col=0)
    assert cm.shape == (3, 4)
    assert int(cm.to_numpy().sum()) == 12

    non_mono_cases = pd.read_csv(out_dir / "non_monotonic_cases.csv")
    assert set(non_mono_cases["id"]) == {"val-002", "val-006"}
    assert non_mono_cases["review_status"].eq("not_reviewed").all()

    feat_df = pd.read_csv(out_dir / "ablation_features.csv")
    assert set(feat_df["variant"]) == {
        "manual_features_only",
        "text_tfidf_only",
        "text_tfidf_plus_manual",
        "text_tfidf_plus_manual_plus_source_diagnostic",
    }
    diag_map = feat_df.set_index("variant")["diagnostic_only"].to_dict()
    assert bool(diag_map["text_tfidf_only"]) is False
    assert bool(diag_map["text_tfidf_plus_manual_plus_source_diagnostic"]) is True

    train_size_df = pd.read_csv(out_dir / "ablation_train_size.csv")
    assert train_size_df["fraction"].tolist() == [0.1, 0.25, 0.5, 1.0]

    for png_name in expected_pngs:
        png_path = out_dir / png_name
        assert png_path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
        with Image.open(png_path) as image:
            assert image.format == "PNG"
            assert image.width > 0 and image.height > 0

    manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["label_format"] == "3-tier"
    assert manifest["dataset_sha256"] == sha256_file(ds_path)
    assert manifest["labels_sha256"] == sha256_file(lbl_path)
    assert manifest["group_disjoint_verified"] is True
    assert manifest["non_monotonicity_observable"] is True
    for entry in manifest["artifacts"].values():
        art_path = Path(entry["path"])
        assert art_path.is_file()
        assert entry["sha256"] == sha256_file(art_path)
        if art_path.suffix == ".png":
            assert entry["caption"] and entry["xlabel"] and entry["ylabel"]


@pytest.mark.parametrize("include_costs", [True, False])
def test_cascade_handles_skipped_tiers_as_none_never_fabricates_zero(tmp_path, include_costs):
    ds_path, lbl_path = _make_cascade_bundle(tmp_path, include_executed_costs=include_costs)
    out_dir = tmp_path / "cascade_results"
    rc, report = run_week7_analysis(
        dataset_path=ds_path,
        labels_path=lbl_path,
        eval_split="val",
        out_dir=out_dir,
        seed=42,
    )
    assert rc == 0
    assert report["label_format"] == "cascade"
    assert not (out_dir / "non_monotonic_cases.csv").exists()

    manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["label_format"] == "cascade"
    assert manifest["router_mode"] == "multiclass"
    assert manifest["non_monotonicity_observable"] is False
    assert manifest["non_monotonicity_overall"]["local_ok_pro_wrong"] == 0
    assert manifest["non_monotonicity_note"] is not None

    tier_cmp = pd.read_csv(out_dir / "ablation_tier_count.csv")
    assert tier_cmp["three_tier_cost_usd"].isna().any() or include_costs
    if not include_costs:
        assert tier_cmp["three_tier_cost_usd"].isna().all()
        assert tier_cmp["two_tier_cost_usd"].isna().all()
        assert tier_cmp["local_cost_savings_usd"].isna().all()
    # Skipped flash/pro tiers make two-tier accuracy unobservable when label==0 rows are routed to flash/pro
    assert tier_cmp["two_tier_accuracy"].isna().all()

    price_df = pd.read_csv(out_dir / "ablation_price_sensitivity.csv")
    assert price_df["optimal_tau"].isna().all()
    assert price_df["b2_cost_usd"].isna().all()

    train_size_df = pd.read_csv(out_dir / "ablation_train_size.csv")
    assert train_size_df["local_auc"].notna().all()
    assert train_size_df["flash_auc"].isna().all()
    assert train_size_df["pro_auc"].isna().all()
    assert train_size_df["apgr"].isna().all()


def test_test_split_requires_confirm_test_once_and_blocks_overwrite(tmp_path):
    ds_path, lbl_path = _make_three_tier_bundle(tmp_path)
    out_dir = tmp_path / "test_results"

    # Without --confirm-test-once: fail closed, even on --dry-run
    rc_blocked = main([
        "--dataset", str(ds_path),
        "--labels", str(lbl_path),
        "--eval-split", "test",
        "--out-dir", str(out_dir),
        "--dry-run",
        "--json",
    ])
    assert rc_blocked == 2
    assert not out_dir.exists()

    lock = _synthetic_lock(tmp_path, ds_path)
    # With confirmation AND a synthetic val lock: succeeds once
    rc_ok = main([
        "--dataset", str(ds_path),
        "--labels", str(lbl_path),
        "--eval-split", "test",
        "--out-dir", str(out_dir),
        "--confirm-test-once",
        "--val-lock-file", str(lock),
        "--json",
    ])
    assert rc_ok == 0
    manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["eval_split"] == "test"

    # Second run on same out_dir is blocked to enforce one-shot test evaluation
    rc_repeat, rep_repeat = run_week7_analysis(
        dataset_path=ds_path,
        labels_path=lbl_path,
        eval_split="test",
        out_dir=out_dir,
        confirm_test_once=True,
    )
    assert rc_repeat == 2
    assert rep_repeat["status"] == "BLOCKED_TEST_ALREADY_EVALUATED"


def test_group_id_leakage_and_missing_group_id_rejected(tmp_path):
    ds_leak, lbl_leak = _make_three_tier_bundle(tmp_path / "leak", overlap_group=True)
    out_leak = tmp_path / "out_leak"
    with pytest.raises(ValueError, match="overlap"):
        run_week7_analysis(
            dataset_path=ds_leak,
            labels_path=lbl_leak,
            eval_split="val",
            out_dir=out_leak,
        )
    assert not out_leak.exists()

    # CLI catches ValueError and returns exit code 1 without writing files
    rc_cli = main([
        "--dataset", str(ds_leak),
        "--labels", str(lbl_leak),
        "--eval-split", "val",
        "--out-dir", str(out_leak),
        "--json",
    ])
    assert rc_cli == 1
    assert not out_leak.exists()

    ds_missing, lbl_missing = _make_three_tier_bundle(tmp_path / "missing", missing_group_id=True)
    with pytest.raises(ValueError, match="Missing group_id"):
        run_week7_analysis(
            dataset_path=ds_missing,
            labels_path=lbl_missing,
            eval_split="val",
            out_dir=tmp_path / "out_missing",
        )


def test_dry_run_and_incomplete_split_write_nothing(tmp_path):
    ds_path, lbl_path = _make_three_tier_bundle(tmp_path / "ok")
    out_dry = tmp_path / "dry_out"
    rc_dry = main([
        "--dataset", str(ds_path),
        "--labels", str(lbl_path),
        "--eval-split", "val",
        "--out-dir", str(out_dry),
        "--dry-run",
        "--json",
    ])
    assert rc_dry == 0
    assert not out_dry.exists()

    ds_inc, lbl_inc = _make_three_tier_bundle(tmp_path / "inc", val_unknown=True)
    out_inc = tmp_path / "inc_out"
    rc_inc, rep_inc = run_week7_analysis(
        dataset_path=ds_inc,
        labels_path=lbl_inc,
        eval_split="val",
        out_dir=out_inc,
    )
    assert rc_inc == 2
    assert rep_inc["status"] == "BLOCKED_LABELS_INCOMPLETE"
    assert not out_inc.exists()


def test_val_lock_integration_and_sha_mismatch(tmp_path):
    ds_path, lbl_path = _make_three_tier_bundle(tmp_path)
    lock_path = tmp_path / "val_lock.json"
    lock_path.write_text(
        json.dumps({
            "dataset_sha256": sha256_file(ds_path),
            "selected_router": "R2_tfidf_multiclass",
            "selected_tau": 0.65,
            "seed": 42,
        }),
        encoding="utf-8",
    )
    out_dir = tmp_path / "locked_test"
    rc, rep = run_week7_analysis(
        dataset_path=ds_path,
        labels_path=lbl_path,
        eval_split="test",
        out_dir=out_dir,
        confirm_test_once=True,
        val_lock_file=lock_path,
    )
    assert rc == 0
    assert rep["status"] == "COMPLETED"
    manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["router_mode"] == "multiclass"
    assert manifest["tau"] == pytest.approx(0.65)

    bad_lock = tmp_path / "bad_lock.json"
    bad_lock.write_text(
        json.dumps({
            "dataset_sha256": "0" * 64,
            "selected_router": "R2_tfidf_binary",
            "selected_tau": 0.5,
        }),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="dataset_sha256"):
        run_week7_analysis(
            dataset_path=ds_path,
            labels_path=lbl_path,
            eval_split="val",
            out_dir=tmp_path / "should_fail",
            val_lock_file=bad_lock,
        )


def _synthetic_lock(tmp_path, dataset, **overrides):
    payload = {
        "dataset_sha256": sha256_file(dataset),
        "selected_router": "R2_tfidf_multiclass",
        "selected_tau": 0.65,
        "seed": 42,
    }
    payload.update(overrides)
    path = tmp_path / "synthetic_val_lock.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


@pytest.mark.parametrize("case", [
    "missing", "malformed", "array", "hash", "tau_missing", "tau_nan",
    "tau_bool", "tau_range", "router", "tau_override", "mode_override", "seed",
    "seed_missing", "seed_null", "seed_bool", "seed_float", "seed_string",
    "seed_override",
])
def test_invalid_test_lock_blocks_before_labels_fit_or_write(tmp_path, monkeypatch, case):
    import scripts.run_week7_analysis as module

    dataset, labels = _make_three_tier_bundle(tmp_path)
    lock = _synthetic_lock(tmp_path, dataset)
    overrides = {}
    if case == "missing":
        lock = None
    elif case in ("malformed", "array"):
        lock.write_text("{" if case == "malformed" else "[]", encoding="utf-8")
    elif case == "tau_override":
        overrides["tau"] = 0.2
    elif case == "mode_override":
        overrides["router_mode"] = "binary"
    elif case == "seed_missing":
        payload = json.loads(lock.read_text(encoding="utf-8"))
        del payload["seed"]
        lock.write_text(json.dumps(payload), encoding="utf-8")
    elif case == "seed_override":
        overrides["seed"] = 777
    else:
        values = {
            "hash": {"dataset_sha256": "wrong"},
            "tau_missing": {"selected_tau": None},
            "tau_nan": {"selected_tau": float("nan")},
            "tau_bool": {"selected_tau": True},
            "tau_range": {"selected_tau": 1.1},
            "router": {"selected_router": "R3_embed"},
            "seed": {"seed": 7},
            "seed_null": {"seed": None},
            "seed_bool": {"seed": True},
            "seed_float": {"seed": 42.0},
            "seed_string": {"seed": "42"},
        }
        lock = _synthetic_lock(tmp_path, dataset, **values[case])

    def forbidden(*args, **kwargs):
        pytest.fail("invalid lock reached labels/fit/evaluate/write")

    monkeypatch.setattr(module, "inspect_split_coverage", forbidden)
    monkeypatch.setattr(module._RouterAdapter, "fit", forbidden)
    monkeypatch.setattr(module._RouterAdapter, "predict_proba", forbidden)
    monkeypatch.setattr(module, "routing_confusion_matrix", forbidden)
    monkeypatch.setattr(module, "_write_json", forbidden)
    output = tmp_path / "blocked"
    with pytest.raises(ValueError):
        run_week7_analysis(
            dataset_path=dataset, labels_path=labels, eval_split="test",
            confirm_test_once=True, val_lock_file=lock, out_dir=output, **overrides,
        )
    assert not output.exists()


def test_locked_test_never_calls_ablation_optimizers(tmp_path, monkeypatch):
    import scripts.run_week7_analysis as module
    import eval.ablation as ablation

    dataset, labels = _make_three_tier_bundle(tmp_path)
    lock = _synthetic_lock(tmp_path, dataset)

    def forbidden(*args, **kwargs):
        pytest.fail("test replay reached optimizer or unlocked variant")

    for name in ("run_train_size_ablation", "run_feature_ablation", "run_loso_ablation",
                 "run_tier_count_ablation", "run_price_sensitivity_ablation", "_default_evaluator"):
        monkeypatch.setattr(module, name, forbidden)
    monkeypatch.setattr(ablation, "_sweep", forbidden)
    output = tmp_path / "replay"
    rc, summary = run_week7_analysis(
        dataset_path=dataset, labels_path=labels, eval_split="test", out_dir=output,
        confirm_test_once=True, val_lock_file=lock, tau=0.65,
    )
    assert rc == 0
    manifest = json.loads((output / "manifest.json").read_text())
    errors = json.loads((output / "error_analysis_summary.json").read_text())
    for record in (manifest, errors, summary):
        assert record["evaluation_scope"] == "heldout_locked_replay"
        assert record["effective_tau"] == 0.65
        assert record["val_lock_sha256"] == sha256_file(lock)
        assert record["ablation_scope"] == "skipped_missing_variant_locks"
    assert not list(output.glob("ablation_*"))


def test_script_cli_help_entrypoint():
    proc = subprocess.run(
        [sys.executable, "scripts/run_week7_analysis.py", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "--confirm-test-once" in proc.stdout
    assert "--dry-run" in proc.stdout
