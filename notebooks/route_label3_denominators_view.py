"""Presentation only for AP320; counts and fractions come from its harness."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd

from examples.route_label3_denominators_offline import run_example


def build_views():
    example = run_example()
    coverage, fractions = [], []
    for name, result in example["scopes"].items():
        # Show every scope overall, plus full-fixture source breakdown.
        for view in result["example_denominators"]:
            if view["scope"] != "overall" and name != "full":
                continue
            coverage.append({"scenario": name, "scope": view["scope"],
                             "source": view["source"], **view["coverage"],
                             "excluded_rows": view["coverage"]["denominator"] - view["coverage"]["numerator"]})
            for basis in ("all_valid_pairs", "conditional_solvable_pairs"):
                for route, fraction in view[basis].items():
                    fractions.append({"scenario": name, "scope": view["scope"],
                                      "source": view["source"], "basis": basis,
                                      "route": route, **fraction})
    matrices = {
        name: pd.DataFrame(result["confusion"]["matrix"],
                           index=pd.Index(result["confusion"]["predicted_tiers"], name="predicted_tier"),
                           columns=pd.Index(result["confusion"]["true_labels"], name="routing_label"))
        for name, result in example["scopes"].items()
    }
    witness = next(row for row in example["fixture"] if row["id"] == "synthetic-2-0")
    return {"example": example, "coverage": pd.DataFrame(coverage, dtype=object),
            "fractions": pd.DataFrame(fractions, dtype=object), "matrices": matrices,
            "witness": pd.DataFrame([{**witness, "review_status": "not_reviewed"}], dtype=object),
            "excluded_examples": pd.DataFrame(example["fixture"][13:], dtype=object),
            "fixture_sha256": hashlib.sha256(json.dumps(example["fixture"], sort_keys=True,
                                                        allow_nan=False).encode()).hexdigest()}


def provenance(root: Path):
    paths = ("examples/route_label3_denominators_offline.py", "eval/error_analysis.py")
    return pd.DataFrame([{"path": path, "sha256": hashlib.sha256((root / path).read_bytes()).hexdigest()}
                         for path in paths])


def render_table(frame):
    """Explicitly name null rates; never fill undefined values with zero."""
    return frame.style.format(na_rep="unknown/null")
