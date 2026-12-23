"""Synthetic artifact -> Markdown -> shared checker; no work occurs on import."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from scripts.check_report_numbers import run_report_check


REPORTS = ("report/draft.md", "report/slides_outline.md")
PENDING = "[PENDING_TEST_RESULT]"


def create_example(root: Path) -> Path:
    """Create a NEW, explicitly supplied scratch root; refuse existing roots.

    Never pass the repository root. Refusing existing directories also prevents
    accidentally overwriting current reports or results.
    """
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=False)
    results = root / "report/results"
    results.mkdir(parents=True)
    # Deliberately invented observations, not model responses or held-out data.
    observations = pd.DataFrame({
        "id": ["synthetic-a", "synthetic-b", "synthetic-c", "synthetic-d"],
        "correct": [True, True, False, True],
        "cost_usd": [0.01, 0.02, 0.03, 0.04],
        "latency_s": [1.0, 2.0, 3.0, 6.0],
    })
    observations.to_csv(results / "observations.csv", index=False)
    # Aggregation reads the persisted artifact, not a second set of constants.
    persisted = pd.read_csv(results / "observations.csv")
    pd.DataFrame([{
        "system": "synthetic-only",
        "n": len(persisted),
        "accuracy": persisted["correct"].mean(),
        "cost_usd": persisted["cost_usd"].sum(),
    }]).to_csv(results / "summary.csv", index=False)
    (results / "telemetry.json").write_text(json.dumps({
        "scope": "synthetic-only; all four observations; no live inference",
        "latency_mean_s": float(persisted["latency_s"].mean()),
        "heldout": {"accuracy": None, "cost_usd": None, "latency_mean_s": None},
    }, indent=2) + "\n", encoding="utf-8")
    render_documents(root)
    return root


def render_documents(root: Path) -> None:
    """Render both scratch documents from CSV/JSON; held-out null stays pending."""
    results = root / "report/results"
    row = pd.read_csv(results / "summary.csv").iloc[0]
    telemetry = json.loads((results / "telemetry.json").read_text(encoding="utf-8"))
    if any(value is not None for value in telemetry["heldout"].values()):
        raise ValueError("This synthetic walkthrough must not contain held-out measurements")
    table = (
        "Scope: synthetic-only, all observations; not VAL/TEST or a benchmark.\n\n"
        "Accuracy = correct / n (%); cost = sum over n observations (USD); "
        "latency = arithmetic mean over the same n observations (s).\n\n"
        "| Scope | n | Accuracy (%) | Total cost (USD) | Mean latency (s) |\n"
        "|---|---:|---:|---:|---:|\n"
        f"| synthetic-only | {int(row['n'])} | {row['accuracy'] * 100:.2f}% | "
        f"{row['cost_usd']:.4f} | {telemetry['latency_mean_s']:.3f} s |\n"
        f"| held-out (not measured) | unknown | {PENDING} | {PENDING} | {PENDING} |\n"
    )
    rules = []
    for report in REPORTS:
        (root / report).write_text(f"# Synthetic {Path(report).stem}\n\n" + table, encoding="utf-8")
        for column, source_col, scale, tolerance in (
            ("n", "n", 1, 0),
            ("Accuracy (%)", "accuracy", 100, 0.005),
            ("Total cost (USD)", "cost_usd", 1, 0.00005),
            ("Mean latency (s)", None, 1, 0.0005),
        ):
            rule = {
                "id": f"{report}:{column}", "report_file": report,
                "row_key": "synthetic-only", "column": column,
                "scale": scale, "tol": tolerance,
            }
            if source_col is None:
                rule.update(source_file="telemetry.json", source_json_path="latency_mean_s")
            else:
                rule.update(source_file="summary.csv", source_key_col="system",
                            source_key_val="synthetic-only", source_col=source_col)
            rules.append(rule)
    (results / "metrics_map.json").write_text(json.dumps(rules, indent=2) + "\n", encoding="utf-8")


def run_walkthrough(root: Path) -> dict[str, Any]:
    """Create scratch artifacts, check pass/tamper/strict paths, restore Markdown."""
    root = create_example(root)
    clean = run_report_check(root)
    draft = root / REPORTS[0]
    original = draft.read_text(encoding="utf-8")
    # Change exactly one displayed number, leaving source artifacts untouched.
    before = f"{pd.read_csv(root / 'report/results/summary.csv').iloc[0]['accuracy'] * 100:.2f}%"
    after = f"{float(before[:-1]) + 1:.2f}%"
    if original.count(before) != 1:
        raise ValueError("Negative control must target exactly one cell")
    try:
        draft.write_text(original.replace(before, after, 1), encoding="utf-8")
        tampered = run_report_check(root)
    finally:
        draft.write_text(original, encoding="utf-8")
    strict = run_report_check(root, strict=True)
    checks = {"clean": clean, "tampered": tampered, "strict": strict}
    (root / "walkthrough_checks.json").write_text(json.dumps(checks, indent=2) + "\n", encoding="utf-8")
    return checks
