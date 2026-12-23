"""Synthetic validation-only cache selection; persisted lock precedes holdout replay."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd

from eval.cache_eval import evaluate_cache_thresholds

GRID = (0.90, 0.95, 0.99)
GUARDS = (True, False)
POLICY = {
    "grid": list(GRID), "guards": list(GUARDS),
    "max_false_hits": 0, "max_wrong_entry_hits": 0,
    "tie_break": "max correct_entry_hits, prefer number guard, min theta",
}
ARTIFACT = Path("data/processed/autopilot/20261222-sol2/artifacts/AP128")


def digest(value):
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False,
        ensure_ascii=False,
    ).encode("utf-8")).hexdigest()


def build_fixture():
    """Hand-authored vectors, not encoder measurements or real data splits."""
    def fixture(split, numbers, operation, wrong_similarity):
        a, b, c, d = numbers
        bases = [f"{operation} {a} và {b}", f"So sánh {a} và {b}",
                 f"{operation} {c} và {d}"]
        def vector(axis, similarity):
            result = [0.0] * 4
            result[axis] = similarity
            result[3] = (1 - similarity ** 2) ** 0.5
            return result
        specs = [
            (0, f"Hãy {operation.lower()} {a} với {b}", True, vector(0, .96)),
            (2, f"Hãy {operation.lower()} {c} với {d}", True, vector(2, .999)),
            (0, f"Một cách viết khác: {operation} {a}, {b}", True,
             vector(1, wrong_similarity)),
            (0, f"{operation} {a + 1} và {b}", False, vector(0, 1.0)),
            (2, "Mô tả đường cong", False, vector(3, 1.0)),
            (1, "Định nghĩa hình học", False, vector(3, 1.0)),
        ]
        rows = []
        for i, (base, question, label, query_vector) in enumerate(specs):
            rows.append({
                "id": f"synthetic-{split}-{i}", "group_id": f"{split}-problem-{base}",
                "split": split, "source": "synthetic",
                "pair": {"base_question": bases[base], "query_question": question,
                         "is_paraphrase": label, "base_embedding": vector(base, 1.0),
                         "query_embedding": query_vector,
                         "base_answer": f"synthetic-answer-{split}-{base}", "tier": "local"},
            })
        return rows
    return (fixture("val", (12, 35, 41, 62), "Tính tổng", .93),
            fixture("holdout", (7, 9, 21, 24), "Tính tích", .98))


def validate(rows, split):
    if not rows:
        raise ValueError("empty synthetic fixture")
    seen = set()
    for row in rows:
        if row["source"] != "synthetic" or row["split"] != split:
            raise ValueError("expected synthetic split " + split)
        for field in ("id", "group_id"):
            if not isinstance(row[field], str) or not row[field].strip():
                raise ValueError("invalid " + field)
        if row["id"] in seen:
            raise ValueError("duplicate id")
        seen.add(row["id"])
    return deepcopy(sorted(rows, key=lambda row: row["id"]))


def manifest(rows):
    return [{"id": r["id"], "group_id": r["group_id"],
             "content_sha256": digest(r["pair"])} for r in rows]


def select_on_val(validation):
    """No holdout input. Latency and legacy precision NEVER rank candidates."""
    rows = validate(validation, "val")
    metrics = evaluate_cache_thresholds(
        [r["pair"] for r in rows], thresholds=GRID, require_same_numbers_options=GUARDS)
    feasible = [r for r in metrics if r["false_hits"] <= POLICY["max_false_hits"]
                and r["wrong_entry_hits"] <= POLICY["max_wrong_entry_hits"]]
    best = min(feasible, key=lambda r: (-r["correct_entry_hits"],
               not r["require_same_numbers"], r["theta"])) if feasible else None
    # Exclude wall-clock timings from lock identity; preserve them in the sweep.
    body = {"kind": "synthetic_cache_validation_lock_v1", "policy": deepcopy(POLICY),
            "validation_sha256": digest(rows), "validation_fixture": rows,
            "validation_manifest": manifest(rows),
            "status": "selected" if best is not None else "no_feasible_configuration",
            "selected": ({k: best[k] for k in ("theta", "require_same_numbers")}
                         if best is not None else None)}
    return {**body, "lock_sha256": digest(body)}, metrics


def replay_locked(lock, holdout):
    body = {k: v for k, v in lock.items() if k != "lock_sha256"}
    if digest(body) != lock["lock_sha256"] or lock["policy"] != POLICY:
        raise ValueError("lock integrity/policy mismatch")
    validation = validate(lock["validation_fixture"], "val")
    if (digest(validation) != lock["validation_sha256"]
            or manifest(validation) != lock["validation_manifest"]):
        raise ValueError("validation hash/manifest mismatch")
    rows = validate(holdout, "holdout")
    for field in ("id", "group_id"):
        if {r[field] for r in rows} & {r[field] for r in validation}:
            raise ValueError("validation/holdout overlap: " + field)
    if {digest(r["pair"]) for r in rows} & {digest(r["pair"]) for r in validation}:
        raise ValueError("validation/holdout content overlap")
    chosen = lock["selected"]
    if chosen is None:
        if lock["status"] != "no_feasible_configuration":
            raise ValueError("inconsistent selection status")
        metrics = []  # Fail closed: do not search holdout for a fallback.
    else:
        if (lock["status"] != "selected" or chosen["theta"] not in GRID
                or type(chosen["require_same_numbers"]) is not bool):
            raise ValueError("invalid locked selection")
        metrics = evaluate_cache_thresholds(
            [r["pair"] for r in rows], thresholds=(chosen["theta"],),
            require_same_numbers_options=(chosen["require_same_numbers"],))
    return {"lock_sha256": lock["lock_sha256"], "selected": deepcopy(chosen),
            "status": "replayed" if chosen is not None else "skipped_no_feasible_configuration",
            "holdout_sha256": digest(rows), "holdout_manifest": manifest(rows),
            "holdout_fixture": rows, "metrics": metrics}


def run_example(output_dir=ARTIFACT):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    validation, holdout = build_fixture()
    lock, sweep = select_on_val(validation)
    lock_path = output_dir / "lock.json"
    # Exclusive creation prevents accidental replacement after seeing holdout.
    with lock_path.open("x", encoding="utf-8") as stream:
        json.dump(lock, stream, ensure_ascii=False, indent=2, allow_nan=False)
    persisted = json.loads(lock_path.read_text(encoding="utf-8"))
    replay = replay_locked(persisted, holdout)
    result = {"scope": "synthetic_only_not_deployment_or_real_test", "lock": persisted,
              "validation_sweep": sweep, "holdout_replay": replay,
              "latency_scope": "single-pass local cache lookup only; no encoder/model/end-to-end"}
    (output_dir / "results.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    pd.DataFrame(sweep).to_csv(output_dir / "validation_sweep.csv", index=False)
    pd.DataFrame(replay["metrics"]).to_csv(output_dir / "holdout_replay.csv", index=False)
    return result


if __name__ == "__main__":
    print(json.dumps(run_example(), ensure_ascii=False, indent=2, allow_nan=False))
