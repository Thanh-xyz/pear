"""AP296: deterministic fixture-only crossover; no Tutor quality inference."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from copy import deepcopy
import json
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from eval.chain_eval import RUBRIC_CRITERIA
from eval.tutor_blind_review import (
    build_blind_review, import_blind_ratings, validate_blind_mapping,
)
from eval.tutor_review_packet import _hash, _json, build_tutor_review_packet

SEED = 296
ARMS = ("content_invariant", "early_bonus")
POLICY = {"content_score": "2 for id 001, 3 for id 002",
          "early_bonus": 1, "early_definition": "position <= N/2",
          "difference": "late minus early; also schedule B minus schedule A"}


@contextmanager
def offline_only():
    """Fail closed for socket creation, address resolution and connections."""
    def denied(*args, **kwargs):
        raise RuntimeError("AP296 network disabled")
    with patch("socket.socket", denied), patch("socket.create_connection", denied), \
            patch("socket.getaddrinfo", denied):
        yield


def build_fixture() -> dict:
    return build_tutor_review_packet([
        {"config": config, "id": identity, "mode": mode,
         "question": f"Synthetic question {identity}; not a real evaluation.",
         "response": f"Synthetic response {identity} {mode}; fixture only."}
        for config in ("synthetic-A", "synthetic-B")
        for identity in ("001", "002") for mode in ("hint", "full")
    ], rubric_version="week05-v1")


def build_crossover(packet: dict, *, seed: int = SEED) -> dict:
    """Reuse opaque IDs and unchanged public sheet schema in both orders."""
    sheet, mapping = build_blind_review(packet, seed=seed)
    if not sheet or len(sheet) % 2:
        raise ValueError("Crossover requires nonempty even item count")
    orders = {"A": sheet, "B": deepcopy(sheet[::-1])}
    return {"mapping": mapping, "schedules": orders,
            "schedule_hashes": {k: _hash(v) for k, v in orders.items()},
            "packet_hash": packet["packet_hash"], "policy": deepcopy(POLICY)}


def validate_crossover(packet: dict, crossover: dict, reference_mapping: dict) -> None:
    validate_blind_mapping(packet, crossover["mapping"], reference=reference_mapping)
    expected = build_crossover(packet, seed=reference_mapping["seed"])
    if _json(crossover) != _json(expected):
        raise ValueError("Crossover schedule/hash/policy differs from pinned export")


def fixture_returns(packet: dict, crossover: dict, arm: str) -> dict:
    """Policy is fixed before generating ratings; no human/judge role assertions."""
    if arm not in ARMS:
        raise ValueError("Unknown fixture arm")
    validate_crossover(packet, crossover, crossover["mapping"])
    bindings = {r["review_id"]: r for r in crossover["mapping"]["entries"]}
    returned = deepcopy(crossover["schedules"])
    for rows in returned.values():
        for position, row in enumerate(rows, 1):
            identity = bindings[row["review_id"]]["id"]
            if identity not in {"001", "002"}:
                raise ValueError("Fixture policy only supports declared synthetic IDs")
            score = 2 if identity == "001" else 3
            score += int(arm == "early_bonus" and position <= len(rows) // 2)
            row.update(scores=dict.fromkeys(RUBRIC_CRITERIA, score),
                       reviewer_kind="fixture", reviewer="AP296-synthetic-only",
                       review_status="reviewed")
    return returned


def paired_analysis(packet: dict, crossover: dict, returned: dict, *,
                    reference_mapping: dict) -> dict:
    """Import by review_id, then pair config/id/mode/hash, never returned order."""
    validate_crossover(packet, crossover, reference_mapping)
    if set(returned) != {"A", "B"}:
        raise ValueError("Both and only schedules A/B required")
    identity_fields = ("config", "id", "mode", "payload_hash")
    indexed = {}
    for schedule in ("A", "B"):
        ratings = import_blind_ratings(
            packet, crossover["mapping"], returned[schedule],
            reviewer_kind="fixture", reference_mapping=reference_mapping)
        indexed[schedule] = {tuple(r[k] for k in identity_fields): r for r in ratings}
    positions = {name: {r["review_id"]: i for i, r in enumerate(rows, 1)}
                 for name, rows in crossover["schedules"].items()}
    cells = []
    for binding in crossover["mapping"]["entries"]:
        identity = tuple(binding[k] for k in identity_fields)
        rid = binding["review_id"]
        pa, pb = positions["A"][rid], positions["B"][rid]
        for criterion in RUBRIC_CRITERIA:
            a = indexed["A"][identity]["scores"][criterion]
            b = indexed["B"][identity]["scores"][criterion]
            cells.append({**dict(zip(identity_fields, identity)), "review_id": rid,
                          "position_a": pa, "position_b": pb, "criterion": criterion,
                          "score_a": a, "score_b": b,
                          "signed_b_minus_a": b - a,
                          "signed_late_minus_early": b - a if pb > pa else a - b})
    frame = pd.DataFrame(cells)
    summaries = []
    dimensions = ("position_a", "config", "mode", "criterion")
    for keys in ((), ("position_a",), ("config",), ("mode",), ("criterion",),
                 ("config", "mode", "criterion"), dimensions):
        groups = frame.groupby(list(keys), sort=True) if keys else [((), frame)]
        for values, group in groups:
            values = values if isinstance(values, tuple) else (values,)
            labels = dict.fromkeys(dimensions, "all")
            labels.update(zip(keys, values))
            if labels["position_a"] != "all":
                labels["position_a"] = int(labels["position_a"])
            summaries.append({**labels, "n_expected_pairs": len(group),
                              "n_pairs": len(group),
                              "n_identities": len(group[list(identity_fields)].drop_duplicates()),
                              "signed_b_minus_a": float(group.signed_b_minus_a.mean()),
                              "signed_late_minus_early": float(group.signed_late_minus_early.mean())})
    return {"cells": cells, "summaries": summaries,
            "denominator_unit": "paired identity x criterion; not independent observations"}


def run_example(output_dir: Path | None = None) -> dict:
    with offline_only():
        packet = build_fixture()
        crossover = build_crossover(packet)
        reference = deepcopy(crossover["mapping"])
        arms = {arm: paired_analysis(packet, crossover, fixture_returns(packet, crossover, arm),
                                     reference_mapping=reference) for arm in ARMS}
        result = {"synthetic_only": True, "reviewer_kind": "fixture",
                  "packet": packet, "crossover": crossover, "arms": arms,
                  "policy_hash": _hash(POLICY), "human_judge_agreement": None,
                  "live_calls": 0, "human_reviews": 0,
                  "usage": None, "cost": None}
        result["result_hash"] = _hash(result)
        if output_dir is not None:
            # Public sheets never contain the private mapping or config identities.
            public, private = output_dir / "reviewer", output_dir / "private"
            public.mkdir(parents=True, exist_ok=True)
            private.mkdir(parents=True, exist_ok=True)
            for name, rows in crossover["schedules"].items():
                with (public / f"schedule_{name}.json").open("x", encoding="utf-8") as stream:
                    stream.write(_json(rows) + "\n")
            with (private / "result.json").open("x", encoding="utf-8") as stream:
                stream.write(_json(result) + "\n")
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    print(json.dumps(run_example(parser.parse_args().output_dir), ensure_ascii=False,
                     allow_nan=False, sort_keys=True))
