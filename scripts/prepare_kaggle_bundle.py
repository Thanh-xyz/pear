"""Build a leakage-safe Kaggle upload bundle for GPU encoding and diagnostic/training templates.

Exports:
- ``questions_all.jsonl``: All canonical dataset questions with metadata ONLY
  (``id``, ``split``, ``source``, ``group_id``, ``question``) — strictly no gold,
  labels, or model responses.
- ``train_labels_diagnostic.jsonl``: Assigned ``train``-split rows ONLY with
  ``id``, ``group_id``, ``source``, ``question``, ``label``, ``correct_local``,
  ``correct_flash``, ``correct_pro`` (strictly 0 ``val`` and 0 ``test`` rows).
  Supports both 3-tier ``labels.jsonl`` and cascade ``labels-cascade.jsonl``
  (where ``skipped_cascade`` tiers have ``correct_<tier>=None``).
- ``val_labels.jsonl`` (opt-in via ``--include-val``): Assigned ``val``-split
  rows ONLY with the same schema, plus strict ``group_id`` disjointness check
  against ``train`` (still strictly 0 ``test`` rows).
- ``bundle_manifest.json``: Counts by split/source, ``label_format``, SHA-256
  digests of all bundle files and inputs, leakage assertions, and private Kaggle
  Dataset upload instructions.
"""
from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Mapping, Sequence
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
VAL_LABELS_FILENAME = "val_labels.jsonl"
MANIFEST_FILENAME = "bundle_manifest.json"
TIERS = ("local", "flash", "pro")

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


def _is_cascade_record(row: Mapping[str, Any]) -> bool:
    if isinstance(row.get("slot_status"), Mapping):
        return True
    skipped = row.get("skipped")
    if isinstance(skipped, Sequence) and not isinstance(skipped, (str, bytes)):
        return True
    if "status" in row and "label_status" not in row:
        return True
    for tier in TIERS:
        if row.get(f"response_status_{tier}") == "skipped_cascade":
            return True
        if row.get(f"correct_{tier}") == "skipped_cascade":
            return True
    return False


def _extract_tier_booleans(
    row: Mapping[str, Any],
    label: int,
    row_id: str,
) -> tuple[dict[str, bool | None], str]:
    """Validate and extract (correct_local, correct_flash, correct_pro) and record format."""
    if _is_cascade_record(row):
        slot_status = row.get("slot_status")
        if "slot_status" in row and slot_status is not None:
            if not isinstance(slot_status, Mapping):
                raise ValueError(f"Expected mapping for 'slot_status' on id={row_id!r}, got {slot_status!r}")
            for idx, tier in enumerate(TIERS):
                expected_slot = "complete" if idx <= label else "skipped_cascade"
                if slot_status.get(tier) != expected_slot:
                    raise ValueError(
                        f"Cascade slot_status mismatch on id={row_id!r} tier={tier!r}: "
                        f"got {slot_status.get(tier)!r}, expected {expected_slot!r} for label={label}"
                    )

        skipped = row.get("skipped")
        if "skipped" in row and skipped is not None:
            if not isinstance(skipped, Sequence) or isinstance(skipped, (str, bytes)):
                raise ValueError(f"Expected sequence for 'skipped' on id={row_id!r}, got {skipped!r}")
            expected_skipped = list(TIERS[label + 1:])
            if len(skipped) != len(expected_skipped) or set(skipped) != set(expected_skipped):
                raise ValueError(
                    f"Cascade skipped mismatch on id={row_id!r}: "
                    f"got {list(skipped)!r}, expected {expected_skipped!r} for label={label}"
                )

        tier_bools: dict[str, bool | None] = {}
        for idx, tier in enumerate(TIERS):
            resp_status = row.get(f"response_status_{tier}")
            raw_correct = row.get(f"correct_{tier}")
            if idx <= label:
                if resp_status == "skipped_cascade":
                    raise ValueError(
                        f"Cascade tier {tier!r} cannot be skipped_cascade for label={label} on id={row_id!r}"
                    )
                coerced = _coerce_bool(raw_correct, f"correct_{tier}", row_id)
                expected_bool = idx == label
                if coerced is not expected_bool:
                    raise ValueError(
                        f"Cascade label mismatch on id={row_id!r}: label={label}, "
                        f"correct_{tier}={coerced!r} (expected {expected_bool!r})"
                    )
                tier_bools[tier] = coerced
            else:
                if f"response_status_{tier}" in row and resp_status not in (None, "skipped_cascade"):
                    raise ValueError(
                        f"Cascade skipped tier {tier!r} has unexpected response_status={resp_status!r} on id={row_id!r}"
                    )
                if raw_correct not in (None, "skipped_cascade"):
                    raise ValueError(
                        f"Cascade skipped tier {tier!r} on id={row_id!r} (label={label}) must have "
                        f"correct_{tier}=None or 'skipped_cascade', got {raw_correct!r}"
                    )
                tier_bools[tier] = None
        return tier_bools, "cascade"

    tier_bools_3tier = {
        tier: _coerce_bool(row.get(f"correct_{tier}"), f"correct_{tier}", row_id)
        for tier in TIERS
    }
    vals = [tier_bools_3tier[tier] for tier in TIERS]
    expected_label = vals.index(True) if True in vals else 3
    if expected_label != label:
        raise ValueError(
            f"3-tier label mismatch on id={row_id!r}: label={label}, "
            f"expected={expected_label} from {tier_bools_3tier}"
        )
    return dict(tier_bools_3tier), "3-tier"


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


def _resolve_label_format(formats: set[str]) -> str:
    if not formats:
        return "empty"
    if len(formats) == 1:
        return next(iter(formats))
    return "mixed"


def build_split_labels_records(
    questions_records: list[dict[str, str]],
    label_rows: list[dict[str, Any]],
    *,
    include_val: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, int], str]:
    """Build train (and optionally val) label records and enforce zero test/group leakage."""
    questions_by_id = {rec["id"]: rec for rec in questions_records}
    seen_label_ids: set[str] = set()
    train_records: list[dict[str, Any]] = []
    val_records: list[dict[str, Any]] = []
    source_assigned_by_split: Counter[str] = Counter()
    detected_formats: set[str] = set()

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

        row_status = row.get("label_status") if row.get("label_status") is not None else row.get("status")
        raw_label = row.get("label")
        if raw_label is None:
            if row_status == "assigned":
                raise ValueError(f"Assigned status with null label on id={row_id!r}")
            continue

        if row_status is not None and row_status != "assigned":
            raise ValueError(
                f"Non-assigned status {row_status!r} with non-null label={raw_label!r} on id={row_id!r}"
            )

        label = _coerce_label(raw_label, row_id)
        tier_bools, row_format = _extract_tier_booleans(row, label, row_id)
        detected_formats.add(row_format)

        split = q_rec["split"]
        source_assigned_by_split[split] += 1
        if split == "test":
            # Strictly never leak test labels into any Kaggle bundle.
            continue
        if split != "train" and not (include_val and split == "val"):
            continue

        emitted = {
            "id": row_id,
            "group_id": q_rec["group_id"],
            "source": q_rec["source"],
            "question": q_rec["question"],
            "label": label,
            "correct_local": tier_bools["local"],
            "correct_flash": tier_bools["flash"],
            "correct_pro": tier_bools["pro"],
        }
        if split == "train":
            train_records.append(emitted)
        else:
            val_records.append(emitted)

    train_records.sort(key=lambda item: item["id"])
    val_records.sort(key=lambda item: item["id"])

    # Hard assertions: zero test rows anywhere, zero val rows in train_labels_diagnostic.
    emitted_train_splits = Counter(questions_by_id[rec["id"]]["split"] for rec in train_records)
    if emitted_train_splits.get("val", 0) != 0 or emitted_train_splits.get("test", 0) != 0:
        raise AssertionError(
            f"Leakage detected in train_labels_diagnostic: {dict(emitted_train_splits)}"
        )
    if any(split != "train" for split in emitted_train_splits):
        raise AssertionError(
            f"Non-train split detected in train_labels_diagnostic: {dict(emitted_train_splits)}"
        )

    emitted_val_splits = Counter(questions_by_id[rec["id"]]["split"] for rec in val_records)
    if emitted_val_splits.get("test", 0) != 0 or any(split != "val" for split in emitted_val_splits):
        raise AssertionError(
            f"Leakage detected in val_labels: {dict(emitted_val_splits)}"
        )

    if include_val:
        train_groups = {rec["group_id"] for rec in train_records}
        val_groups = {rec["group_id"] for rec in val_records}
        overlap = sorted(train_groups & val_groups)
        if overlap:
            raise ValueError(
                f"Group leakage detected between train and val ({len(overlap)} shared groups): "
                f"{overlap[:5]}"
            )

    return (
        train_records,
        val_records,
        dict(sorted(source_assigned_by_split.items())),
        _resolve_label_format(detected_formats),
    )


def build_train_labels_records(
    questions_records: list[dict[str, str]],
    label_rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Build train-only diagnostic label records and verify zero val/test leakage."""
    train_records, _, source_assigned_by_split, _ = build_split_labels_records(
        questions_records,
        label_rows,
        include_val=False,
    )
    return train_records, source_assigned_by_split


def prepare_kaggle_bundle(
    dataset_path: Path = DEFAULT_DATASET_JSONL,
    labels_path: Path = DEFAULT_LABELS_JSONL,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    include_val: bool = False,
) -> dict[str, Any]:
    """Generate the Kaggle upload bundle and return its manifest dictionary."""
    dataset_rows = load_jsonl(dataset_path)
    label_rows = load_jsonl(labels_path)

    questions_records = build_questions_records(dataset_rows)
    train_records, val_records, source_assigned_by_split, label_format = build_split_labels_records(
        questions_records,
        label_rows,
        include_val=include_val,
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    questions_out = output_dir / QUESTIONS_FILENAME
    train_labels_out = output_dir / TRAIN_LABELS_FILENAME
    val_labels_out = output_dir / VAL_LABELS_FILENAME
    manifest_out = output_dir / MANIFEST_FILENAME

    _write_jsonl(questions_out, questions_records)
    _write_jsonl(train_labels_out, train_records)
    if include_val:
        _write_jsonl(val_labels_out, val_records)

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
    val_by_source = dict(sorted(Counter(r["source"] for r in val_records).items()))
    val_by_label = {
        str(k): v
        for k, v in sorted(Counter(r["label"] for r in val_records).items())
    }

    counts: dict[str, Any] = {
        "questions_total": len(questions_records),
        "questions_unique_groups": len({r["group_id"] for r in questions_records}),
        "questions_by_split": questions_by_split,
        "questions_by_source": questions_by_source,
        "questions_by_split_and_source": questions_by_split_and_source,
        "train_labels_diagnostic_total": len(train_records),
        "train_labels_diagnostic_unique_groups": len({r["group_id"] for r in train_records}),
        "train_labels_diagnostic_by_source": train_by_source,
        "train_labels_diagnostic_by_label": train_by_label,
        "labels_by_split": {
            "train": len(train_records),
            "val": len(val_records) if include_val else 0,
            "test": 0,
        },
        "train_val_group_overlap": 0,
    }
    if include_val:
        counts.update(
            {
                "val_labels_total": len(val_records),
                "val_labels_unique_groups": len({r["group_id"] for r in val_records}),
                "val_labels_by_source": val_by_source,
                "val_labels_by_label": val_by_label,
            }
        )

    files_meta: dict[str, Any] = {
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
    }
    if include_val:
        files_meta[VAL_LABELS_FILENAME] = {
            "path": VAL_LABELS_FILENAME,
            "rows": len(val_records),
            "bytes": val_labels_out.stat().st_size,
            "sha256": sha256_file(val_labels_out),
            "fields": list(TRAIN_LABELS_FIELDS),
        }

    manifest: dict[str, Any] = {
        "bundle_version": "kaggle-bundle-v1",
        "diagnostic_only": not include_val,
        "include_val": include_val,
        "label_format": label_format,
        "val_labels_present": len(val_records) if include_val else 0,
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
                "label_format": label_format,
                "assigned_by_split": source_assigned_by_split,
            },
        },
        "counts": counts,
        "files": files_meta,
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
    """Verify integrity, SHA-256 hashes, schema, and zero test/group leakage of a bundle."""
    manifest_path = bundle_dir / MANIFEST_FILENAME
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Bundle manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    if manifest.get("test_labels_present") != 0:
        raise ValueError("manifest.test_labels_present must be 0")

    include_val = bool(manifest.get("include_val", False))
    if not include_val:
        if manifest.get("diagnostic_only") is not True:
            raise ValueError("manifest.diagnostic_only must be True")
        if manifest.get("val_labels_present") != 0:
            raise ValueError("manifest.val_labels_present must be 0")
    else:
        if VAL_LABELS_FILENAME not in manifest.get("files", {}):
            raise ValueError(f"manifest.files missing {VAL_LABELS_FILENAME} when include_val=True")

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

    val_labels: list[dict[str, Any]] = []
    if include_val:
        val_labels = load_jsonl(bundle_dir / VAL_LABELS_FILENAME)
        if len(val_labels) != manifest.get("val_labels_present"):
            raise ValueError(
                f"val_labels_present mismatch: manifest={manifest.get('val_labels_present')}, "
                f"actual={len(val_labels)}"
            )
        for rec in val_labels:
            keys = set(rec.keys())
            if keys != set(TRAIN_LABELS_FIELDS):
                raise ValueError(f"Unexpected fields in {VAL_LABELS_FILENAME}: {sorted(keys)}")
            row_id = _require_nonempty_str(rec["id"], "id", VAL_LABELS_FILENAME)
            if row_id not in questions_by_id:
                raise ValueError(f"Unknown id in {VAL_LABELS_FILENAME}: {row_id!r}")
            split = questions_by_id[row_id]["split"]
            if split != "val":
                raise ValueError(
                    f"Leakage detected: {VAL_LABELS_FILENAME} contains id={row_id!r} from split={split!r}"
                )

        train_groups = {rec["group_id"] for rec in train_labels}
        val_groups = {rec["group_id"] for rec in val_labels}
        overlap = sorted(train_groups & val_groups)
        if overlap:
            raise ValueError(
                f"Group leakage detected between train and val ({len(overlap)} shared groups): "
                f"{overlap[:5]}"
            )

    return {
        "verified": True,
        "include_val": include_val,
        "label_format": manifest.get("label_format"),
        "questions_count": len(questions),
        "train_labels_count": len(train_labels),
        "val_labels_present": len(val_labels) if include_val else 0,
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
        "--include-val",
        action="store_true",
        help="Opt-in: export val_labels.jsonl alongside train_labels_diagnostic.jsonl (0 test rows).",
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
            include_val=args.include_val,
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
