"""Audit simultaneous rescue overlap for the ten label-3 AP10102 val IDs.

This is a read-only, offline analysis of already-produced chain checkpoints.
It does not run a chain, grade an answer, or rank configurations.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import summarize_chain_val_panel as adapter


CONFIGS = adapter.CONFIGS
STATUSES = ("correct", "incorrect", "ungraded", "error", "missing")


def _status(record: Mapping[str, Any] | None) -> str:
    if record is None:
        return "missing"
    if record.get("error"):
        return "error"
    if record.get("correct") is True:
        return "correct"
    if record.get("correct") is False:
        return "incorrect"
    return "ungraded"


def _pattern(statuses: Mapping[str, str]) -> str:
    """Stable, human-readable pattern in CONFIGS order."""
    return "|".join(statuses[config] for config in CONFIGS)


def audit(
    checkpoints: Sequence[str | Path],
    *,
    simulated: bool,
    directory: str | Path = adapter.panel.PACKET,
) -> dict[str, Any]:
    info, labels, groups, fingerprints, modes, sources, bound = adapter.load_checkpoints(
        checkpoints, simulated=simulated, directory=directory
    )
    label3_ids = sorted(qid for qid, label in labels.items() if label == 3)
    if len(label3_ids) != 10:
        raise ValueError(f"AP10102: expected 10 label-3 IDs, found {len(label3_ids)}")

    rows: list[dict[str, Any]] = []
    patterns: dict[str, dict[str, Any]] = {}
    for qid in label3_ids:
        statuses = {config: _status(groups[config].get(qid)) for config in CONFIGS}
        correct_configs = [config for config in CONFIGS if statuses[config] == "correct"]
        unknown_configs = [
            config for config in CONFIGS if statuses[config] in {"missing", "error", "ungraded"}
        ]
        confirmed_unique = len(correct_configs) == 1 and not unknown_configs
        unresolved_unique = len(correct_configs) == 1 and bool(unknown_configs)
        row = {
            "id": qid,
            "label": labels[qid],
            "statuses": statuses,
            "pattern": _pattern(statuses),
            "correct_configs": correct_configs,
            "unknown_configs": unknown_configs,
            "rescued_by_any": bool(correct_configs),
            "rescued_by_all": len(correct_configs) == len(CONFIGS),
            "confirmed_unique_rescue": confirmed_unique,
            "unique_rescue_unresolved": unresolved_unique,
        }
        rows.append(row)
        entry = patterns.setdefault(row["pattern"], {"pattern": row["pattern"], "count": 0})
        entry["count"] += 1

    rescue_counts = {
        config: sum(row["statuses"][config] == "correct" for row in rows)
        for config in CONFIGS
    }
    counts = {
        "label3_ids": len(rows),
        "rescued_by_any": sum(row["rescued_by_any"] for row in rows),
        "rescued_by_all": sum(row["rescued_by_all"] for row in rows),
        "confirmed_unique_rescue": sum(row["confirmed_unique_rescue"] for row in rows),
        "unique_rescue_unresolved": sum(row["unique_rescue_unresolved"] for row in rows),
        "rescue_by_config": rescue_counts,
    }
    status_counts = {
        config: {status: sum(row["statuses"][config] == status for row in rows) for status in STATUSES}
        for config in CONFIGS
    }
    return {
        "simulated": simulated,
        "panel": info,
        "configs": list(CONFIGS),
        "checkpoints": sources,
        "definitions": {
            "status": "correct/incorrect require boolean correct; error is an explicit error; "
                       "ungraded is a valid response without a boolean grade; missing has no row",
            "rescued_by_any": "at least one confirmed correct among four configs",
            "rescued_by_all": "all four configs are confirmed correct",
            "confirmed_unique_rescue": "exactly one correct and the other three are explicitly incorrect",
            "unique_rescue_unresolved": "exactly one correct, with at least one missing/error/ungraded other config",
            "pattern_order": list(CONFIGS),
            "scope": "label 3 only; not router accuracy or a deployed router selection result",
        },
        "counts": counts,
        "status_counts": status_counts,
        "patterns": sorted(patterns.values(), key=lambda item: item["pattern"]),
        "rows": rows,
        "provenance": {
            "loader": "scripts.summarize_chain_val_panel.load_checkpoints",
            "checkpoint_checker": "AP10102",
            "simulated": simulated,
            "manifest_fingerprints": fingerprints,
            "sidecar_fingerprints": sorted(bound),
            "tutor_modes": modes,
        },
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", type=Path, default=adapter.panel.PACKET)
    parser.add_argument("--checkpoint", action="append", type=Path, default=[], help="Repeat for shards")
    parser.add_argument("--output", type=Path, required=True, help="New JSON file only")
    kind = parser.add_mutually_exclusive_group(required=True)
    kind.add_argument("--simulated", action="store_true")
    kind.add_argument("--real", action="store_true", help="Caller declares existing non-simulated logs")
    args = parser.parse_args(argv)
    for path in args.checkpoint:
        if args.output.resolve() in (path.resolve(), Path(str(path) + ".manifest.json").resolve()):
            parser.error("Output cannot be a checkpoint or sidecar")
    result = audit(args.checkpoint, simulated=args.simulated, directory=args.panel)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
