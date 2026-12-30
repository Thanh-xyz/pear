"""Bootstrap frozen cache outcomes from a confirmed train packet offline.

This is the AP10103 -> ``bootstrap_cache_groups`` adapter.  It consumes the
trusted/unreviewed packet, its separately reviewed copy, and the embedding
sidecar produced by ``prepare_reviewed_cache_embeddings``.  A caller supplies
one finite theta; this command never sweeps or selects a threshold.

When a sibling sidecar manifest is present, its encoder identity and byte
hashes are checked without loading an encoder or making a model/API call.  A
plain AP10103 ``embeddings.json`` remains accepted because AP10103 validates
the sidecar itself; the encoder identity is then recorded as ``unknown``.
Outputs are ``outcomes.json``, ``bootstrap.json`` and a hash-bound
``manifest.json`` in a new directory.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import math
from numbers import Real
from pathlib import Path
import sys
from typing import Any, Mapping

import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.cache_eval import (  # noqa: E402
    _reject_json_constant,
    _unique_json_object,
    evaluate_cache_thresholds,
)
from eval.cache_group_uncertainty import bootstrap_cache_groups  # noqa: E402
from eval.cache_pair_review import to_cache_eval_pairs, validate_pair_reviews  # noqa: E402
from src.cache import SemanticCache, normalize_math_text  # noqa: E402


def _read_json(path: Path) -> tuple[Any, str]:
    raw = path.read_bytes()
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_json_object,
                       parse_constant=_reject_json_constant)
    return value, sha256(raw).hexdigest()


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       indent=2, allow_nan=False) + "\n").encode("utf-8")


def _nonempty_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a nonempty string")
    return value


def _valid_theta(value: Any) -> bool:
    return (not isinstance(value, (bool, np.bool_)) and isinstance(value, Real)
            and math.isfinite(float(value)) and 0 <= value <= 1)


def _sidecar_paths(embeddings: Path, manifest: Path | None) -> tuple[Path, Path]:
    if embeddings.is_dir():
        sidecar = embeddings / "embeddings.json"
        default_manifest = embeddings / "manifest.json"
    else:
        sidecar = embeddings
        default_manifest = embeddings.with_name("manifest.json")
    return sidecar, manifest or default_manifest


def _validate_sidecar_manifest(
    manifest: Any,
    *,
    manifest_hash: str,
    sidecar_hash: str,
    reference_hash: str,
    reviewed_hash: str,
    pair_count: int,
) -> dict[str, Any]:
    if not isinstance(manifest, dict):
        raise ValueError("embedding manifest must be a JSON object")
    if manifest.get("schema_version") != 1 or manifest.get("split") != "train":
        raise ValueError("embedding manifest must be schema_version=1 and split=train")
    for field in ("encoder_id", "encoder_revision"):
        _nonempty_string(manifest.get(field), f"manifest.{field}")
    for field, expected in (
        ("embeddings_sha256", sidecar_hash),
        ("reference_sha256", reference_hash),
        ("reviewed_sha256", reviewed_hash),
    ):
        if manifest.get(field) != expected:
            raise ValueError(f"embedding manifest {field} mismatch")
    if manifest.get("pair_count") != pair_count:
        raise ValueError("embedding manifest pair_count mismatch")
    # Keep the hash in the returned provenance even though it is not part of
    # the AP10103 manifest itself.
    return {"sha256": manifest_hash, **manifest}


def _group_ids(reference: Mapping[str, Any], reviewed: Mapping[str, Any]) -> dict[str, str]:
    """Extract explicit group IDs and reject ambiguous base provenance."""
    ref_cases = reference["cases"]
    edited = {case["pair_id"]: case for case in reviewed["cases"]}
    groups: dict[str, str] = {}
    for ref_case in ref_cases:
        case = edited[ref_case["pair_id"]]
        provenance = case.get("provenance")
        if not isinstance(provenance, dict):
            raise ValueError(f"missing provenance for {case['pair_id']}")
        group_id = provenance.get("group_id")
        _nonempty_string(group_id, f"provenance.group_id for {case['pair_id']}")
        base_id = case["base_id"]
        previous = groups.get(base_id)
        if previous is not None and previous != group_id:
            raise ValueError(f"ambiguous group_id for base_id {base_id}")
        groups[base_id] = group_id
    return groups


def _ordered_pairs(reference: Mapping[str, Any], reviewed: Mapping[str, Any], sidecar: Mapping[str, Any]):
    reviewed_pairs = to_cache_eval_pairs(reference, reviewed, sidecar)
    by_id = {case["pair_id"]: pair for case, pair in zip(reviewed["cases"], reviewed_pairs, strict=True)}
    return [by_id[case["pair_id"]] for case in reference["cases"]]


def _outcomes(reference: Mapping[str, Any], reviewed: Mapping[str, Any], pairs, *, theta: float,
              require_same_numbers: bool) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    groups = _group_ids(reference, reviewed)
    cache = SemanticCache(threshold=theta, require_same_numbers=require_same_numbers)
    seen_bases: set[str] = set()
    for pair in pairs:
        key = normalize_math_text(pair.base_question)
        if key not in seen_bases:
            # AP10103 sidecars contain embeddings, not answers.  The evaluator
            # intentionally uses this fixed placeholder and never infers a
            # mathematical answer from the question.
            cache.put(pair.base_question, "cached_answer", "local", embedding=pair.base_embedding)
            seen_bases.add(key)

    outcomes: list[dict[str, Any]] = []
    for case, pair in zip(reference["cases"], pairs, strict=True):
        result = cache.get(pair.query_question, embedding=pair.query_embedding)
        target = normalize_math_text(pair.base_question)
        entry_correct = bool(
            pair.is_paraphrase and result.hit and result.entry is not None
            and result.entry.normalized == target
        ) if result.hit else None
        outcomes.append({
            "id": case["pair_id"],
            "base_id": case["base_id"],
            "group_id": groups[case["base_id"]],
            "source": case["source"],
            "split": case["split"],
            "content_hash": case["content_hash"],
            "theta": float(theta),
            "hit": bool(result.hit),
            "is_paraphrase": bool(pair.is_paraphrase),
            "entry_correct": entry_correct,
            "match_type": result.match_type,
            "similarity": result.similarity,
            "rejected_number_mismatch": bool(result.rejected_number_mismatch),
        })

    evaluated = evaluate_cache_thresholds(
        pairs, thresholds=(theta,), require_same_numbers_options=(require_same_numbers,)
    )[0]
    actual = {
        "total_queries": len(outcomes),
        "evaluated_hits": sum(row["hit"] for row in outcomes),
        "correct_entry_hits": sum(row["entry_correct"] is True for row in outcomes),
        "false_hits": sum(row["hit"] and not row["is_paraphrase"] for row in outcomes),
        "wrong_entry_hits": sum(
            row["hit"] and row["is_paraphrase"] and not row["entry_correct"] for row in outcomes
        ),
    }
    expected = {key: evaluated[key] for key in actual}
    if actual != expected:
        raise ValueError(f"Outcome/evaluator count mismatch: actual={actual}, evaluator={expected}")
    return outcomes, evaluated


def run(
    reference: Path,
    reviewed: Path,
    embeddings: Path,
    theta: float,
    n_bootstrap: int = 2000,
    seed: int = 42,
    output_dir: Path | None = None,
    *,
    embedding_manifest: Path | None = None,
    require_same_numbers: bool = True,
) -> dict[str, Any]:
    if not _valid_theta(theta):
        raise ValueError("theta must be finite in [0, 1], not bool")
    if type(require_same_numbers) is not bool:
        raise ValueError("require_same_numbers must be a bool")
    if output_dir is None:
        raise ValueError("output_dir is required")

    reference_obj, reference_hash = _read_json(Path(reference))
    reviewed_obj, reviewed_hash = _read_json(Path(reviewed))
    validate_pair_reviews(reference_obj, reviewed_obj)
    if any(case["split"] != "train" for case in reference_obj["cases"]):
        raise ValueError("Only train pairs are allowed")
    if any(case["review_status"] != "not_reviewed" for case in reference_obj["cases"]):
        raise ValueError("Expected an unreviewed reference packet")
    if any(case["split"] != "train" or case["review_status"] != "confirmed"
           for case in reviewed_obj["cases"]):
        raise ValueError("All pairs must be confirmed and train-only")

    sidecar_path, manifest_path = _sidecar_paths(Path(embeddings), embedding_manifest)
    sidecar_obj, sidecar_hash = _read_json(sidecar_path)
    if not isinstance(sidecar_obj, dict) or not all(isinstance(value, dict) for value in sidecar_obj.values()):
        raise ValueError("embedding sidecar must map pair_id to objects")
    if manifest_path.is_file():
        sidecar_manifest, sidecar_manifest_hash = _read_json(manifest_path)
        encoder_manifest = _validate_sidecar_manifest(
            sidecar_manifest, manifest_hash=sidecar_manifest_hash, sidecar_hash=sidecar_hash,
            reference_hash=reference_hash, reviewed_hash=reviewed_hash,
            pair_count=len(reference_obj["cases"]),
        )
    else:
        # AP10103's CLI contract predates the encoder manifest emitted by the
        # later sidecar preparation step.  Do not invent an encoder identity;
        # the fixed sidecar is accepted and the missing identity remains
        # explicit in the output for the coordinator.
        sidecar_manifest_hash = None
        encoder_manifest = {
            "encoder_id": "unknown", "encoder_revision": "unknown",
            "manifest_present": False,
        }
    pairs = _ordered_pairs(reference_obj, reviewed_obj, sidecar_obj)
    outcomes, evaluated = _outcomes(
        reference_obj, reviewed_obj, pairs, theta=float(theta),
        require_same_numbers=require_same_numbers,
    )
    bootstrap = bootstrap_cache_groups(
        outcomes, theta=float(theta), n_bootstrap=n_bootstrap, seed=seed
    )
    for metric in bootstrap["metrics"].values():
        metric["n_undefined_replicates"] = n_bootstrap - metric["n_valid_replicates"]
    bootstrap["evaluation_crosscheck"] = {
        "matched": True,
        "counts": {key: evaluated[key] for key in (
            "total_queries", "evaluated_hits", "correct_entry_hits", "false_hits", "wrong_entry_hits"
        )},
    }

    outcome_bytes = _json_bytes(outcomes)
    bootstrap_bytes = _json_bytes(bootstrap)
    manifest = {
        "schema_version": 1,
        "task_id": "AP10204",
        "mode": "offline_reviewed_cache_group_bootstrap",
        "split": "train",
        "theta": float(theta),
        "seed": seed,
        "n_bootstrap": n_bootstrap,
        "n_groups": bootstrap["n_groups"],
        "n_pairs": bootstrap["n_pairs"],
        "cache_policy": {"require_same_numbers": require_same_numbers,
                         "base_answer": "cached_answer", "tier": "local"},
        "encoder_id": encoder_manifest["encoder_id"],
        "encoder_revision": encoder_manifest["encoder_revision"],
        "reference_sha256": reference_hash,
        "reviewed_sha256": reviewed_hash,
        "embeddings_sha256": sidecar_hash,
        "embedding_manifest_sha256": sidecar_manifest_hash,
        "outcomes_sha256": sha256(outcome_bytes).hexdigest(),
        "bootstrap_sha256": sha256(bootstrap_bytes).hexdigest(),
        "outcomes": "outcomes.json",
        "bootstrap": "bootstrap.json",
        "replicate_accounting": {
            key: {
                "valid": value["n_valid_replicates"],
                "undefined": value["n_undefined_replicates"],
            }
            for key, value in bootstrap["metrics"].items()
        },
    }
    manifest_bytes = _json_bytes(manifest)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=False)
    for name, data in (("outcomes.json", outcome_bytes), ("bootstrap.json", bootstrap_bytes),
                       ("manifest.json", manifest_bytes)):
        with (output / name).open("xb") as stream:
            stream.write(data)
    return manifest


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "reviewed", "embeddings", "output-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--embedding-manifest", type=Path)
    parser.add_argument("--theta", type=float, required=True)
    parser.add_argument("--n-bootstrap", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--allow-number-mismatch", action="store_false", dest="require_same_numbers",
                        help="Use the fixed cache policy without the numeric-signature guard")
    args = parser.parse_args(argv)
    try:
        manifest = run(**vars(args))
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(manifest, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
