"""Synthetic metamorphic number-guard checks; no encoder model or network.

Run: .venv/bin/python -m examples.cache_number_guard_offline --output-dir <dir>
The cache has no persistence API: round-trip means JSON fixture reload followed
by put/get on a fresh, real in-memory SemanticCache, not cache snapshot loading.
"""
from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from src.cache import SemanticCache, extract_number_signature, normalize_math_text


BASES = (
    ("integer", "Tính 12 + 35", "Tính 12 + 36", ("12", "35")),
    ("decimal", "Tính 12,5 + 3.25", "Tính 12,5 + 3.26", ("12.5", "3.25")),
    ("fraction", "Tính 1/2 + 3/4", "Tính 1/2 + 3/5", ("1", "2", "3", "4")),
    ("negative", "Tính -12 + (-3)", "Tính -12 + (-4)", ("-12", "-3")),
    ("latex", r"Tính $\frac{1}{2} + \sqrt{9} = x^{3}$", r"Tính $\frac{1}{2} + \sqrt{8} = x^{3}$", ("1", "2", "9", "3")),
)


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def fixture_cases() -> list[dict]:
    """Handwritten numeric edits; only whitespace between tokens is changed."""
    rows = []
    for name, before, changed, signature in BASES:
        transforms = (
            ("whitespace", " \t" + before.replace(" ", "\t\n  ") + "\n", True, True, "identical", "exact"),
            ("case", before.upper(), True, True, "identical", "exact"),
            ("case_whitespace", "\n" + before.upper().replace(" ", "  \t") + " ", True, True, "identical", "exact"),
            ("same_numbers_semantic", "Hãy giải: " + before, True, True, "near", "semantic"),
            ("one_number_identical_vector", changed, True, False, "identical", None),
            ("one_number_near_vector", changed, True, False, "near", None),
            ("guard_off_risk_demo", changed, False, True, "identical", "semantic"),
        )
        for transform, after, guard, hit, vector, match in transforms:
            rows.append(dict(id=f"{name}:{transform}", family=name, transformation=transform,
                             before=before, after=after, guard=guard, expected_hit=hit,
                             vector=vector, expected_match=match, base_signature=list(signature)))
    rows.append(dict(id="decimal:comma_to_dot", family="decimal", transformation="comma_to_dot",
                     before=BASES[1][1], after="Tính 12.5 + 3.25", guard=True, expected_hit=True,
                     vector="near", expected_match="semantic", base_signature=["12.5", "3.25"]))
    return rows


def fixed_encoder(_text: str) -> np.ndarray:
    """Intentionally identical vectors, not semantic representations."""
    return np.array([1.0, 0.0, 0.0], dtype=np.float64)


def run_matrix(output_dir: str | Path | None = None) -> pd.DataFrame:
    cases = fixture_cases()
    fixture_text = _json(cases)
    fixture_hash = sha256(fixture_text.encode("utf-8")).hexdigest()
    # No production cache/data paths. Exercise an actual UTF-8 file round-trip.
    with TemporaryDirectory(prefix="cache-number-guard-") as tmp:
        fixture_path = Path(tmp) / "fixtures.json"
        fixture_path.write_text(fixture_text, encoding="utf-8")
        loaded = json.loads(fixture_path.read_text(encoding="utf-8"))
        records = []
        for case in loaded:
            cache = SemanticCache(threshold=0.95, require_same_numbers=case["guard"], encoder=fixed_encoder)
            answer = "synthetic-stored-answer:" + case["id"]
            cache.put(case["before"], answer, tier="local", metadata={"fixture_id": case["id"]})
            # Base insertion/retrieval checks the real cache put/get round-trip.
            original = cache.get(case["before"])
            assert original.hit and original.entry is not None and original.entry.answer == answer
            vector = fixed_encoder("") if case["vector"] == "identical" else np.array([1.0, 0.01, 0.0])
            result = cache.get(case["after"], embedding=vector)
            before_sig = extract_number_signature(case["before"])
            after_sig = extract_number_signature(case["after"])
            records.append({**case, "before_signature": before_sig, "after_signature": after_sig,
                            "normalized_before": normalize_math_text(case["before"]),
                            "normalized_after": normalize_math_text(case["after"]),
                            "observed_hit": result.hit, "observed_match": result.match_type,
                            "similarity": result.similarity,
                            "rejected_number_mismatch": result.rejected_number_mismatch,
                            "rejection_reason": "number_signature_mismatch" if result.rejected_number_mismatch else None,
                            "returned_answer": result.entry.answer if result.entry else None,
                            "risk_demo": not case["guard"], "fixture_sha256": fixture_hash})
    table = pd.DataFrame.from_records(records)
    if output_dir is not None:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / "fixtures.json").write_text(fixture_text + "\n", encoding="utf-8")
        table.to_json(out / "results.json", orient="records", force_ascii=False, indent=2)
        table.to_csv(out / "results.csv", index=False)
        manifest = {"fixture_sha256": fixture_hash, "fixture_hash_rule": "UTF-8 canonical JSON, excluding final newline",
                    "rows": len(table), "encoder": "fixed synthetic numpy vectors", "threshold": 0.95,
                    "threshold_calibrated": False, "real_paraphrases_evaluated": 0,
                    "provider_usage": None, "provider_cost": None,
                    "files": {name: sha256((out / name).read_bytes()).hexdigest()
                              for name in ("fixtures.json", "results.json", "results.csv")}}
        (out / "manifest.json").write_text(_json(manifest) + "\n", encoding="utf-8")
    return table


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    frame = run_matrix(args.output_dir)
    print(frame[["id", "before_signature", "after_signature", "expected_hit", "observed_hit", "rejection_reason"]].to_string(index=False))
