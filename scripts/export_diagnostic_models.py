"""Export diagnostic joblib router models trained on assigned train rows only (0 val/test).

Artifacts are saved under ``models/`` (gitignored) with an accompanying ``manifest.json``
recording input hashes, artifact SHA-256 digests, and exact save/load roundtrip parity checks.
Never downloads weights or accesses the network.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np

from scripts.audit_r3_embed import (
    DEFAULT_DATASET_JSONL,
    DEFAULT_EMB_IDS,
    DEFAULT_EMB_MANIFEST,
    DEFAULT_EMB_NPY,
    TARGET_COLUMNS,
    _display_path,
    _sha256,
    load_and_verify_embeddings,
    load_train_labeled,
)
from src.routers.embed import EmbeddingRouter
from src.routers.tfidf import TfidfRouter

DEFAULT_LABELS_JSONL = Path(
    "data/responses/resumable-labels-v1/snapshots/"
    "0d75f4a28a6d43c7a494b196435cf01f/labels.jsonl"
)
DEFAULT_OUT_DIR = Path("models")


def export_models(
    labels_jsonl: Path,
    dataset_jsonl: Path,
    emb_npy: Path,
    emb_ids: Path,
    emb_manifest: Path,
    out_dir: Path,
    seed: int = 42,
    include_pyvi: bool = True,
) -> dict[str, Any]:
    frame, load_meta = load_train_labeled(labels_jsonl, dataset_jsonl)
    if load_meta.get("val_rows_loaded", 0) != 0 or load_meta.get("test_rows_loaded", 0) != 0:
        raise AssertionError("Non-train rows leaked into diagnostic model export")

    question_cache, emb_meta = load_and_verify_embeddings(
        frame, emb_npy, emb_ids, emb_manifest
    )

    fit_df = frame[["question", *TARGET_COLUMNS]].reset_index(drop=True)
    probe_questions = fit_df["question"].tolist()[: min(10, len(fit_df))]

    resolved_out = out_dir.resolve()
    resolved_out.mkdir(parents=True, exist_ok=True)

    specs: list[dict[str, Any]] = [
        {
            "name": "tfidf",
            "filename": "tfidf.joblib",
            "family": "R2",
            "cls": TfidfRouter,
            "kwargs": {"C": 1.0, "mode": "binary", "word_tokenizer": None, "random_state": seed},
            "needs_cache": False,
        },
        {
            "name": "embed_logreg",
            "filename": "embed_logreg.joblib",
            "family": "R3",
            "cls": EmbeddingRouter,
            "kwargs": {
                "head": "logreg",
                "use_manual_features": False,
                "random_state": seed,
            },
            "needs_cache": True,
        },
        {
            "name": "embed_mlp_sigmoid",
            "filename": "embed_mlp_sigmoid.joblib",
            "family": "R3",
            "cls": EmbeddingRouter,
            "kwargs": {
                "head": "mlp",
                "calibration": "sigmoid",
                "calibration_cv": 3,
                "use_manual_features": False,
                "random_state": seed,
            },
            "needs_cache": True,
        },
        {
            "name": "embed_knn20",
            "filename": "embed_knn20.joblib",
            "family": "R3",
            "cls": EmbeddingRouter,
            "kwargs": {
                "head": "knn",
                "n_neighbors": 20,
                "use_manual_features": False,
                "random_state": seed,
            },
            "needs_cache": True,
        },
    ]

    if include_pyvi:
        specs.insert(
            1,
            {
                "name": "tfidf_pyvi",
                "filename": "tfidf_pyvi.joblib",
                "family": "R2",
                "cls": TfidfRouter,
                "kwargs": {
                    "C": 1.0,
                    "mode": "binary",
                    "word_tokenizer": "pyvi",
                    "random_state": seed,
                },
                "needs_cache": False,
            },
        )

    exported: dict[str, dict[str, Any]] = {}
    for spec in specs:
        kwargs = dict(spec["kwargs"])
        if spec["needs_cache"]:
            kwargs["embedding_cache"] = question_cache
        router = spec["cls"](**kwargs).fit(fit_df)
        expected_scores = router.predict_proba(probe_questions)

        artifact_path = resolved_out / spec["filename"]
        router.save(artifact_path)

        if spec["needs_cache"]:
            loaded = spec["cls"].load(artifact_path, embedding_cache=question_cache)
        else:
            loaded = spec["cls"].load(artifact_path)

        loaded_scores = loaded.predict_proba(probe_questions)
        if not np.allclose(expected_scores, loaded_scores, rtol=0.0, atol=1e-12):
            raise AssertionError(
                f"Save/load roundtrip predict_proba mismatch for {spec['name']}"
            )
        if router.route(probe_questions, threshold=0.5) != loaded.route(probe_questions, threshold=0.5):
            raise AssertionError(
                f"Save/load roundtrip route(tau=0.5) mismatch for {spec['name']}"
            )

        exported[spec["name"]] = {
            "family": spec["family"],
            "class_name": spec["cls"].__name__,
            "config": spec["kwargs"],
            "path": _display_path(artifact_path),
            "size_bytes": int(artifact_path.stat().st_size),
            "sha256": _sha256(artifact_path),
            "roundtrip_probe_rows": int(len(probe_questions)),
            "roundtrip_parity_ok": True,
        }

    manifest = {
        "task_id": "ROUTER-03/DIAGNOSTIC-MODEL-EXPORT",
        "status": "DIAGNOSTIC_TRAIN_ONLY_EXPORT",
        "diagnostic_only": True,
        "split": "train",
        "scope_rows": int(len(frame)),
        "scope_groups": int(frame["group_id"].nunique()),
        "label_counts": {str(k): int(v) for k, v in frame["label"].value_counts().sort_index().items()},
        "seed": int(seed),
        "val_rows_loaded": 0,
        "test_rows_loaded": 0,
        "inputs": {
            "labels_jsonl": {"path": _display_path(labels_jsonl), "sha256": _sha256(labels_jsonl)},
            "dataset_jsonl": {"path": _display_path(dataset_jsonl), "sha256": _sha256(dataset_jsonl)},
            "emb_npy": {"path": _display_path(emb_npy), "sha256": _sha256(emb_npy)},
            "emb_ids": {"path": _display_path(emb_ids), "sha256": _sha256(emb_ids)},
            "emb_manifest": {"path": _display_path(emb_manifest), "sha256": _sha256(emb_manifest)},
            "embedding_dim": emb_meta["embedding_dim"],
            "embedding_model_name": emb_meta["model_name"],
        },
        "models": exported,
        "all_roundtrip_parity_ok": all(m["roundtrip_parity_ok"] for m in exported.values()),
        "limitations": [
            f"Fitted on {len(frame)} assigned train rows only (0 val/test); diagnostic snapshot, not final val-tuned production weights.",
            "EmbeddingRouter artifacts store fitted classifier heads without the embedding matrix; callers must supply encoder or embedding_cache on load.",
        ],
    }

    manifest_path = resolved_out / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels-jsonl", type=Path, default=DEFAULT_LABELS_JSONL)
    parser.add_argument("--dataset-jsonl", type=Path, default=DEFAULT_DATASET_JSONL)
    parser.add_argument("--emb-npy", type=Path, default=DEFAULT_EMB_NPY)
    parser.add_argument("--emb-ids", type=Path, default=DEFAULT_EMB_IDS)
    parser.add_argument("--emb-manifest", type=Path, default=DEFAULT_EMB_MANIFEST)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--no-pyvi", action="store_true")
    args = parser.parse_args(argv)

    manifest = export_models(
        labels_jsonl=args.labels_jsonl,
        dataset_jsonl=args.dataset_jsonl,
        emb_npy=args.emb_npy,
        emb_ids=args.emb_ids,
        emb_manifest=args.emb_manifest,
        out_dir=args.out_dir,
        seed=args.seed,
        include_pyvi=not args.no_pyvi,
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
