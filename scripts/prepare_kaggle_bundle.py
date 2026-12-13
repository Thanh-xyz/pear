"""Build a leakage-safe Kaggle upload bundle for GPU encoding and diagnostic templates.

Exports:
- ``questions_all.jsonl``: All canonical dataset questions with metadata ONLY
  (``id``, ``split``, ``source``, ``group_id``, ``question``) — strictly no gold,
  labels, or model responses.
- ``train_labels_diagnostic.jsonl``: Assigned ``train``-split rows ONLY with
  ``id``, ``group_id``, ``source``, ``question``, ``label``, ``correct_local``,
  ``correct_flash``, ``correct_pro`` (strictly 0 ``val`` and 0 ``test`` rows).
- ``bundle_manifest.json``: Counts by split/source, SHA-256 digests of all
  bundle files and inputs, leakage assertions, and private Kaggle Dataset
  upload instructions.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

DEFAULT_DATASET_JSONL = Path(
    "data/processed/versions/150506-226498-data-registry-v2/dataset.jsonl"
)
DEFAULT_LABELS_JSONL = Path(
    "data/responses/resumable-labels-v1/snapshots/"
    "be6cecaa17f440ca862282d0bcea1e0d/labels.jsonl"
)
DEFAULT_OUTPUT_DIR = Path("data/processed/audits/2026-12-10/kaggle-bundle-v1")

QUESTIONS_FILENAME = "questions_all.jsonl"
TRAIN_LABELS_FILENAME = "train_labels_diagnostic.jsonl"
MANIFEST_FILENAME = "bundle_manifest.json"

QUESTIONS_FIELDS = ("id", "split", "source", "group_id", "question")
TRAIN_LABELS_FIELDS = (
    "id",
    "group_id",
    "source",
    "question",
    "label",
    "correct_local",
    "correct_flash",
    "correct_pro",
)
FORBIDDEN_QUESTION_FIELDS = frozenset(
    {
        "gold",
        "gold_raw",
        "label",
        "label_status",
        "need_strong",
        "correct_local",
        "correct_flash",
        "correct_pro",
        "pred_local",
        "pred_flash",
        "pred_pro",
        "explanation",
        "explanation_raw",
    }
)
VALID_LABELS = frozenset({0, 1, 2, 3})


def sha256_file(path: Path) -> str:
    """Compute hex SHA-256 digest of a file."""
    return sha256(path.read_bytes()).hexdigest()


def _display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(resolved)


def _require_nonempty_str(value: Any, field: str, context: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Expected non-empty string for {field!r} in {context}, got {value!r}")
    return value


def _coerce_bool(value: Any, field: str, row_id: str) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and not isinstance(value, bool) and value in (0, 1):
        return bool(value)
    raise ValueError(f"Expected boolean/0/1 for {field!r} on id={row_id!r}, got {value!r}")


def _coerce_label(value: Any, row_id: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value not in VALID_LABELS:
        raise ValueError(f"Expected integer label in {sorted(VALID_LABELS)} on id={row_id!r}, got {value!r}")
    return int(value)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    """Read a JSONL file into a list of dicts, preserving string IDs."""
    if not path.is_file():
        raise FileNotFoundError(f"JSONL file not found: {path}")
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, raw_line in enumerate(handle, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            obj = json.loads(stripped)
            if not isinstance(obj, dict):
                raise ValueError(f"Expected JSON object at {path}:{line_no}, got {type(obj).__name__}")
            records.append(obj)
    return records


def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    lines = [
        json.dumps(record, ensure_ascii=False, allow_nan=False)
        for record in records
    ]
    payload = ("\n".join(lines) + "\n") if lines else ""
    path.write_text(payload, encoding="utf-8")


def build_questions_records(dataset_rows: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Extract strictly question-metadata records with zero gold/label fields."""
    if not dataset_rows:
        raise ValueError("dataset_rows must not be empty")

    seen_ids: set[str] = set()
    records: list[dict[str, str]] = []
    for idx, row in enumerate(dataset_rows):
        context = f"dataset row {idx}"
        row_id = _require_nonempty_str(row.get("id"), "id", context)
        if row_id in seen_ids:
            raise ValueError(f"Duplicate id in dataset: {row_id!r}")
        seen_ids.add(row_id)

        record = {
            "id": row_id,
            "split": _require_nonempty_str(row.get("split"), "split", f"id={row_id!r}"),
            "source": _require_nonempty_str(row.get("source"), "source", f"id={row_id!r}"),
            "group_id": _require_nonempty_str(row.get("group_id"), "group_id", f"id={row_id!r}"),
            "question": _require_nonempty_str(row.get("question"), "question", f"id={row_id!r}"),
        }
        records.append(record)

    records.sort(key=lambda item: item["id"])
    return records


def build_train_labels_records(
    questions_records: list[dict[str, str]],
    label_rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Build train-only diagnostic label records and verify zero val/test leakage."""
    questions_by_id = {rec["id"]: rec for rec in questions_records}
    seen_label_ids: set[str] = set()
    train_records: list[dict[str, Any]] = []
    source_assigned_by_split: Counter[str] = Counter()

    for idx, row in enumerate(label_rows):
        row_id = _require_nonempty_str(row.get("id"), "id", f"labels row {idx}")
        if row_id in seen_label_ids:
            raise ValueError(f"Duplicate id in labels: {row_id!r}")
        seen_label_ids.add(row_id)

        if row_id not in questions_by_id:
            raise ValueError(f"Label id={row_id!r} not found in canonical dataset")

        q_rec = questions_by_id[row_id]
        for meta_field in ("split", "source", "group_id"):
            label_val = row.get(meta_field)
            if label_val is not None and label_val != q_rec[meta_field]:
                raise ValueError(
                    f"Metadata mismatch on id={row_id!r} field={meta_field!r}: "
                    f"dataset={q_rec[meta_field]!r} vs labels={label_val!r}"
                )

        raw_label = row.get("label")
        if raw_label is None:
            continue

        split = q_rec["split"]
        source_assigned_by_split[split] += 1
        if split != "train":
            # Never leak val or test labels into the diagnostic train bundle.
            continue

        train_records.append(
            {
                "id": row_id,
                "group_id": q_rec["group_id"],
                "source": q_rec["source"],
                "question": q_rec["question"],
                "label": _coerce_label(raw_label, row_id),
                "correct_local": _coerce_bool(row.get("correct_local"), "correct_local", row_id),
                "correct_flash": _coerce_bool(row.get("correct_flash"), "correct_flash", row_id),
                "correct_pro": _coerce_bool(row.get("correct_pro"), "correct_pro", row_id),
            }
        )

    train_records.sort(key=lambda item: item["id"])

    # Hard assertion: zero val/test rows in train_labels_diagnostic.jsonl.
    emitted_splits = Counter(questions_by_id[rec["id"]]["split"] for rec in train_records)
    if emitted_splits.get("val", 0) != 0 or emitted_splits.get("test", 0) != 0:
        raise AssertionError(
            f"Leakage detected in train_labels_diagnostic: {dict(emitted_splits)}"
        )
    if any(split != "train" for split in emitted_splits):
        raise AssertionError(
            f"Non-train split detected in train_labels_diagnostic: {dict(emitted_splits)}"
        )

    return train_records, dict(sorted(source_assigned_by_split.items()))


def prepare_kaggle_bundle(
    dataset_path: Path = DEFAULT_DATASET_JSONL,
    labels_path: Path = DEFAULT_LABELS_JSONL,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> dict[str, Any]:
    """Generate the Kaggle upload bundle and return its manifest dictionary."""
    dataset_rows = load_jsonl(dataset_path)
    label_rows = load_jsonl(labels_path)

    questions_records = build_questions_records(dataset_rows)
    train_records, source_assigned_by_split = build_train_labels_records(
        questions_records,
        label_rows,
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    questions_out = output_dir / QUESTIONS_FILENAME
    train_labels_out = output_dir / TRAIN_LABELS_FILENAME
    manifest_out = output_dir / MANIFEST_FILENAME

    _write_jsonl(questions_out, questions_records)
    _write_jsonl(train_labels_out, train_records)

    questions_by_split = dict(sorted(Counter(r["split"] for r in questions_records).items()))
    questions_by_source = dict(sorted(Counter(r["source"] for r in questions_records).items()))
    questions_by_split_and_source: dict[str, dict[str, int]] = {}
    for split in sorted(questions_by_split):
        split_sources = Counter(
            r["source"] for r in questions_records if r["split"] == split
        )
        questions_by_split_and_source[split] = dict(sorted(split_sources.items()))

    train_by_source = dict(sorted(Counter(r["source"] for r in train_records).items()))
    train_by_label = {
        str(k): v
        for k, v in sorted(Counter(r["label"] for r in train_records).items())
    }

    manifest: dict[str, Any] = {
        "bundle_version": "kaggle-bundle-v1",
        "diagnostic_only": True,
        "val_labels_present": 0,
        "test_labels_present": 0,
        "inputs": {
            "dataset_jsonl": {
                "path": _display_path(dataset_path),
                "rows": len(dataset_rows),
                "sha256": sha256_file(dataset_path),
            },
            "labels_jsonl": {
                "path": _display_path(labels_path),
                "rows": len(label_rows),
                "sha256": sha256_file(labels_path),
                "assigned_by_split": source_assigned_by_split,
            },
        },
        "counts": {
            "questions_total": len(questions_records),
            "questions_unique_groups": len({r["group_id"] for r in questions_records}),
            "questions_by_split": questions_by_split,
            "questions_by_source": questions_by_source,
            "questions_by_split_and_source": questions_by_split_and_source,
            "train_labels_diagnostic_total": len(train_records),
            "train_labels_diagnostic_unique_groups": len({r["group_id"] for r in train_records}),
            "train_labels_diagnostic_by_source": train_by_source,
            "train_labels_diagnostic_by_label": train_by_label,
        },
        "files": {
            QUESTIONS_FILENAME: {
                "path": QUESTIONS_FILENAME,
                "rows": len(questions_records),
                "bytes": questions_out.stat().st_size,
                "sha256": sha256_file(questions_out),
                "fields": list(QUESTIONS_FIELDS),
            },
            TRAIN_LABELS_FILENAME: {
                "path": TRAIN_LABELS_FILENAME,
                "rows": len(train_records),
                "bytes": train_labels_out.stat().st_size,
                "sha256": sha256_file(train_labels_out),
                "fields": list(TRAIN_LABELS_FIELDS),
            },
        },
        "embedding_cache_contract": {
            "loader": "src.routers.embed.load_embedding_cache(npy_path, ids_path)",
            "matrix_file": "emb_bge-m3.npy",
            "matrix_dtype": "float32",
            "matrix_shape": [len(questions_records), "D"],
            "ids_file": "emb_bge-m3_ids.json",
            "ids_format": "JSON list of unique non-empty string IDs aligned with matrix row order",
            "router_lookup_note": (
                "EmbeddingRouter.encode_or_lookup keys embedding_cache by question text. "
                "When loading id-keyed cache via load_embedding_cache(emb_npy, emb_ids_json), "
                "map id -> question using questions_all.jsonl before passing to EmbeddingRouter."
            ),
        },
        "kaggle_upload_instructions": [
            "1. Keep this dataset PRIVATE on Kaggle (never publish raw/licensed dataset splits publicly).",
            "2. Option A (Web UI): Go to https://www.kaggle.com/datasets -> New Dataset -> upload "
            "questions_all.jsonl, train_labels_diagnostic.jsonl, and bundle_manifest.json -> set Visibility = Private.",
            "3. Option B (Kaggle CLI): Create a dataset-metadata.json in this folder with "
            "{\"title\": \"vn-math-router-kaggle-bundle-v1\", \"id\": \"<username>/vn-math-router-kaggle-bundle-v1\", "
            "\"licenses\": [{\"name\": \"other\"}]} and run: kaggle datasets create -p <bundle_dir> (private by default).",
            "4. Attach the private dataset to notebooks/kaggle_encode_bge_m3.ipynb on a GPU T4 x2 or P100 session.",
            "5. Download emb_bge-m3.npy, emb_bge-m3_ids.json, and emb_manifest.json back to local cache "
            "and verify SHA-256 digests before running EmbeddingRouter.",
        ],
    }

    manifest_out.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return manifest


def verify_bundle(bundle_dir: Path) -> dict[str, Any]:
    """Verify integrity, SHA-256 hashes, schema, and zero val/test leakage of a bundle."""
    manifest_path = bundle_dir / MANIFEST_FILENAME
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Bundle manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    if manifest.get("diagnostic_only") is not True:
        raise ValueError("manifest.diagnostic_only must be True")
    if manifest.get("val_labels_present") != 0:
        raise ValueError("manifest.val_labels_present must be 0")
    if manifest.get("test_labels_present") != 0:
        raise ValueError("manifest.test_labels_present must be 0")

    for filename, meta in manifest["files"].items():
        file_path = bundle_dir / filename
        if not file_path.is_file():
            raise FileNotFoundError(f"Missing bundle file: {file_path}")
        actual_sha = sha256_file(file_path)
        if actual_sha != meta["sha256"]:
            raise ValueError(
                f"SHA-256 mismatch for {filename}: expected {meta['sha256']}, got {actual_sha}"
            )

    questions = load_jsonl(bundle_dir / QUESTIONS_FILENAME)
    train_labels = load_jsonl(bundle_dir / TRAIN_LABELS_FILENAME)

    questions_by_id: dict[str, dict[str, Any]] = {}
    for rec in questions:
        keys = set(rec.keys())
        if keys != set(QUESTIONS_FIELDS):
            raise ValueError(f"Unexpected fields in {QUESTIONS_FILENAME}: {sorted(keys)}")
        forbidden_found = keys & FORBIDDEN_QUESTION_FIELDS
        if forbidden_found:
            raise ValueError(f"Forbidden fields in {QUESTIONS_FILENAME}: {sorted(forbidden_found)}")
        row_id = _require_nonempty_str(rec["id"], "id", QUESTIONS_FILENAME)
        if row_id in questions_by_id:
            raise ValueError(f"Duplicate id in {QUESTIONS_FILENAME}: {row_id!r}")
        questions_by_id[row_id] = rec

    for rec in train_labels:
        keys = set(rec.keys())
        if keys != set(TRAIN_LABELS_FIELDS):
            raise ValueError(f"Unexpected fields in {TRAIN_LABELS_FILENAME}: {sorted(keys)}")
        row_id = _require_nonempty_str(rec["id"], "id", TRAIN_LABELS_FILENAME)
        if row_id not in questions_by_id:
            raise ValueError(f"Unknown id in {TRAIN_LABELS_FILENAME}: {row_id!r}")
        split = questions_by_id[row_id]["split"]
        if split != "train":
            raise ValueError(
                f"Leakage detected: {TRAIN_LABELS_FILENAME} contains id={row_id!r} from split={split!r}"
            )

    return {
        "verified": True,
        "questions_count": len(questions),
        "train_labels_count": len(train_labels),
        "val_labels_present": 0,
        "test_labels_present": 0,
        "manifest_sha256": sha256_file(manifest_path),
    }


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build and verify a leakage-safe Kaggle upload bundle."
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=DEFAULT_DATASET_JSONL,
        help="Path to canonical dataset.jsonl (default: %(default)s)",
    )
    parser.add_argument(
        "--labels",
        type=Path,
        default=DEFAULT_LABELS_JSONL,
        help="Path to labels.jsonl snapshot (default: %(default)s)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Output directory for the Kaggle bundle (default: %(default)s)",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Only verify an existing bundle at --output-dir without regenerating.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if not args.verify_only:
        manifest = prepare_kaggle_bundle(
            dataset_path=args.dataset,
            labels_path=args.labels,
            output_dir=args.output_dir,
        )
        print(
            json.dumps(
                {
                    "status": "BUNDLE_CREATED",
                    "output_dir": _display_path(args.output_dir),
                    "counts": manifest["counts"],
                    "files": {
                        name: {"rows": info["rows"], "sha256": info["sha256"]}
                        for name, info in manifest["files"].items()
                    },
                },
                indent=2,
                ensure_ascii=False,
                allow_nan=False,
            )
        )

    verification = verify_bundle(args.output_dir)
    print(json.dumps(verification, indent=2, ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
