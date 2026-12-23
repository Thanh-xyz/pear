"""Unit tests for scripts/prepare_kaggle_bundle.py."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from scripts.prepare_kaggle_bundle import (
    FORBIDDEN_QUESTION_FIELDS,
    MANIFEST_FILENAME,
    QUESTIONS_FIELDS,
    QUESTIONS_FILENAME,
    TRAIN_LABELS_FIELDS,
    TRAIN_LABELS_FILENAME,
    VAL_LABELS_FILENAME,
    load_jsonl,
    main,
    prepare_kaggle_bundle,
    sha256_file,
    verify_bundle,
)
from src.routers.embed import EmbeddingRouter, load_embedding_cache


def _write_jsonl(path: Path, rows: list[dict]) -> Path:
    path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
        encoding="utf-8",
    )
    return path


def _synthetic_dataset_and_labels(tmp_path: Path, *, include_heldout_labels: bool = False):
    dataset_rows = [
        {
            "id": "00010",
            "split": "train",
            "source": "vigsm8k",
            "group_id": "grp-a",
            "question": "Tính $\\frac{1}{2} + \\frac{1}{3}$?",
            "gold": "5/6",
            "explanation": "Quy đồng mẫu số.",
        },
        {
            "id": "00002",
            "split": "train",
            "source": "math_vi",
            "group_id": "grp-b",
            "question": "Giải phương trình $|x - 5| = 2$.",
            "gold": "3, 7",
            "explanation": "Hai trường hợp.",
        },
        {
            "id": "00003",
            "split": "train",
            "source": "vimathqa",
            "group_id": "grp-c",
            "question": "Tìm giá trị nhỏ nhất của $x^2 + 1$.",
            "gold": "1",
        },
        {
            "id": "00004",
            "split": "train",
            "source": "vnhsge",
            "group_id": "grp-d",
            "question": "Tính đạo hàm của $f(x) = x^3$.",
            "gold": "3x^2",
        },
        {
            "id": "00005",
            "split": "val",
            "source": "math_vi",
            "group_id": "grp-e",
            "question": "Tính tích phân $\\int_0^1 x\\,dx$.",
            "gold": "1/2",
        },
        {
            "id": "00006",
            "split": "test",
            "source": "vigsm8k",
            "group_id": "grp-f",
            "question": "Một hình vuông có cạnh $a = 4$, tính diện tích.",
            "gold": "16",
        },
    ]

    label_rows = [
        {
            "id": "00010",
            "split": "train",
            "source": "vigsm8k",
            "group_id": "grp-a",
            "gold": "5/6",
            "label": 0,
            "label_status": "assigned",
            "correct_local": True,
            "correct_flash": True,
            "correct_pro": True,
            "pred_local": "5/6",
        },
        {
            "id": "00002",
            "split": "train",
            "source": "math_vi",
            "group_id": "grp-b",
            "gold": "3, 7",
            "label": 1,
            "label_status": "assigned",
            "correct_local": False,
            "correct_flash": True,
            "correct_pro": True,
        },
        {
            "id": "00003",
            "split": "train",
            "source": "vimathqa",
            "group_id": "grp-c",
            "gold": "1",
            "label": 2,
            "label_status": "assigned",
            "correct_local": False,
            "correct_flash": False,
            "correct_pro": True,
        },
        {
            "id": "00004",
            "split": "train",
            "source": "vnhsge",
            "group_id": "grp-d",
            "gold": "3x^2",
            "label": None,
            "label_status": "unknown",
            "correct_local": None,
            "correct_flash": None,
            "correct_pro": None,
        },
        {
            "id": "00005",
            "split": "val",
            "source": "math_vi",
            "group_id": "grp-e",
            "gold": "1/2",
            "label": 0 if include_heldout_labels else None,
            "label_status": "assigned" if include_heldout_labels else "unknown",
            "correct_local": True if include_heldout_labels else None,
            "correct_flash": True if include_heldout_labels else None,
            "correct_pro": True if include_heldout_labels else None,
        },
        {
            "id": "00006",
            "split": "test",
            "source": "vigsm8k",
            "group_id": "grp-f",
            "gold": "16",
            "label": 1 if include_heldout_labels else None,
            "label_status": "assigned" if include_heldout_labels else "unknown",
            "correct_local": False if include_heldout_labels else None,
            "correct_flash": True if include_heldout_labels else None,
            "correct_pro": True if include_heldout_labels else None,
        },
    ]

    ds_path = _write_jsonl(tmp_path / "dataset.jsonl", dataset_rows)
    lb_path = _write_jsonl(tmp_path / "labels.jsonl", label_rows)
    return ds_path, lb_path


def test_questions_all_schema_and_no_forbidden_fields(tmp_path):
    ds_path, lb_path = _synthetic_dataset_and_labels(tmp_path)
    out_dir = tmp_path / "bundle"
    manifest = prepare_kaggle_bundle(ds_path, lb_path, out_dir)

    questions = load_jsonl(out_dir / QUESTIONS_FILENAME)
    assert len(questions) == 6
    assert manifest["counts"]["questions_total"] == 6
    for rec in questions:
        assert tuple(rec.keys()) == QUESTIONS_FIELDS
        assert not (set(rec.keys()) & FORBIDDEN_QUESTION_FIELDS)


def test_train_labels_diagnostic_schema_and_zero_heldout_leakage(tmp_path):
    # Even if input labels.jsonl contains assigned val/test rows,
    # train_labels_diagnostic.jsonl MUST emit strictly 0 val and 0 test rows.
    ds_path, lb_path = _synthetic_dataset_and_labels(tmp_path, include_heldout_labels=True)
    out_dir = tmp_path / "bundle"
    manifest = prepare_kaggle_bundle(ds_path, lb_path, out_dir)

    train_labels = load_jsonl(out_dir / TRAIN_LABELS_FILENAME)
    questions_by_id = {r["id"]: r for r in load_jsonl(out_dir / QUESTIONS_FILENAME)}

    assert len(train_labels) == 3  # 00002, 00003, 00010 (train assigned only)
    assert manifest["diagnostic_only"] is True
    assert manifest["val_labels_present"] == 0
    assert manifest["test_labels_present"] == 0
    assert manifest["counts"]["train_labels_diagnostic_total"] == 3

    for rec in train_labels:
        assert tuple(rec.keys()) == TRAIN_LABELS_FIELDS
        assert questions_by_id[rec["id"]]["split"] == "train"
        assert isinstance(rec["label"], int)
        assert isinstance(rec["correct_local"], bool)
        assert isinstance(rec["correct_flash"], bool)
        assert isinstance(rec["correct_pro"], bool)


def test_string_id_and_math_symbol_preservation(tmp_path):
    ds_path, lb_path = _synthetic_dataset_and_labels(tmp_path)
    out_dir = tmp_path / "bundle"
    prepare_kaggle_bundle(ds_path, lb_path, out_dir)

    questions = load_jsonl(out_dir / QUESTIONS_FILENAME)
    ids = [r["id"] for r in questions]
    # Leading zeros preserved as strings, sorted lexicographically
    assert ids == ["00002", "00003", "00004", "00005", "00006", "00010"]
    assert all(isinstance(row_id, str) for row_id in ids)

    q_by_id = {r["id"]: r["question"] for r in questions}
    assert q_by_id["00010"] == "Tính $\\frac{1}{2} + \\frac{1}{3}$?"
    assert q_by_id["00002"] == "Giải phương trình $|x - 5| = 2$."


def test_manifest_sha256_and_verify_bundle_detects_tampering(tmp_path):
    ds_path, lb_path = _synthetic_dataset_and_labels(tmp_path)
    out_dir = tmp_path / "bundle"
    manifest = prepare_kaggle_bundle(ds_path, lb_path, out_dir)

    assert manifest["files"][QUESTIONS_FILENAME]["sha256"] == sha256_file(
        out_dir / QUESTIONS_FILENAME
    )
    assert manifest["files"][TRAIN_LABELS_FILENAME]["sha256"] == sha256_file(
        out_dir / TRAIN_LABELS_FILENAME
    )
    result = verify_bundle(out_dir)
    assert result["verified"] is True
    assert result["val_labels_present"] == 0
    assert result["test_labels_present"] == 0

    # Tamper with questions_all.jsonl -> verify_bundle must fail
    q_path = out_dir / QUESTIONS_FILENAME
    q_path.write_text(q_path.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        verify_bundle(out_dir)


def test_verify_bundle_rejects_injected_val_row_even_if_hash_updated(tmp_path):
    ds_path, lb_path = _synthetic_dataset_and_labels(tmp_path)
    out_dir = tmp_path / "bundle"
    prepare_kaggle_bundle(ds_path, lb_path, out_dir)

    # Inject a val row into train_labels_diagnostic.jsonl and update manifest sha256
    train_path = out_dir / TRAIN_LABELS_FILENAME
    rows = load_jsonl(train_path)
    rows.append(
        {
            "id": "00005",
            "group_id": "grp-e",
            "source": "math_vi",
            "question": "Tính tích phân $\\int_0^1 x\\,dx$.",
            "label": 0,
            "correct_local": True,
            "correct_flash": True,
            "correct_pro": True,
        }
    )
    _write_jsonl(train_path, rows)

    manifest_path = out_dir / MANIFEST_FILENAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"][TRAIN_LABELS_FILENAME]["sha256"] = sha256_file(train_path)
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    with pytest.raises(ValueError, match="Leakage detected"):
        verify_bundle(out_dir)


def test_deterministic_reproducibility(tmp_path):
    ds_path, lb_path = _synthetic_dataset_and_labels(tmp_path)
    out_a = tmp_path / "bundle_a"
    out_b = tmp_path / "bundle_b"

    manifest_a = prepare_kaggle_bundle(ds_path, lb_path, out_a)
    manifest_b = prepare_kaggle_bundle(ds_path, lb_path, out_b)

    assert manifest_a["files"] == manifest_b["files"]
    assert (out_a / QUESTIONS_FILENAME).read_bytes() == (out_b / QUESTIONS_FILENAME).read_bytes()
    assert (out_a / TRAIN_LABELS_FILENAME).read_bytes() == (
        out_b / TRAIN_LABELS_FILENAME
    ).read_bytes()


def test_validation_rejects_duplicate_ids_and_metadata_mismatch(tmp_path):
    ds_path, lb_path = _synthetic_dataset_and_labels(tmp_path)

    # Duplicate id in dataset
    dup_ds = tmp_path / "dup_dataset.jsonl"
    rows = load_jsonl(ds_path)
    rows.append(dict(rows[0]))
    _write_jsonl(dup_ds, rows)
    with pytest.raises(ValueError, match="Duplicate id"):
        prepare_kaggle_bundle(dup_ds, lb_path, tmp_path / "out_dup")

    # Split mismatch between dataset and labels
    bad_lb = tmp_path / "bad_labels.jsonl"
    lb_rows = load_jsonl(lb_path)
    lb_rows[0]["split"] = "val"
    _write_jsonl(bad_lb, lb_rows)
    with pytest.raises(ValueError, match="Metadata mismatch"):
        prepare_kaggle_bundle(ds_path, bad_lb, tmp_path / "out_mismatch")


def test_embedding_router_load_embedding_cache_compatibility(tmp_path):
    ds_path, lb_path = _synthetic_dataset_and_labels(tmp_path)
    out_dir = tmp_path / "bundle"
    prepare_kaggle_bundle(ds_path, lb_path, out_dir)

    questions = load_jsonl(out_dir / QUESTIONS_FILENAME)
    train_labels = load_jsonl(out_dir / TRAIN_LABELS_FILENAME)

    # Simulate Kaggle notebook outputs: emb_bge-m3.npy (float32, (N, D)) + emb_bge-m3_ids.json
    rng = np.random.default_rng(42)
    emb_matrix = rng.standard_normal((len(questions), 16)).astype(np.float32)
    ordered_ids = [r["id"] for r in questions]

    npy_path = tmp_path / "emb_bge-m3.npy"
    ids_path = tmp_path / "emb_bge-m3_ids.json"
    np.save(npy_path, emb_matrix)
    ids_path.write_text(json.dumps(ordered_ids, ensure_ascii=False), encoding="utf-8")

    # 1. load_embedding_cache reads exact Kaggle format with zero network access
    id_cache = load_embedding_cache(npy_path, ids_path)
    assert len(id_cache) == len(questions)
    assert set(id_cache.keys()) == set(ordered_ids)

    # 2. Map id -> question text using questions_all.jsonl and fit EmbeddingRouter offline
    id_to_question = {r["id"]: r["question"] for r in questions}
    question_cache = {id_to_question[row_id]: vec for row_id, vec in id_cache.items()}

    train_df = pd.DataFrame(train_labels)
    router = EmbeddingRouter(head="logreg", embedding_cache=question_cache, random_state=42)
    router.fit(train_df)

    # Predict on all 6 questions (including val/test) purely from cache (encoder=None)
    probs = router.predict_proba([r["question"] for r in questions])
    assert probs.shape == (len(questions), 3)
    assert np.all(np.isfinite(probs))
    assert np.all((probs >= 0.0) & (probs <= 1.0))


def test_cli_end_to_end_and_verify_only(tmp_path, capsys):
    ds_path, lb_path = _synthetic_dataset_and_labels(tmp_path)
    out_dir = tmp_path / "cli_bundle"

    rc = main(
        [
            "--dataset",
            str(ds_path),
            "--labels",
            str(lb_path),
            "--output-dir",
            str(out_dir),
        ]
    )
    assert rc == 0
    assert (out_dir / QUESTIONS_FILENAME).is_file()
    assert (out_dir / TRAIN_LABELS_FILENAME).is_file()
    assert (out_dir / MANIFEST_FILENAME).is_file()

    rc_verify = main(["--output-dir", str(out_dir), "--verify-only"])
    assert rc_verify == 0
    captured = capsys.readouterr().out
    assert '"verified": true' in captured


def _synthetic_cascade_dataset_and_labels(
    tmp_path: Path,
    *,
    shared_train_val_group: bool = False,
):
    val_group = "grp-a" if shared_train_val_group else "grp-e"
    dataset_rows = [
        {
            "id": "00001",
            "split": "train",
            "source": "vigsm8k",
            "group_id": "grp-a",
            "question": "Tính $1 + 1$?",
            "gold": "2",
        },
        {
            "id": "00002",
            "split": "train",
            "source": "math_vi",
            "group_id": "grp-b",
            "question": "Tính $2 + 3$?",
            "gold": "5",
        },
        {
            "id": "00003",
            "split": "train",
            "source": "vimathqa",
            "group_id": "grp-c",
            "question": "Tính $3 + 4$?",
            "gold": "7",
        },
        {
            "id": "00004",
            "split": "train",
            "source": "vnhsge",
            "group_id": "grp-d",
            "question": "Bài khó không tier nào giải được.",
            "gold": "42",
        },
        {
            "id": "00005",
            "split": "val",
            "source": "math_vi",
            "group_id": val_group,
            "question": "Tính tích phân $\\int_0^1 x\\,dx$.",
            "gold": "1/2",
        },
        {
            "id": "00006",
            "split": "test",
            "source": "vigsm8k",
            "group_id": "grp-f",
            "question": "Một hình vuông có cạnh $a = 4$, tính diện tích.",
            "gold": "16",
        },
    ]

    label_rows = [
        {
            "id": "00001",
            "label": 0,
            "status": "assigned",
            "slot_status": {"local": "complete", "flash": "skipped_cascade", "pro": "skipped_cascade"},
            "skipped": ["flash", "pro"],
            "correct_local": True,
            "correct_flash": None,
            "correct_pro": None,
        },
        {
            "id": "00002",
            "label": 1,
            "status": "assigned",
            "slot_status": {"local": "complete", "flash": "complete", "pro": "skipped_cascade"},
            "skipped": ["pro"],
            "correct_local": False,
            "correct_flash": True,
            "correct_pro": None,
        },
        {
            "id": "00003",
            "label": 2,
            "status": "assigned",
            "slot_status": {"local": "complete", "flash": "complete", "pro": "complete"},
            "skipped": [],
            "correct_local": False,
            "correct_flash": False,
            "correct_pro": True,
        },
        {
            "id": "00004",
            "label": 3,
            "status": "assigned",
            "slot_status": {"local": "complete", "flash": "complete", "pro": "complete"},
            "skipped": [],
            "correct_local": False,
            "correct_flash": False,
            "correct_pro": False,
        },
        {
            "id": "00005",
            "label": 0,
            "status": "assigned",
            "slot_status": {"local": "complete", "flash": "skipped_cascade", "pro": "skipped_cascade"},
            "skipped": ["flash", "pro"],
            "correct_local": True,
            "correct_flash": None,
            "correct_pro": None,
        },
        {
            "id": "00006",
            "label": 1,
            "status": "assigned",
            "slot_status": {"local": "complete", "flash": "complete", "pro": "skipped_cascade"},
            "skipped": ["pro"],
            "correct_local": False,
            "correct_flash": True,
            "correct_pro": None,
        },
    ]

    ds_path = _write_jsonl(tmp_path / "dataset.jsonl", dataset_rows)
    lb_path = _write_jsonl(tmp_path / "labels-cascade.jsonl", label_rows)
    return ds_path, lb_path


def test_cascade_format_default_train_only_and_zero_heldout_leakage(tmp_path):
    ds_path, lb_path = _synthetic_cascade_dataset_and_labels(tmp_path)
    out_dir = tmp_path / "bundle_cascade_default"
    manifest = prepare_kaggle_bundle(ds_path, lb_path, out_dir)

    assert manifest["diagnostic_only"] is True
    assert manifest["include_val"] is False
    assert manifest["label_format"] == "cascade"
    assert manifest["val_labels_present"] == 0
    assert manifest["test_labels_present"] == 0
    assert not (out_dir / VAL_LABELS_FILENAME).exists()

    train_labels = load_jsonl(out_dir / TRAIN_LABELS_FILENAME)
    assert len(train_labels) == 4
    by_id = {r["id"]: r for r in train_labels}
    assert by_id["00001"]["correct_local"] is True
    assert by_id["00001"]["correct_flash"] is None
    assert by_id["00001"]["correct_pro"] is None
    assert by_id["00002"]["correct_local"] is False
    assert by_id["00002"]["correct_flash"] is True
    assert by_id["00002"]["correct_pro"] is None
    assert by_id["00004"]["label"] == 3
    assert by_id["00004"]["correct_pro"] is False

    verified = verify_bundle(out_dir)
    assert verified["verified"] is True
    assert verified["label_format"] == "cascade"
    assert verified["val_labels_present"] == 0
    assert verified["test_labels_present"] == 0


def test_include_val_exports_val_labels_with_zero_test_leakage(tmp_path):
    ds_path, lb_path = _synthetic_cascade_dataset_and_labels(tmp_path)
    out_dir = tmp_path / "bundle_with_val"
    rc = main(
        [
            "--dataset",
            str(ds_path),
            "--labels",
            str(lb_path),
            "--output-dir",
            str(out_dir),
            "--include-val",
        ]
    )
    assert rc == 0

    manifest = json.loads((out_dir / MANIFEST_FILENAME).read_text(encoding="utf-8"))
    assert manifest["diagnostic_only"] is False
    assert manifest["include_val"] is True
    assert manifest["label_format"] == "cascade"
    assert manifest["val_labels_present"] == 1
    assert manifest["test_labels_present"] == 0
    assert manifest["counts"]["labels_by_split"] == {"train": 4, "val": 1, "test": 0}
    assert manifest["files"][VAL_LABELS_FILENAME]["sha256"] == sha256_file(
        out_dir / VAL_LABELS_FILENAME
    )

    val_labels = load_jsonl(out_dir / VAL_LABELS_FILENAME)
    assert len(val_labels) == 1
    assert val_labels[0]["id"] == "00005"
    assert val_labels[0]["group_id"] == "grp-e"
    assert val_labels[0]["correct_flash"] is None

    verified = verify_bundle(out_dir)
    assert verified["verified"] is True
    assert verified["include_val"] is True
    assert verified["val_labels_present"] == 1
    assert verified["test_labels_present"] == 0


def test_include_val_rejects_train_val_group_overlap(tmp_path):
    ds_path, lb_path = _synthetic_cascade_dataset_and_labels(
        tmp_path, shared_train_val_group=True
    )
    with pytest.raises(ValueError, match="Group leakage detected"):
        prepare_kaggle_bundle(ds_path, lb_path, tmp_path / "bundle_overlap", include_val=True)


def test_verify_bundle_rejects_test_row_injected_into_val_labels(tmp_path):
    ds_path, lb_path = _synthetic_cascade_dataset_and_labels(tmp_path)
    out_dir = tmp_path / "bundle_tamper_val"
    prepare_kaggle_bundle(ds_path, lb_path, out_dir, include_val=True)

    val_path = out_dir / VAL_LABELS_FILENAME
    rows = load_jsonl(val_path)
    rows.append(
        {
            "id": "00006",
            "group_id": "grp-f",
            "source": "vigsm8k",
            "question": "Một hình vuông có cạnh $a = 4$, tính diện tích.",
            "label": 1,
            "correct_local": False,
            "correct_flash": True,
            "correct_pro": None,
        }
    )
    _write_jsonl(val_path, rows)

    manifest_path = out_dir / MANIFEST_FILENAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["val_labels_present"] = len(rows)
    manifest["files"][VAL_LABELS_FILENAME]["sha256"] = sha256_file(val_path)
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    with pytest.raises(ValueError, match="Leakage detected"):
        verify_bundle(out_dir)


@pytest.mark.parametrize(
    "mutator",
    [
        lambda r: r.__setitem__("correct_flash", True),
        lambda r: r.__setitem__("correct_local", False),
        lambda r: r["slot_status"].__setitem__("flash", "complete"),
        lambda r: r.__setitem__("skipped", ["pro"]),
        lambda r: r.__setitem__("status", "unknown"),
    ],
)
def test_cascade_validation_rejects_contradictory_records(tmp_path, mutator):
    ds_path, lb_path = _synthetic_cascade_dataset_and_labels(tmp_path)
    rows = load_jsonl(lb_path)
    mutator(rows[0])  # row 00001 has label=0
    bad_lb = _write_jsonl(tmp_path / "bad-cascade.jsonl", rows)

    with pytest.raises(ValueError):
        prepare_kaggle_bundle(ds_path, bad_lb, tmp_path / "out_bad_cascade")


def test_3tier_validation_rejects_label_boolean_mismatch(tmp_path):
    ds_path, lb_path = _synthetic_dataset_and_labels(tmp_path)
    rows = load_jsonl(lb_path)
    rows[0]["correct_local"] = False  # label=0 contradicts correct_local=False
    bad_lb = _write_jsonl(tmp_path / "bad-3tier.jsonl", rows)

    with pytest.raises(ValueError, match="3-tier label mismatch"):
        prepare_kaggle_bundle(ds_path, bad_lb, tmp_path / "out_bad_3tier")
