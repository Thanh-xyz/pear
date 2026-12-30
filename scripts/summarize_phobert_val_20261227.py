#!/usr/bin/env python3
"""Summarize masked PhoBERT tier AUCs with deterministic iid bootstrap CIs."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
TIERS = ("local", "flash", "pro")
SEED = 20261227
N_BOOT = 2000


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def summarize(path: Path, split: str, rng: np.random.Generator) -> list[dict]:
    df = pd.read_json(path, lines=True)
    rows = []
    for tier in TIERS:
        y_all = df[f"correct_{tier}"]
        scores_all = df[f"p_{tier}"]
        mask = y_all.notna() & scores_all.notna()
        y = y_all.loc[mask].astype(int).to_numpy()
        scores = scores_all.loc[mask].astype(float).to_numpy()
        n = len(y)
        if n == 0 or np.unique(y).size != 2:
            auc, low, high, valid = np.nan, np.nan, np.nan, 0
        else:
            auc = float(roc_auc_score(y, scores))
            boot = []
            for _ in range(N_BOOT):
                ix = rng.integers(0, n, size=n)
                if np.unique(y[ix]).size == 2:
                    boot.append(float(roc_auc_score(y[ix], scores[ix])))
            low, high = (np.quantile(boot, [.025, .975]).tolist()
                         if boot else (np.nan, np.nan))
            valid = len(boot)
        rows.append({"split": split, "tier": tier, "auc": auc,
                     "n_valid": n, "n_positive": int(y.sum()),
                     "n_negative": int(n-y.sum()), "ci95_low": low,
                     "ci95_high": high, "bootstrap_requested": N_BOOT,
                     "bootstrap_valid": valid, "bootstrap_method": "iid_rows_percentile"})
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path,
                        default=ROOT / "report/results/phobert-val-20261227")
    args = parser.parse_args()
    inputs = {
        "val": ROOT / "models/phobert_router/val_predictions_phobert.jsonl",
        "oof": ROOT / "models/phobert_router/oof_predictions_phobert.jsonl",
    }
    expected = {
        "val": "13f8688ca1a9d86b6b2c10fa58f397c28ee848c8d266f97f629389a2930c0c6a",
        "oof": "f22e83b2a8cc6f8300ac2c9af5b76d73bd0c2ad703590538199581675026011c",
    }
    actual = {k: sha256(p) for k, p in inputs.items()}
    if actual != expected:
        raise SystemExit(f"input hash mismatch: {actual}")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    val = summarize(inputs["val"], "val", rng)
    oof = summarize(inputs["oof"], "oof_train", rng)
    pd.DataFrame(val).to_csv(args.output_dir / "auc_val.csv", index=False)
    pd.DataFrame(oof).to_csv(args.output_dir / "auc_oof.csv", index=False)
    manifest = {"task_id": "AP12008", "seed": SEED, "bootstrap_replicates": N_BOOT,
                "input_files": {k: {"path": str(p.relative_to(ROOT)),
                    "sha256": actual[k], "rows": int(sum(1 for _ in p.open()))}
                    for k, p in inputs.items()},
                "outputs": ["auc_val.csv", "auc_oof.csv"],
                "mask": "only rows with non-null correct_tier and p_tier",
                "bootstrap": "iid row resampling; percentile 95% CI; undefined one-class replicates omitted"}
    (args.output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(pd.DataFrame(val).to_string(index=False))
    print(pd.DataFrame(oof).to_string(index=False))


if __name__ == "__main__":
    main()
