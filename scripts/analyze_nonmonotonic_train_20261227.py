#!/usr/bin/env python3
"""Offline summary of non-monotonic tier correctness on diagnostic train labels."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "data/processed/audits/2026-12-27/kaggle-bundle-v3/train_labels_diagnostic.jsonl"
OUT = ROOT / "report/results/nonmonotonic-train-20261227"
TIERS = ("local", "flash", "pro")
PAIRS = (("local", "flash"), ("local", "pro"), ("flash", "pro"))


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def run(output: Path = OUT) -> dict:
    df = pd.read_json(INPUT, lines=True, dtype={"id": "string", "source": "string"})
    required = {"id", "source", "correct_local", "correct_flash", "correct_pro"}
    if not required.issubset(df.columns):
        raise ValueError(f"missing required columns: {sorted(required - set(df.columns))}")
    if df.id.isna().any() or df.id.duplicated().any():
        raise ValueError("IDs must be present and unique")
    if len(df) != 724:
        raise ValueError(f"expected 724 train diagnostic rows; got {len(df)}")
    valid = df[list(f"correct_{t}" for t in TIERS)].notna().all(axis=1)
    if not valid.all():
        raise ValueError(f"expected all three correctness values valid; invalid rows={int((~valid).sum())}")
    if not df[list(f"correct_{t}" for t in TIERS)].isin([True, False]).all().all():
        raise ValueError("correctness columns must be boolean")

    pair_rows, id_rows, source_rows = [], [], []
    for left, right in PAIRS:
        mask = df[f"correct_{left}"].eq(True) & df[f"correct_{right}"].eq(False)
        pair = f"{left}_correct_{right}_wrong"
        pair_rows.append({"pair": pair, "left_tier": left, "right_tier": right,
                          "numerator": int(mask.sum()), "denominator": int(valid.sum()),
                          "rate": float(mask.sum() / valid.sum())})
        for row in df.loc[mask, ["id", "source"]].itertuples(index=False):
            id_rows.append({"pair": pair, "id": str(row.id), "source": str(row.source)})
        counts = df.loc[mask].groupby("source", dropna=False).size()
        for source, n in counts.items():
            source_rows.append({"pair": pair, "source": str(source), "numerator": int(n),
                                "denominator": int(valid.sum()), "rate": float(n / valid.sum())})
    output.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(pair_rows).to_csv(output / "pairs.csv", index=False)
    pd.DataFrame(id_rows, columns=["pair", "id", "source"]).sort_values(["pair", "id"]).to_csv(output / "ids.csv", index=False)
    pd.DataFrame(source_rows, columns=["pair", "source", "numerator", "denominator", "rate"]).to_csv(output / "by_source.csv", index=False)
    manifest = {"scope": "diagnostic train only", "input": str(INPUT.relative_to(ROOT)),
                "input_sha256": sha256(INPUT), "input_rows": len(df), "valid_all_three_rows": int(valid.sum()),
                "invalid_rows_excluded": int((~valid).sum()), "pair_count": len(pair_rows),
                "selected_pair_rows": len(id_rows), "outputs": ["pairs.csv", "ids.csv", "by_source.csv"]}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    print(json.dumps(run(args.output), sort_keys=True))
