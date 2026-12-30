#!/usr/bin/env python3
"""Summarize non-monotonic correctness pairs on val only (offline)."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
LABELS = ROOT / "data/processed/audits/2026-12-27/cascade-export-v5/labels-cascade.jsonl"
DATASET = ROOT / "data/processed/versions/150506-226498-data-registry-v2/dataset.jsonl"
OUT = ROOT / "report/results/nonmonotonic-val-20261227"
PAIRS = [("local", "flash"), ("local", "pro"), ("flash", "pro")]
SEED = 20261227


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def run(out: Path = OUT) -> dict:
    labels = pd.read_json(LABELS, lines=True, dtype={"id": "string"})
    registry = pd.read_json(DATASET, lines=True, dtype={"id": "string", "split": "string"})
    if labels.id.duplicated().any() or registry.id.duplicated().any():
        raise ValueError("duplicate IDs in input")
    val_ids = set(registry.loc[registry.split.eq("val"), "id"])
    val = labels.loc[labels.id.isin(val_ids)].copy()
    rows, selected = [], set()
    for left, right in PAIRS:
        eligible = val[f"correct_{left}"].notna() & val[f"correct_{right}"].notna()
        both = val.loc[eligible]
        hit = both[f"correct_{left}"].eq(True) & both[f"correct_{right}"].eq(False)
        ids = both.loc[hit, "id"].astype(str).tolist()
        selected.update(ids)
        denominator = int(len(both))
        rows.append({"pair": f"{left}_correct_{right}_wrong", "left_tier": left,
                     "right_tier": right, "numerator": int(hit.sum()), "denominator": denominator,
                     "rate": (float(hit.sum()) / denominator if denominator else None)})
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out / "pairs.csv", index=False)
    pd.DataFrame({"id": sorted(selected)}).to_csv(out / "ids.csv", index=False)
    manifest = {"seed": SEED, "scope": "val", "input_hashes": {"labels": sha(LABELS), "dataset": sha(DATASET)},
                "input_rows": {"labels": int(len(labels)), "dataset": int(len(registry))},
                "val_registry_ids": len(val_ids), "matched_val_label_ids": int(len(val)),
                "pair_rows": len(rows), "selected_unique_ids": len(selected),
                "null_correctness_excluded_from_pair_denominator": True}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    print(json.dumps(run(args.output), sort_keys=True))
