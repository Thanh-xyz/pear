"""Run: .venv/bin/python -m examples.router_pair_discordance_offline"""
from __future__ import annotations

import hashlib
import json

from eval.router_pair_discordance import analyze_router_pair


def run_example():
    fixture = [
        {"id": "001", "a": True, "b": True, "label": 0},
        {"id": "002", "a": True, "b": False, "label": 1},
        {"id": "003", "a": False, "b": True, "label": 2},
        {"id": "004", "a": False, "b": False, "label": 3},
        {"id": "005", "a": None, "b": False, "label": 3},
        {"id": "006", "a": True, "b": None, "label": 1},
        {"id": "007", "a": None, "b": None, "label": 3},
    ]
    digest = hashlib.sha256(json.dumps(
        fixture, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    def metadata(alias):
        return dict(alias=alias, operating_point="synthetic-locked-v1", split="val",
                    provenance=dict(kind="synthetic", fixture_sha256=digest,
                                    correctness_definition="declared boolean fixture"))
    result = analyze_router_pair(
        [dict(id=r["id"], correct=r["a"], label=r["label"]) for r in fixture],
        [dict(id=r["id"], correct=r["b"], label=r["label"]) for r in reversed(fixture)],
        metadata_a=metadata("A"), metadata_b=metadata("B"))
    return {**result, "fixture_sha256": digest}


def serializable(result):
    return {key: value.to_dict("records") if key in ("cells", "pairs") else value
            for key, value in result.items()}


if __name__ == "__main__":
    print(json.dumps(serializable(run_example()), indent=2, allow_nan=False))
