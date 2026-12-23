"""AP700 synthetic byte-to-record walkthrough; AP054 owns all audit rules.

No I/O at import, no production examples and no router/client imports.
"""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd

from eval.llm_router_examples import validate_examples


def encode_snapshot(records):
    """Deterministic UTF-8 JSONL, exact strings, LF including final newline."""
    return ("\n".join(json.dumps(r, ensure_ascii=False, sort_keys=True,
                                 separators=(",", ":")) for r in records) + "\n").encode("utf-8")


def audit_snapshot_bytes(payload, examples, metadata):
    """Verify the exact buffer BEFORE decoding/parsing; fail closed on mismatch.

    The supplied digest is only a caller expectation, not a signed authority.
    This function does not turn synthetic data into release attestation.
    """
    actual = sha256(payload).hexdigest()
    verified = actual == metadata.get("sha256")
    result = {"byte_status": "verified" if verified else "digest_mismatch",
              "actual_sha256": actual, "expected_sha256": metadata.get("sha256"),
              "audit": None, "parse_status": "not_parsed"}
    if verified:
        records = [json.loads(line) for line in payload.decode("utf-8").splitlines()]
        result["parse_status"] = "parsed"
        result["audit"] = validate_examples(records, examples, snapshot=metadata)
    return result


def make_cases():
    examples = [{"id": f"synthetic-{i:02d}", "question": f"Synthetic question {i}: x + {i} = 10",
                 "difficulty": difficulty, "reason": "synthetic only"}
                for i, difficulty in enumerate((1, 2, 3, 3, 4, 5))]
    records = [{"id": e["id"], "question": e["question"], "split": "train"} for e in examples]
    # Full fixture includes an unselected validation record: never prefilter train.
    records.append({"id": "synthetic-unselected", "question": "Synthetic extra", "split": "val"})
    cases = []
    for name in ("control", "duplicate_snapshot_id", "val_member", "question_mismatch",
                 "digest_mismatch", "val_and_question"):
        rows, selected = deepcopy(records), deepcopy(examples)
        if name == "duplicate_snapshot_id":
            rows.append({**rows[0], "split": "val"})
        if name in ("val_member", "val_and_question"):
            rows[0]["split"] = "val"
        if name in ("question_mismatch", "val_and_question"):
            selected[0]["question"] += " "  # exact equality, no normalization
        payload = encode_snapshot(rows)
        metadata = {"snapshot_id": f"AP700-synthetic-v1/{name}",
                    "sha256": sha256(payload).hexdigest()}
        if name == "digest_mismatch":
            payload += b"\n"  # valid JSONL whitespace; same logical records, different bytes
        cases.append({"case": name, "payload": payload, "examples": selected,
                      "snapshot": metadata})
    return cases


def build_walkthrough(cases=None):
    cases = make_cases() if cases is None else cases
    results, summaries, findings, examples, difficulty = {}, [], [], [], []
    for case in cases:
        name = case["case"]
        result = audit_snapshot_bytes(case["payload"], case["examples"], case["snapshot"])
        results[name] = result
        audit = result["audit"]
        affected = {f["id"] for f in audit["findings"] if f.get("id") is not None} if audit else set()
        summaries.append({"case": name, "byte_status": result["byte_status"],
                          "parse_status": result["parse_status"],
                          "records_status": audit["status"] if audit else "not_run",
                          "validator_digest_verified": audit["snapshot_digest_verified"] if audit else None,
                          "n_records": audit["n_records"] if audit else None,
                          "n_examples": audit["n_examples"] if audit else None,
                          "n_findings": audit["n_findings"] if audit else None,
                          "n_affected_ids": len(affected) if audit else None,
                          "overall_status": audit["status"] if audit else "BLOCKED",
                          "actual_sha256": result["actual_sha256"],
                          "expected_sha256": result["expected_sha256"]})
        if audit:
            findings.extend({"case": name, **row} for row in audit["findings"])
            examples.extend({"case": name, **row, "review_status": "not_reviewed"} for row in audit["examples"])
            difficulty.extend({"case": name, "band": band, "n_examples": count,
                               "denominator_examples": audit["n_examples"]}
                              for band, count in audit["difficulty_distribution"].items())
    return {"results": results, "summary": pd.DataFrame(summaries),
            "findings": pd.DataFrame(findings), "examples": pd.DataFrame(examples),
            "difficulty": pd.DataFrame(difficulty)}


def records_only_counterexample():
    """Independent demonstration: syntactically valid false digest passes AP054.

    Not a fallback for a byte gate failure; NOT byte-bound provenance.
    """
    case = make_cases()[0]
    records = [json.loads(line) for line in case["payload"].decode("utf-8").splitlines()]
    return validate_examples(records, case["examples"], snapshot={
        **case["snapshot"], "sha256": "0" * 64})


def filter_examples(frame, case="control", example_id=None):
    selected = frame.loc[frame["case"].eq(case)]
    if example_id is not None:
        selected = selected.loc[selected["id"].eq(example_id)]
    return selected.copy(deep=True)


def export_snapshots(directory, cases=None):
    """Write synthetic evidence only, to an explicit caller-owned directory."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    cases = make_cases() if cases is None else cases
    manifest = {"task_id": "AP700", "synthetic_only": True, "seed": None,
                "seed_note": "deterministic fixture; no RNG", "files": {}}
    for case in cases:
        filename = case["case"] + ".jsonl"
        (directory / filename).write_bytes(case["payload"])
        manifest["files"][filename] = {"actual_sha256": sha256(case["payload"]).hexdigest(),
                                      "expected_sha256": case["snapshot"]["sha256"]}
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest
