"""Presentation/export only for the AP192 synthetic replay (no routing rules)."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from uuid import uuid4

import matplotlib.pyplot as plt
import pandas as pd


def filter_cached(rows, id=None, condition=None):
    view = rows.copy(deep=True)
    for column, value in (("id", id), ("condition", condition)):
        if value is not None:
            view = view.loc[view[column].eq(value)].copy(deep=True)
    return view


def build_view(result):
    rows = result["observations"].copy(deep=True)
    rows["review_status"] = "not_reviewed"
    summary = rows.groupby("condition", sort=False).agg(
        n_ids=("id", "size"), fallback_count=("fallback", "sum"),
        parse_error_count=("parse_error", "sum"), client_error_count=("client_error", "sum"))
    summary["fallback_rate_pct"] = 100 * summary.fallback_count / summary.n_ids
    summary = summary.reset_index()
    fig, ax = plt.subplots(figsize=(10, 5), layout="constrained")
    bars = ax.bar(summary.condition, summary.fallback_rate_pct, label="Fallback / all fixture IDs")
    ax.bar_label(bars, labels=[f"{n}/{d}" for n, d in zip(summary.fallback_count, summary.n_ids)], padding=3)
    ax.set(xlabel="Synthetic response-format intervention", ylabel="Fallback (% of IDs per condition)",
           ylim=(0, 115), title="AP192 synthetic mechanism — not model robustness")
    ax.tick_params(axis="x", rotation=15)
    ax.legend(loc="upper left")
    return rows, summary, fig, ax


def export_view(result, rows, summary, fig, root, artifact_root=None):
    root = Path(root)
    base = Path(artifact_root) if artifact_root is not None else root / "data/processed/autopilot/20261222-sol2/artifacts/AP281"
    run = base / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid4().hex[:8])
    run.mkdir(parents=True, exist_ok=False)
    tables = {"observations": rows, "fallback_summary": summary,
              **{key: result[key] for key in ("transitions", "comparisons", "overhead")}}
    for name, frame in tables.items():
        frame.to_csv(run / f"{name}.csv", index=False, na_rep="null")
        # JSON is the typed source of truth: CSV 'null' must not be read as zero.
        (run / f"{name}.json").write_text(json.dumps(frame.to_dict("records"), ensure_ascii=False,
                                                     allow_nan=False, indent=2) + "\n", encoding="utf-8")
    fig.savefig(run / "fallback.png", dpi=140)
    sources = ["examples/llm_router_format_sensitivity_offline.py", "src/routers/llm_router.py",
               "notebooks/llm_format_fallback_view.py"]
    digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    manifest = {"task_id": "AP281", "metadata": result["metadata"], "review_status": "not_reviewed",
                "seed": None, "seed_note": "Deterministic fixture; no random sampling",
                "null_encoding": "JSON null; CSV literal null (not zero)",
                "tier_legend": {"0": "Local", "1": "Flash", "2": "Pro"},
                "source_sha256": {p: digest(root / p) for p in sources},
                "files": {p.name: digest(p) for p in sorted(run.iterdir())}}
    (run / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    return run, manifest
