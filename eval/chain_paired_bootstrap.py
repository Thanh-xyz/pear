"""Offline chain identity pairing with separate whole-group CIs per split/mode."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from eval.benchmark_paired import compare_paired_benchmarks
from eval.chain_comparison import compare_chain_logs


def _manifest_index(manifest):
    if manifest is None or isinstance(manifest, (str, bytes, Mapping)):
        raise ValueError("group_manifest must be explicit rows of split, id, group")
    indexed = {}
    for row in manifest:
        if not isinstance(row, Mapping):
            raise ValueError("group manifest rows must be mappings")
        for field in ("split", "id", "group"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError(f"manifest {field} must be a nonempty string")
        key = (row["split"], row["id"])
        if key in indexed:
            raise ValueError(f"duplicate or conflicting group manifest identity: {key!r}")
        indexed[key] = row["group"]
    return indexed


def compare_chain_paired_bootstrap(
    records: Sequence[Mapping[str, Any]], *, left_config: str, right_config: str,
    group_manifest: Sequence[Mapping[str, Any]], n_bootstrap: int = 1000,
    seed: int = 42,
) -> dict[str, Any]:
    """Validate all logs, then compare distinct configs within each split/mode.

    Manifest keys are (split, verbatim id), deliberately independent of config
    and mode. Every input identity, including unselected configs/unmatched IDs,
    requires an explicit group. Extra manifest identities are allowed, but all
    rows are validated. No group is inferred or split into independent IDs.
    """
    records = list(records)
    # Public comparison validates all records and cross-config label conflicts.
    compare_chain_logs(records, left_config=left_config, right_config=right_config)
    groups = _manifest_index(group_manifest)
    for row in records:
        if (row["split"], row["id"]) not in groups:
            raise ValueError(f"missing group manifest identity: {(row['split'], row['id'])!r}")
    # Validate options through the public bootstrap even for empty input.
    compare_paired_benchmarks([], [], n_bootstrap=n_bootstrap, seed=seed)
    strata = {}
    for row in records:
        if row["config"] in (left_config, right_config):
            key = (row["split"], row.get("tutor_mode", row.get("mode")))
            strata.setdefault(key, []).append(row)
    results = []
    for split, mode in sorted(strata, key=lambda k: (k[0], k[1] or "")):
        rows = strata[(split, mode)]
        comparison = compare_chain_logs(rows, left_config=left_config, right_config=right_config)
        sides = {left_config: [], right_config: []}
        for row in rows:
            sides[row["config"]].append({
                "id": row["id"], "group": groups[(split, row["id"])],
                "correct": row.get("correct"), "error": row.get("error"),
                "cost_usd": row.get("cost_usd"),
            })
        bootstrap = compare_paired_benchmarks(
            sides[left_config], sides[right_config], n_bootstrap=n_bootstrap, seed=seed,
        )
        results.append({"split": split, "mode": mode,
                        "comparison": comparison, "bootstrap": bootstrap})
    return {
        "left_config": left_config, "right_config": right_config,
        "n_input": len(records), "n_strata": len(results), "rows": results,
        "seed": seed, "n_bootstrap": n_bootstrap,
        "definitions": {
            "identity": "(split, verbatim id, tutor_mode/mode); null mode is not full",
            "delta": "right - left; no pooling across splits or modes",
            "manifest": "explicit (split, id) -> group for every input identity; no inference",
            "accuracy": "metric-complete paired boolean grades; errors/unknown are missing",
            "cost": "metric-complete paired USD per ID; measured error/unknown spend retained",
            "resampling": "existing ID-weighted whole-group percentile bootstrap, per metric/stratum",
            "scope": "CI describes input logs only, not proof a chain is better; no latency CI",
        },
    }
