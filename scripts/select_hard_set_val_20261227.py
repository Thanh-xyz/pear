#!/usr/bin/env python3
"""Export cascade-labeled hard examples that belong to the registry val split."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
LABELS = ROOT / "data/processed/audits/2026-12-27/cascade-export-v5/labels-cascade.jsonl"
DATASET = ROOT / "data/processed/versions/150506-226498-data-registry-v2/dataset.jsonl"
OUT = ROOT / "report/results/hard-set-val-20261227"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", type=Path, default=LABELS)
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()

    labels = pd.read_json(args.labels, lines=True, dtype={"id": "string"})[["id", "label"]]
    dataset = pd.read_json(args.dataset, lines=True, dtype={"id": "string", "group_id": "string"})
    needed = dataset[["id", "split", "source", "group_id"]]
    if labels["id"].duplicated().any() or needed["id"].duplicated().any():
        raise ValueError("duplicate ID in input; refusing ambiguous join")
    merged = labels.merge(needed, on="id", how="inner", validate="one_to_one")
    selected = merged.loc[(merged["split"] == "val") & merged["label"].isin([2, 3]),
                          ["id", "label", "source", "group_id"]].copy()
    selected["label"] = selected["label"].astype("int64")
    selected["id"] = selected["id"].astype("string")
    selected["group_id"] = selected["group_id"].astype("string")
    selected = selected.sort_values(["label", "source", "id"], kind="stable").reset_index(drop=True)
    args.out.mkdir(parents=True, exist_ok=True)
    selected.to_csv(args.out / "hard_val_ids.csv", index=False)
    manifest = {
        "task_id": "AP12003",
        "selection": "cascade label in {2,3} AND registry split == val; inner join by id",
        "rows": int(len(selected)),
        "counts_by_label": {str(k): int(v) for k, v in selected["label"].value_counts().sort_index().items()},
        "counts_by_source": {str(k): int(v) for k, v in selected["source"].value_counts().sort_index().items()},
        "inputs": {
            str(args.labels.relative_to(ROOT)): {"sha256": sha256(args.labels)},
            str(args.dataset.relative_to(ROOT)): {"sha256": sha256(args.dataset)},
        },
        "output": "hard_val_ids.csv",
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"rows": len(selected), "by_label": manifest["counts_by_label"],
                      "by_source": manifest["counts_by_source"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
