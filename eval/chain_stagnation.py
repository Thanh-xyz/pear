"""Offline exact-text Solve repetition diagnostics, not a correctness evaluator."""
from __future__ import annotations

import argparse
from collections import defaultdict
from collections.abc import Mapping, Sequence
import hashlib
import json
from pathlib import Path
from typing import Any

from eval.chain_eval import load_chain_records
from eval.chain_retry_trajectories import summarize_chain_retry_trajectories

LIMITATION = (
    "Exact UTF-8 text equality only; no whitespace, Unicode or semantic normalization. "
    "Equal hashes do not establish mathematical correctness or incorrectness. "
    "Verify is not ground truth. No retry policy, stopping rule or chain is changed. "
    "Missing/blank/failed Solve text is unobserved, never a valid repeated solution. "
    "Findings are within one record only; latest matching earlier Solve is reported. "
    "Hashes are fingerprints, not anonymization of guessable text."
)


def _identity(row: Mapping[str, Any]) -> tuple:
    return row["split"], row["config"], row.get("tutor_mode", row.get("mode")) or "", row["id"]


def summarize_chain_stagnation(records: Sequence[Mapping[str, Any]]) -> dict:
    """Validate public records using existing evaluators; never mutate input.

    A finding is one repeated occurrence, not every possible equal pair. Consecutive
    means adjacent Solve slots (Verify normally separates the calls). A return is
    a match to the latest earlier occurrence separated by another Solve slot.
    Malformed structural sequences are retained for coverage, not compared.
    """
    records = list(records)
    structural = summarize_chain_retry_trajectories(records)
    diagnostics = {_identity(row): row for row in structural["trajectories"]}
    trajectories = []
    for record in sorted(records, key=_identity):
        structure = diagnostics[_identity(record)]
        traces = record.get("traces")
        traces = traces if isinstance(traces, list) else []
        observations, findings, seen = [], [], {}
        n_solve = 0
        comparable = structure["terminal"] not in ("missing_trace", "inconsistent_trace")
        for position, trace in enumerate(traces):
            if not isinstance(trace, Mapping) or trace.get("step") != "solve":
                continue
            n_solve += 1
            text = trace.get("text")
            if (not isinstance(text, str) or not text.strip() or trace.get("error") is not None
                    or type(trace.get("attempt")) is not int or trace["attempt"] < 1):
                continue
            observation = {"position": position, "attempt": trace["attempt"],
                           "solve_index": n_solve - 1,
                           "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}
            observations.append(observation)
            if comparable and text in seen:
                earlier = seen[text]
                kind = ("consecutive_repeat" if earlier["solve_index"] == n_solve - 2
                        else "return_to_earlier")
                findings.append({"kind": kind, "text_sha256": observation["text_sha256"],
                                 "previous_position": earlier["position"],
                                 "previous_attempt": earlier["attempt"],
                                 "position": position, "attempt": trace["attempt"]})
            seen[text] = observation
        sufficient = comparable and len(observations) >= 2
        complete = (sufficient and len(observations) == n_solve
                    and structure["trace_coverage_complete"])
        trajectories.append({"id": record["id"], "split": record["split"],
                             "config": record["config"], "mode": structure["mode"],
                             "n_solve_slots": n_solve, "n_observed_solve": len(observations),
                             "n_unobserved_solve": n_solve - len(observations),
                             "structurally_comparable": comparable,
                             "sufficient_observation": sufficient,
                             "complete_observation": complete,
                             "trace_coverage_complete": structure["trace_coverage_complete"],
                             "observations": observations, "findings": findings})
    groups = defaultdict(list)
    for row in trajectories:
        groups[(row["split"], row["config"], row["mode"])].append(row)
    rows = []
    for (split, config, mode), group in groups.items():
        counts = {kind: sum(f["kind"] == kind for row in group for f in row["findings"])
                  for kind in ("consecutive_repeat", "return_to_earlier")}
        rows.append({"split": split, "config": config, "mode": mode,
                     "n_records": len(group),
                     "n_sufficient_observation": sum(r["sufficient_observation"] for r in group),
                     "n_complete_observation": sum(r["complete_observation"] for r in group),
                     "n_trace_coverage_complete": sum(r["trace_coverage_complete"] for r in group),
                     "n_records_with_findings": sum(bool(r["findings"]) for r in group),
                     "n_findings": sum(counts.values()),
                     "n_consecutive_repeat": counts["consecutive_repeat"],
                     "n_return_to_earlier": counts["return_to_earlier"]})
    return {"n_records": len(records), "rows": rows, "trajectories": trajectories,
            "limitation": LIMITATION}


def summarize_chain_stagnation_jsonl(path: str | Path) -> dict:
    return summarize_chain_stagnation(load_chain_records(path))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(summarize_chain_stagnation_jsonl(args.trace), ensure_ascii=False,
                     indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
