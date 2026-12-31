#!/usr/bin/env python3
"""Offline audit of PhoBERT val routing errors and modeled tier costs.

Uses only PhoBERT val predictions and assigned cascade labels. Labels 0..2
identify the first observed correct tier; label 3 has no correct tier and is
reported separately, never called under/over-routing. Threshold selection is
in-sample. Per-record token telemetry is optional; absent telemetry means USD
cost is null rather than inferred from list prices alone.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "report/results/hybrid-cascade-val-20261230/manifest.json"
DEFAULT_CONFIG = ROOT / "configs/models.yaml"
DEFAULT_OUTPUT = ROOT / "report/results/error-tiers-val-20261231"
TIERS = ("local", "flash", "pro")


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open(encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            value = json.loads(line)
            if not isinstance(value, dict):
                raise ValueError(f"{path}:{n}: expected object")
            rows.append(value)
    return rows


def load_panel(manifest_path: Path) -> tuple[pd.DataFrame, dict[str, Path]]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    inputs = manifest["input_files"]
    paths = {k: ROOT / v["path"] for k, v in inputs.items()}
    expected_rows = manifest["rows_used"]
    preds = read_jsonl(paths["phobert_val_predictions"])
    labels = read_jsonl(paths["cascade_labels"])
    pmap = {}
    for r in preds:
        rid = r.get("id")
        if not isinstance(rid, str) or not rid.strip() or rid in pmap:
            raise ValueError("prediction IDs must be unique nonempty strings")
        if r.get("split", "val") != "val":
            raise ValueError(f"non-val prediction in input: {rid}")
        for t in TIERS:
            p = r.get("p_" + t)
            if not isinstance(p, (int, float)) or isinstance(p, bool) or not 0 <= p <= 1:
                raise ValueError(f"invalid p_{t}: {rid}")
        pmap[rid] = r
    lmap = {}
    for r in labels:
        rid = r.get("id")
        if not isinstance(rid, str) or not rid.strip():
            raise ValueError("cascade ID must be nonempty string")
        if rid not in pmap:  # do not inspect/evaluate out-of-panel IDs
            continue
        if rid in lmap:
            raise ValueError(f"duplicate assigned-panel cascade ID: {rid}")
        if r.get("status") == "assigned":
            lmap[rid] = r
    records = []
    for rid, pred in pmap.items():
        lab = lmap.get(rid)
        if lab is None:
            continue
        label = lab.get("label")
        if type(label) is not int or label not in range(4):
            raise ValueError(f"invalid label for {rid}")
        records.append({"id": rid, "source": pred["source"], "label": label,
                        **{"p_" + t: float(pred["p_" + t]) for t in TIERS},
                        **{k: pred.get(k) for t in TIERS for k in (f"input_tokens_{t}", f"output_tokens_{t}")}})
    frame = pd.DataFrame(records)
    if len(frame) != expected_rows or frame.id.duplicated().any():
        raise ValueError(f"panel row mismatch or duplicate: {len(frame)} vs manifest {expected_rows}")
    return frame, paths


def pick_tier(row: pd.Series, threshold: float, two_tier: bool) -> str:
    tiers = ("flash", "pro") if two_tier else TIERS
    for tier in tiers:
        if row["p_" + tier] >= threshold:
            return tier
    return "pro"


def summarize(frame: pd.DataFrame, threshold: float, two_tier: bool) -> tuple[dict[str, Any], pd.DataFrame]:
    rows = []
    rank = {t: i for i, t in enumerate(("flash", "pro") if two_tier else TIERS)}
    for _, row in frame.iterrows():
        selected = pick_tier(row, threshold, two_tier)
        y = int(row.label)
        # A two-tier policy has no local option: labels 0 and 1 are both
        # satisfied by Flash, while label 2 needs Pro. Label 3 remains
        # unresolved and is not silently converted into a routing error.
        expected = None if y == 3 else ("flash" if two_tier and y <= 1 else "pro" if two_tier else TIERS[y])
        status = "no_correct_tier_label3" if expected is None else ("under" if rank[selected] < rank[expected] else "over" if rank[selected] > rank[expected] else "aligned")
        rows.append({"id": row.id, "source": row.source, "label": y, "expected_tier": expected, "selected_tier": selected,
                     "routing_error": status, "quality_observed": (selected == expected) if expected is not None else False})
    d = pd.DataFrame(rows)
    eligible = d.label < 3
    counts = d.routing_error.value_counts().to_dict()
    n = len(d)
    summary = {"policy": "two_tier_flash_pro" if two_tier else "three_tier_local_flash_pro",
               "threshold": threshold, "rows": n, "error_findings": int(d.routing_error.isin(["under", "over"]).sum()),
               "under_count": int(counts.get("under", 0)), "over_count": int(counts.get("over", 0)),
               "aligned_count": int(counts.get("aligned", 0)), "label3_no_correct_tier": int(counts.get("no_correct_tier_label3", 0)),
               "under_rate_all": float(counts.get("under", 0) / n), "over_rate_all": float(counts.get("over", 0) / n),
               "under_rate_label0_2": float(counts.get("under", 0) / eligible.sum()) if eligible.any() else None,
               "over_rate_label0_2": float(counts.get("over", 0) / eligible.sum()) if eligible.any() else None,
               "quality_known_correct": int(d.loc[eligible, "quality_observed"].sum()),
               "quality_denominator_label0_2": int(eligible.sum()),
               "quality_on_label3": None,
               "by_source": {str(source): {k: int((part.routing_error == k).sum()) for k in ("under", "over", "aligned", "no_correct_tier_label3")}
                             for source, part in d.groupby("source", sort=True)}}
    return summary, d


def token_cost(frame: pd.DataFrame, prices: dict[str, Any], threshold: float, two_tier: bool, pro_discount: float = 1.0) -> dict[str, Any]:
    # Cost is calculable only when both token fields are present for every invoked tier.
    total = 0.0
    calls = 0
    missing = 0
    _, routing = summarize(frame, threshold, two_tier)
    routing_by_id = routing.set_index("id")
    buckets = {k: {"total": 0.0, "known": 0, "missing": 0} for k in ("under", "over", "aligned", "no_correct_tier_label3")}
    for _, row in frame.iterrows():
        tier = pick_tier(row, threshold, two_tier)
        bucket = routing_by_id.loc[row.id, "routing_error"]
        ik, ok = f"input_tokens_{tier}", f"output_tokens_{tier}"
        inp, out = row.get(ik), row.get(ok)
        if pd.isna(inp) or pd.isna(out):
            missing += 1
            buckets[bucket]["missing"] += 1
            continue
        price = prices[tier]
        factor = pro_discount if tier == "pro" else 1.0
        amount = (float(inp) * price["price_in"] + float(out) * price["price_out"]) * factor / 1_000_000
        total += amount
        buckets[bucket]["total"] += amount
        buckets[bucket]["known"] += 1
        calls += 1
    return {"modeled_usd_total": total if missing == 0 and calls == len(frame) else None,
            "modeled_usd_by_routing_error": {
                key: {"usd": value["total"] if value["missing"] == 0 else None,
                      "known_calls": value["known"], "missing_calls": value["missing"]}
                for key, value in buckets.items()},
            "calls_with_token_records": calls, "calls_missing_tokens": missing,
            "pro_price_multiplier": pro_discount, "cost_basis": "public_list_price_modeled_not_billed"}


def run(manifest_path: Path, config_path: Path, output: Path) -> dict[str, Any]:
    frame, inputs = load_panel(manifest_path)
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    prices = {t: config["tiers"][t] for t in TIERS}
    sweep = []
    for i in range(101):
        threshold = i / 100
        for two in (False, True):
            s, _ = summarize(frame, threshold, two)
            costs = token_cost(frame, prices, threshold, two)
            sweep.append({**s, **costs})
    sweep_df = pd.DataFrame(sweep)
    # Keep selection objective aligned with prior cascade report. Cost is an
    # explicit tie-breaker only when complete; never substitutes null with 0.
    chosen = {}
    for name, two in (("three_tier", False), ("two_tier", True)):
        candidates = [r for r in sweep if r["policy"] == ("two_tier_flash_pro" if two else "three_tier_local_flash_pro")]
        chosen[name] = max(candidates, key=lambda r: (r["quality_known_correct"],
            -r["over_count"], -r["under_count"], -(r["modeled_usd_total"] if r["modeled_usd_total"] is not None else float("inf")), -r["threshold"]))
    # Results at previously selected in-sample threshold, plus 50% Pro price scenario.
    threshold = 0.43
    reports = []
    detail = []
    for two in (False, True):
        s, d = summarize(frame, threshold, two)
        c = token_cost(frame, prices, threshold, two)
        c50 = token_cost(frame, prices, threshold, two, 0.5)
        reports.append({**s, "modeled_cost": c, "pro_price_minus_50pct": c50})
        detail.extend({**r, "policy": s["policy"], "threshold": threshold} for r in d.to_dict("records"))
    output.mkdir(parents=True, exist_ok=True)
    sweep_df.to_csv(output / "threshold_sweep.csv", index=False)
    pd.DataFrame(detail).to_csv(output / "details.csv", index=False)
    summary = {"task_id": "AP15003", "scope": "PhoBERT val IDs intersect assigned cascade labels only; test not accessed",
               "rows": len(frame), "label_counts": {str(k): int(v) for k, v in frame.label.value_counts().sort_index().items()},
               "source_counts": {str(k): int(v) for k, v in frame.source.value_counts().sort_index().items()},
               "threshold_selection": {k: {"threshold": v["threshold"], "objective": "maximize observed correctness count; tie-break fewer over, fewer under, then modeled cost when complete", "in_sample": True} for k, v in chosen.items()},
               "at_threshold_0_43": reports,
               "pro_price_sensitivity": {"price_basis": "configs/models.yaml public list prices; modeled only, not billed", "discount": 0.5,
                   "best_threshold_with_50pct_pro_price": None if any(r["modeled_cost"]["modeled_usd_total"] is None for r in reports) else "see threshold_sweep.csv",
                   "reason_null": "val records have no per-tier input/output token counts; monetary objective and price-driven threshold shift are not identifiable"},
               "list_prices_per_million_usd": {t: {"input": prices[t]["price_in"], "output": prices[t]["price_out"]} for t in TIERS},
               "limits": ["Under/over are defined only for labels 0-2; label 3 is separate and not called a routing error.",
                          "Skipped cascade tiers are not scored as incorrect; reported quality denominator excludes label 3.",
                          "Cost requires input_tokens_<tier>/output_tokens_<tier> in val records; none are assumed.",
                          "Threshold sweep and selected threshold are in-sample; no test split read."]}
    (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest = {"task_id": "AP15003", "input_files": {str(k): {"path": str(p.relative_to(ROOT)), "sha256": sha(p)} for k, p in inputs.items()},
                "manifest": {"path": str(manifest_path.relative_to(ROOT)), "sha256": sha(manifest_path)},
                "config": {"path": str(config_path.relative_to(ROOT)), "sha256": sha(config_path)},
                "rows": len(frame), "outputs": {p.name: sha(p) for p in output.iterdir() if p.is_file()}}
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    result = run(args.manifest, args.config, args.output)
    print(json.dumps({"rows": result["rows"], "threshold_selection": result["threshold_selection"],
                      "label_counts": result["label_counts"], "output": str(args.output)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
