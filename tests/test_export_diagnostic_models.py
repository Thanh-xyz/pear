"""Offline unit tests for scripts/export_diagnostic_models.py."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

import numpy as np
import pytest

from scripts.export_diagnostic_models import export_models, main
from src.routers.embed import EmbeddingRouter
from src.routers.tfidf import TfidfRouter


def _sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def _build_synthetic_fixture(tmp_path: Path) -> dict[str, Path]:
    questions = [
        ("id-01", "grp-01", "train", "Tính 2 + 3 bằng bao nhiêu?", True, True, True, 0),
        ("id-02", "grp-02", "train", "Tính 4 + 5 bằng bao nhiêu?", True, True, True, 0),
        ("id-03", "grp-03", "train", "Tính 7 - 2 bằng bao nhiêu?", True, True, True, 0),
        ("id-04", "grp-04", "train", "Tính 6 * 3 bằng bao nhiêu?", True, True, True, 0),
        ("id-05", "grp-05", "train", "Giải phương trình bậc hai x^2 - 5x + 6 = 0.", False, True, True, 1),
        ("id-06", "grp-06", "train", "Giải phương trình bậc hai x^2 - 3x + 2 = 0.", False, True, True, 1),
        ("id-07", "grp-07", "train", "Giải hệ phương trình x + y = 5 và x - y = 1.", False, True, True, 1),
        ("id-08", "grp-08", "train", "Tìm nghiệm phương trình x^2 - 9 = 0.", False, True, True, 1),
        ("id-09", "grp-09", "train", "Chứng minh bất đẳng thức Cauchy-Schwarz cho n số thực dương.", False, False, True, 2),
        ("id-10", "grp-10", "train", "Chứng minh tam giác ABC cân tại A và tứ giác nội tiếp.", False, False, True, 2),
        ("id-11", "grp-11", "train", "Tìm tất cả số nguyên tố p sao cho p^2 + 2 nguyên tố.", False, False, False, 3),
        ("id-12", "grp-12", "train", "Chứng minh tồn tại vô hạn số nguyên tố dạng 4k + 3.", False, False, False, 3),
        # Non-train rows that MUST be excluded
        ("id-val", "grp-val", "val", "Câu hỏi validation không được nạp.", True, True, True, 0),
        ("id-test", "grp-test", "test", "Câu hỏi test không được nạp.", True, True, True, 0),
    ]

    dataset_path = tmp_path / "dataset.jsonl"
    labels_path = tmp_path / "labels.jsonl"
    with dataset_path.open("w", encoding="utf-8") as df, labels_path.open("w", encoding="utf-8") as lf:
        for row_id, grp, split, q, cl, cf, cp, lbl in questions:
            q_sha = sha256(q.encode("utf-8")).hexdigest()
            df.write(json.dumps({
                "id": row_id,
                "group_id": grp,
                "source": "vimathqa",
                "split": split,
                "question": q,
                "content_sha256": q_sha,
            }, ensure_ascii=False) + "\n")
            lf.write(json.dumps({
                "id": row_id,
                "group_id": grp,
                "source": "vimathqa",
                "split": split,
                "label_status": "assigned",
                "label": lbl,
                "question_content_sha256": q_sha,
                "correct_local": cl,
                "correct_flash": cf,
                "correct_pro": cp,
                "cost_usd_local": 0.0,
                "cost_usd_flash": 0.0002,
                "cost_usd_pro": 0.0004,
                "latency_s_local": 1.0,
                "latency_s_flash": 2.0,
                "latency_s_pro": 3.0,
            }, ensure_ascii=False) + "\n")

    rng = np.random.default_rng(42)
    ids = [row[0] for row in questions]
    matrix = rng.normal(size=(len(ids), 16)).astype(np.float32)

    emb_npy = tmp_path / "emb_bge-m3.npy"
    emb_ids = tmp_path / "emb_bge-m3_ids.json"
    emb_manifest = tmp_path / "emb_manifest.json"
    np.save(emb_npy, matrix)
    emb_ids.write_text(json.dumps(ids), encoding="utf-8")
    emb_manifest.write_text(
        json.dumps(
            {
                "model_name": "synthetic-bge",
                "max_seq_length": 512,
                "normalize_embeddings": True,
                "device": "cpu",
                "artifacts": {
                    "emb_bge-m3.npy": {"sha256": _sha256(emb_npy)},
                    "emb_bge-m3_ids.json": {"sha256": _sha256(emb_ids)},
                },
            }
        ),
        encoding="utf-8",
    )

    return {
        "labels_jsonl": labels_path,
        "dataset_jsonl": dataset_path,
        "emb_npy": emb_npy,
        "emb_ids": emb_ids,
        "emb_manifest": emb_manifest,
        "out_dir": tmp_path / "models",
    }


def test_export_models_train_only_and_roundtrip(tmp_path):
    fx = _build_synthetic_fixture(tmp_path)
    manifest = export_models(
        labels_jsonl=fx["labels_jsonl"],
        dataset_jsonl=fx["dataset_jsonl"],
        emb_npy=fx["emb_npy"],
        emb_ids=fx["emb_ids"],
        emb_manifest=fx["emb_manifest"],
        out_dir=fx["out_dir"],
        seed=42,
        include_pyvi=False,
    )

    assert manifest["diagnostic_only"] is True
    assert manifest["split"] == "train"
    assert manifest["scope_rows"] == 12
    assert manifest["val_rows_loaded"] == 0
    assert manifest["test_rows_loaded"] == 0
    assert manifest["all_roundtrip_parity_ok"] is True

    expected_models = {"tfidf", "embed_logreg", "embed_mlp_sigmoid", "embed_knn20"}
    assert set(manifest["models"]) == expected_models
    for name in expected_models:
        entry = manifest["models"][name]
        artifact = Path(entry["path"])
        assert artifact.is_file()
        assert entry["size_bytes"] > 0
        assert entry["sha256"] == _sha256(artifact)
        assert entry["roundtrip_parity_ok"] is True

    loaded_tfidf = TfidfRouter.load(fx["out_dir"] / "tfidf.joblib")
    assert loaded_tfidf.predict_proba(["Tính 2 + 3 bằng bao nhiêu?"]).shape == (1, 3)

    loaded_mlp = EmbeddingRouter.load(fx["out_dir"] / "embed_mlp_sigmoid.joblib")
    assert loaded_mlp.calibration == "sigmoid"


def test_export_models_cli_with_pyvi(tmp_path):
    pytest.importorskip("pyvi")
    fx = _build_synthetic_fixture(tmp_path)
    rc = main([
        "--labels-jsonl", str(fx["labels_jsonl"]),
        "--dataset-jsonl", str(fx["dataset_jsonl"]),
        "--emb-npy", str(fx["emb_npy"]),
        "--emb-ids", str(fx["emb_ids"]),
        "--emb-manifest", str(fx["emb_manifest"]),
        "--out-dir", str(fx["out_dir"]),
        "--seed", "42",
    ])
    assert rc == 0
    manifest = json.loads((fx["out_dir"] / "manifest.json").read_text(encoding="utf-8"))
    assert "tfidf_pyvi" in manifest["models"]
    assert manifest["all_roundtrip_parity_ok"] is True
