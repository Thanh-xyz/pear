"""Fit fixed R1 per-tier trees on pinned train70 diagnostics; no inference."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib

from src.r1_tree_development import build_r1_tree_development


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--feature-audit", type=Path, required=True)
    parser.add_argument("--feature-audit-sha256", required=True)
    parser.add_argument("--feature-csv", type=Path, required=True)
    parser.add_argument("--feature-csv-sha256", required=True)
    parser.add_argument("--response-observations", type=Path, required=True)
    parser.add_argument("--response-observations-sha256", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--measure-overhead", action="store_true")
    args = parser.parse_args(argv)
    output = args.output_dir.resolve()
    if output.exists():
        raise ValueError("Refusing to overwrite R1 tree development artifacts")

    audit, tables, fitted_router = build_r1_tree_development(
        args.feature_audit, args.feature_audit_sha256,
        args.feature_csv, args.feature_csv_sha256,
        args.response_observations, args.response_observations_sha256,
        measure_overhead=args.measure_overhead)
    output.mkdir(parents=True, exist_ok=False)
    (output / "audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    for name, table in tables.items():
        table.to_csv(output / (name + ".csv"), index=False)
    models = output / "models"
    models.mkdir()
    joblib.dump(fitted_router, models / "r1_tree_router.joblib")
    for tier, estimator in fitted_router.estimators_.items():
        joblib.dump(estimator, models / f"r1_tree_{tier}.joblib")
    print(json.dumps(audit, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
