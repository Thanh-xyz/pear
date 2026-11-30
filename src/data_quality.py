"""Offline, hash-bound decisions and conservative grouped dataset preparation.

``prepare_dataset`` returns DataFrames named staging, findings, corrections,
quarantine, excluded, duplicates, groups, not_selected and dataset, plus summary.
Staging retains every source row. Eligible means structurally usable, not that a
question/gold has been certified mathematically. No routing labels are created.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import ctypes
import errno
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import shutil
import tempfile
import unicodedata

import pandas as pd

from src.data_adapters import FIGURE, HASH_FIELDS, VNH_CHOICE, canonical_value, content_hash, has_nonunique_gold_choice, validate_number_gold
from src.data_sources import ROOT

QUALITY_VERSION = "snapshot-quality-v3"
GROUP_VERSION = "nfc-case-sensitive-stem-option-values-v2"
SPLITS = ("train", "val", "test")
STATUSES = {"eligible", "quarantine", "deferred", "excluded", "duplicate"}
EDITABLE = {"question", "gold", "explanation", "choices", "answer_type"}
INTRO = re.compile(r"^(?:lựa chọn đáp án đúng nhất|em hãy chọn đáp án đúng nhất|chọn đáp án đúng nhất)\s*[:.]?\s*", re.I)
DECISION_FIELDS = {"id", "source_revision", "content_sha256", "action", "before", "after", "reason", "evidence", "review_method"}
REVALIDATABLE_REASONS = {"duplicate_choice_labels", "choice_count_invalid", "choice_label_invalid", "choice_text_empty", "gold_choice_missing", "gold_label_invalid", "gold_choice_text_nonunique"}


class QualityError(ValueError):
    """Fail closed when a decision, provenance or export contract is violated."""


def _json(value):
    return json.dumps(canonical_value(value), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(value):
    return sha256(_json(value).encode("utf-8")).hexdigest()


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def canonical_question(question: str) -> str:
    """Candidate key only: retain case, mathematical punctuation and superscripts."""
    question = INTRO.sub("", unicodedata.normalize("NFC", question).strip())
    question = re.sub("[‐‑‒–—−]", "-", question)
    return re.sub(r"\s+", "", question)


def _group_key(row):
    # Relabeling/reordering the same choices must not move a problem to another
    # split. Compare selected option CONTENT separately when checking gold.
    choices = sorted(canonical_question(item["text"]) for item in row["choices"])
    question = row["question"]
    if row["answer_type"] == "mcq" and row["choices"]:
        markers = list(re.finditer(r"(?m)^[ \t\xa0]*([A-D])[.)][ \t\xa0]*", question))
        # Only peel a suffix whose anchored labels match the adapter choices;
        # inline variable names and unseen formatting stay in the candidate key.
        labels = [item["label"] for item in row["choices"]]
        if len(markers) >= len(labels) and [m[1] for m in markers[-len(labels):]] == labels:
            question = question[:markers[-len(labels)].start()].rstrip()
    return [row["language"], row["answer_type"], canonical_question(question), choices]


def _resolved_gold(row):
    if row["answer_type"] == "mcq":
        matches = [c["text"] for c in row["choices"] if c["label"] == row["gold"]]
        if len(matches) == 1:
            return ["mcq_value", canonical_question(matches[0])]
        return ["unresolved_mcq_label", row["gold"]]
    return [row["answer_type"], row["gold"]]


def _exact_key(row):
    return [row["language"], row["answer_type"], row["question"], row["choices"], row["gold"]]


def load_corrections(path: str | Path | None) -> list[dict]:
    if path is None:
        return []
    path = Path(path)
    decisions = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line, parse_constant=lambda value: (_ for _ in ()).throw(ValueError("Nonfinite JSON")))
        except ValueError as exc:
            raise QualityError(f"Invalid correction JSON at line {line_no}") from exc
        if not isinstance(item, dict):
            raise QualityError(f"Correction line {line_no} must be an object")
        decisions.append(item)
    return decisions


def _validate_content(row):
    if not _text(row["question"]) or not _text(row["gold"]):
        raise QualityError("Corrected question and gold must be nonempty strings")
    if row["explanation"] is not None and not isinstance(row["explanation"], str):
        raise QualityError("Corrected explanation must be string or null")
    if row["answer_type"] not in {"mcq", "number", "expr"}:
        raise QualityError("Corrected answer_type is invalid")
    choices = row["choices"]
    if not isinstance(choices, list) or any(not isinstance(c, dict) or set(c) != {"label", "text"} or not isinstance(c["label"], str) or not _text(c["text"]) for c in choices):
        raise QualityError("Corrected choices have invalid structure")
    if row["answer_type"] == "mcq":
        labels = [c["label"] for c in choices]
        if len(choices) not in {2, 3, 4} or len(set(labels)) != len(labels) or any(c not in {"A", "B", "C", "D"} for c in labels) or row["gold"] not in labels:
            raise QualityError("Corrected MCQ choices/gold invalid")
        if has_nonunique_gold_choice(choices, row["gold"]):
            raise QualityError("Corrected MCQ gold choice text is nonunique")
    if row["answer_type"] == "number":
        if not validate_number_gold(row["gold"]):
            raise QualityError("Corrected numeric gold invalid")


def apply_corrections(staging: pd.DataFrame, corrections: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Apply parent-reviewed decisions only on exact ID/revision/content hash.

    Ordinary fixes never release structural quarantine. Explicit
    fix_and_revalidate checks the rendered MCQ and every original blocker;
    review records a hash-bound, unchanged-content decision. The trace records all
    hash fields before/after, including decisions which leave content unchanged.
    Input DataFrame and nested choices/reasons are never mutated.
    """
    rows = deepcopy(staging.to_dict(orient="records"))
    by_id = {}
    for row in rows:
        if not _text(row.get("id")) or row["id"] in by_id or not isinstance(row.get("gold"), str):
            raise QualityError("Staging IDs must be unique strings and gold must be string")
        if row.get("content_sha256") != content_hash(row):
            raise QualityError(f"Staging content hash mismatch: {row['id']}")
        if row.get("status") not in {"eligible", "quarantine", "deferred"}:
            raise QualityError("Expected unprocessed normalized staging status")
        by_id[row["id"]] = row
    seen, trace = set(), []
    for decision in corrections:
        if not isinstance(decision, dict) or set(decision) != DECISION_FIELDS:
            raise QualityError("Correction missing required contract fields")
        row_id = decision["id"]
        if not isinstance(row_id, str) or row_id not in by_id or row_id in seen:
            raise QualityError("Correction ID unknown or duplicate")
        seen.add(row_id)
        row = by_id[row_id]
        if decision["source_revision"] != row["source_revision"] or decision["content_sha256"] != row["content_sha256"]:
            raise QualityError(f"Stale correction revision/hash: {row_id}")
        action = decision["action"]
        before, after = decision["before"], decision["after"]
        if action not in {"fix", "fix_and_revalidate", "review", "quarantine", "exclude"} or not isinstance(before, dict) or not isinstance(after, dict):
            raise QualityError("Invalid correction action/before/after")
        if not all(_text(decision[key]) for key in ["reason", "review_method"]):
            raise QualityError("Correction reason/review_method required")
        evidence = decision["evidence"]
        if not (_text(evidence) or isinstance(evidence, list) and evidence and all(_text(x) for x in evidence)):
            raise QualityError("Correction evidence required")
        if action in {"fix", "fix_and_revalidate"}:
            if not before or set(before) != set(after) or not set(before) <= EDITABLE:
                raise QualityError("Fix must bind identical nonempty editable before/after fields")
        elif before or after:
            raise QualityError("Quarantine/exclude must leave content unchanged")
        if any(_json(row.get(key)) != _json(value) for key, value in before.items()):
            raise QualityError(f"Correction before-value mismatch: {row_id}")
        old_content = {field: deepcopy(row.get(field)) for field in HASH_FIELDS}
        before_hash = row["content_sha256"]
        row.update(deepcopy(after))
        if action in {"fix", "fix_and_revalidate"}:
            _validate_content(row)
            if action == "fix_and_revalidate":
                blockers = set(row["reason_codes"])
                if row["status"] != "quarantine" or not blockers or not blockers <= REVALIDATABLE_REASONS or row["answer_type"] != "mcq":
                    raise QualityError("Release requires only supported structural MCQ blockers")
                markers = list(VNH_CHOICE.finditer(row["question"]))
                rendered = [{"label": m[1], "text": row["question"][m.end():markers[i + 1].start() if i + 1 < len(markers) else len(row["question"])].strip()} for i, m in enumerate(markers)]
                if not markers or not row["question"][:markers[0].start()].strip() or rendered != row["choices"] or FIGURE.search(row["question"]):
                    raise QualityError("Release requires matching rendered choices without figure dependencies")
                row["status"], row["reason_codes"] = "eligible", []
        elif action in {"quarantine", "exclude"}:
            row["status"] = "quarantine" if action == "quarantine" else "excluded"
            row["reason_codes"] = list(dict.fromkeys([*row["reason_codes"], f"review_{action}"]))
        row["review_status"] = "assistant_reviewed"
        row["content_sha256"] = content_hash(row)
        row["before_correction_sha256"] = before_hash
        trace.append({"id": row_id, "source": row["source"], "source_revision": row["source_revision"], "action": action,
                      "content_sha256_before": before_hash, "content_sha256_after": row["content_sha256"],
                      "before": old_content, "after": {field: deepcopy(row.get(field)) for field in HASH_FIELDS},
                      "reason": decision["reason"], "evidence": deepcopy(evidence), "review_method": decision["review_method"],
                      "review_status": row["review_status"]})
    frame = pd.DataFrame(rows, columns=list(dict.fromkeys([*staging.columns, *[key for row in rows for key in row]])))
    for key in ["id", "gold", "raw_id"]:
        if key in frame:
            frame[key] = frame[key].astype("string")
    return frame, pd.DataFrame(trace, columns=["id", "source", "source_revision", "action", "content_sha256_before", "content_sha256_after", "before", "after", "reason", "evidence", "review_method", "review_status"])


def _finding(row, code, severity):
    return {"id": row["id"], "source": row["source"], "content_sha256": row["content_sha256"], "reason_code": code,
            "severity": severity, "original_split": row["original_split"], "source_config": row["source_config"], "source_revision": row["source_revision"]}


def _seed_key(seed, tag, value):
    return _digest([seed, tag, value])


def _select_groups(rows, source_quotas, sources, seed):
    eligible = [r for r in rows if r["status"] == "eligible" and r["source"] in sources and r["language"] == "vi"]
    groups = {}
    for row in eligible:
        groups.setdefault(row["group_id"], []).append(row)
    selected, counts = set(), Counter()
    # Deterministic whole-group quotas. Oversized boundary groups are admitted if
    # they reduce target error; never split a group to force exact sample size.
    for group_id in sorted(groups, key=lambda key: _seed_key(seed, "sample", key)):
        group = groups[group_id]
        additions = Counter(r["source"] for r in group)
        gain = 0
        for source, n in additions.items():
            target = source_quotas.get(source)
            gain += n if target is None else abs(target - counts[source]) - abs(target - counts[source] - n)
        if gain > 0:
            selected.add(group_id)
            counts.update(additions)
    return selected


def _grouped_split(rows, ratios, seed):
    groups, totals = {}, Counter()
    for row in rows:
        groups.setdefault(row["group_id"], []).append(row)
        totals[(row["source"], str(row.get("level")))] += 1
    assigned = {split: Counter() for split in SPLITS}
    mapping = {}
    # Large groups first; ties stable under row/source input ordering.
    order = sorted(groups, key=lambda gid: (-len(groups[gid]), _seed_key(seed, "split", gid)))
    for gid in order:
        counts = Counter((row["source"], str(row.get("level"))) for row in groups[gid])
        scores = {}
        for split in SPLITS:
            scores[split] = sum(((assigned[split][s] + n - totals[s] * ratios[split]) ** 2 - (assigned[split][s] - totals[s] * ratios[split]) ** 2) / max(totals[s], 1) for s, n in counts.items())
        chosen = min(SPLITS, key=lambda split: (scores[split], _seed_key(seed, "split-tie", [gid, split])))
        mapping[gid] = chosen
        assigned[chosen].update(counts)
    return mapping


def prepare_dataset(staging: pd.DataFrame, findings: pd.DataFrame, corrections: list[dict], *, source_quotas: dict,
                    split_ratios: dict, seed: int = 42, sources=None) -> dict:
    """Apply decisions, resolve duplicates/conflicts, sample then split by group.

    Candidate duplicate groups do not assert mathematical equivalence. Only exact
    rendered question/options/type/language/gold repeats are removed. Ambiguous
    candidate groups with differing gold are quarantined, not assigned a gold.
    """
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise QualityError("Seed must be integer")
    if set(split_ratios) != set(SPLITS) or any(not isinstance(v, (float, int)) or isinstance(v, bool) or not math.isfinite(v) or v <= 0 for v in split_ratios.values()) or not math.isclose(sum(split_ratios.values()), 1, abs_tol=1e-9):
        raise QualityError("Split ratios must be positive train/val/test summing to one")
    if any(v is not None and (not isinstance(v, int) or isinstance(v, bool) or v < 0) for v in source_quotas.values()):
        raise QualityError("Quotas must be nonnegative integers or null")
    required = {*HASH_FIELDS, "content_sha256", "raw_id", "status", "reason_codes", "review_status", "language", "original_split", "source_config", "manifest_sha256"}
    if not required <= set(staging.columns) or staging.empty:
        raise QualityError("Nonempty normalized staging with complete provenance required")
    known_sources = set(staging["source"])
    accepted_math = int(((staging["source"] == "math_vi") & (staging["language"] == "vi") & (staging["status"] == "eligible")).sum())
    defaults = known_sources - {"math_vi"} if not accepted_math else known_sources
    sources = sorted(set(sources if sources is not None else defaults))
    if not sources or not set(sources) <= known_sources or "math_vi" in sources and not accepted_math:
        raise QualityError("Select known Vietnamese sources; untranslated MATH is deferred")
    if not set(sources) <= set(source_quotas):
        raise QualityError("Every selected source needs an explicit quota (or null)")
    frame, correction_trace = apply_corrections(staging, corrections)
    rows = frame.to_dict(orient="records")
    new_findings, groups, duplicates = [], {}, []
    for row in rows:
        row["group_id"] = _digest(_group_key(row))
        groups.setdefault(row["group_id"], []).append(row)
    for group_id, members in groups.items():
        comparable = [row for row in members if row["status"] in {"eligible", "quarantine"}]
        conflict = len({_json(_resolved_gold(row)) for row in comparable}) > 1
        if conflict:
            for row in comparable:
                row["status"] = "quarantine"
                row["reason_codes"] = list(dict.fromkeys([*row["reason_codes"], "candidate_gold_conflict"]))
                new_findings.append(_finding(row, "candidate_gold_conflict", "ERROR"))
        seen_exact = {}
        for row in sorted(members, key=lambda item: item["id"]):
            if row["status"] != "eligible":
                continue
            exact = _digest(_exact_key(row))
            if exact in seen_exact:
                representative = seen_exact[exact]
                row["status"] = "duplicate"
                row["reason_codes"] = list(dict.fromkeys([*row["reason_codes"], "exact_duplicate"]))
                duplicates.append({"id": row["id"], "source": row["source"], "source_revision": row["source_revision"],
                                   "content_sha256": row["content_sha256"], "group_id": group_id, "representative_id": representative["id"],
                                   "representative_sha256": representative["content_sha256"], "before": {f: row.get(f) for f in HASH_FIELDS}, "after": None,
                                   "action": "remove_exact_duplicate", "reason": "Exact question, ordered choices, type, language and gold repeat",
                                   "evidence": {"exact_key_sha256": exact}, "review_method": "deterministic_exact_match_v1"})
                new_findings.append(_finding(row, "exact_duplicate", "INFO"))
            else:
                seen_exact[exact] = row
    for trace in correction_trace.to_dict(orient="records"):
        row = next(row for row in rows if row["id"] == trace["id"])
        new_findings.append(_finding(row, f"review_{trace['action']}", "ERROR" if trace["action"] in {"quarantine", "exclude"} else "INFO"))
    selected_groups = _select_groups(rows, source_quotas, sources, seed)
    selected = [row for row in rows if row["status"] == "eligible" and row["source"] in sources and row["language"] == "vi" and row["group_id"] in selected_groups]
    if not selected:
        raise QualityError("No eligible Vietnamese questions selected")
    splits = _grouped_split(selected, split_ratios, seed)
    selected_ids = {row["id"] for row in selected}
    for row in rows:
        row["selected"] = row["id"] in selected_ids
        row["split"] = splits[row["group_id"]] if row["selected"] else None
    final = pd.DataFrame(rows).sort_values(["source", "id"]).reset_index(drop=True)
    for key in ["id", "gold", "raw_id"]:
        final[key] = final[key].astype("string")
    dataset = final[final["selected"]].sort_values(["split", "source", "id"]).reset_index(drop=True)
    if dataset.groupby("group_id")["split"].nunique().max() != 1:
        raise QualityError("Group leakage detected")
    group_rows = [{"group_id": gid, "ids": sorted(row["id"] for row in members), "num_rows": len(members),
                   "sources": sorted({row["source"] for row in members}), "gold_values": sorted({row["gold"] for row in members}),
                   "resolved_gold_values": sorted({_json(_resolved_gold(row)) for row in members}),
                   "conflict": any("candidate_gold_conflict" in row["reason_codes"] for row in members),
                   "selected_rows": sum(row["selected"] for row in members), "split": splits.get(gid)} for gid, members in sorted(groups.items())]
    all_findings = pd.concat([findings.copy(deep=True), pd.DataFrame(new_findings)], ignore_index=True)
    statuses = {key: int((final["status"] == key).sum()) for key in sorted(STATUSES)}
    source_counts = final.groupby(["source", "status"], dropna=False).size().unstack(fill_value=0)
    selected_counts = dataset.groupby("source").size().to_dict()
    quota_summary = {source: {"target": source_quotas[source], "selected": selected_counts.get(source, 0), "delta": None if source_quotas[source] is None else selected_counts.get(source, 0) - source_quotas[source]} for source in sources}
    summary = {"quality_version": QUALITY_VERSION, "group_version": GROUP_VERSION, "seed": seed, "sources_selected": sources,
               "input_rows": len(staging), "statuses": statuses, "selected_rows": len(dataset),
               "eligible_not_selected_rows": int(((final["status"] == "eligible") & ~final["selected"]).sum()),
               "correction_rows": len(correction_trace), "correction_actions": correction_trace["action"].value_counts().to_dict(),
               "finding_count": len(all_findings), "flagged_row_count": int(all_findings["id"].nunique()),
               "duplicate_removed_rows": len(duplicates), "duplicate_candidate_groups": sum(len(v) > 1 for v in groups.values()),
               "conflict_groups": sum(row["conflict"] for row in group_rows), "group_leakage_count": 0,
               "source_status_rows": source_counts.to_dict(orient="index"), "quotas": quota_summary,
               "split_ratios_target": split_ratios, "source_split_rows": dataset.groupby(["source", "split"]).size().unstack(fill_value=0).to_dict(orient="index"),
               "split_rows": dataset["split"].value_counts().to_dict(), "review_status_rows": final["review_status"].value_counts().to_dict(),
               "semantic_quality": "not_certified", "routing_labels": 0,
               "math_translation": "partial" if accepted_math else "not_started", "accepted_math_translations": accepted_math}
    if sum(statuses.values()) != len(staging) or statuses["eligible"] != len(dataset) + summary["eligible_not_selected_rows"]:
        raise QualityError("Row accounting failed")
    return {"staging": final, "findings": all_findings, "corrections": correction_trace,
            "quarantine": final[final["status"] == "quarantine"].copy(), "excluded": final[final["status"] == "excluded"].copy(),
            "duplicates": pd.DataFrame(duplicates), "groups": pd.DataFrame(group_rows),
            "not_selected": final[(final["status"] == "eligible") & ~final["selected"]].copy(), "dataset": dataset, "summary": summary}


def _file_hash(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def _write_json(path, value):
    Path(path).write_text(json.dumps(canonical_value(value), ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def _rename_exclusive(source, destination):
    # Linux renameat2 provides atomic no-replace for directories as well as files.
    # Fail safely on a platform without it instead of emulating a racy overwrite.
    libc = ctypes.CDLL(None, use_errno=True)
    rename = getattr(libc, "renameat2", None)
    if rename is None:
        raise QualityError("Atomic exclusive directory publication unavailable")
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(-100, os.fsencode(source), -100, os.fsencode(destination), 1) != 0:
        error = ctypes.get_errno()
        if error in {errno.EEXIST, errno.ENOTEMPTY}:
            raise QualityError("Version output appeared during export")
        raise OSError(error, os.strerror(error))


def export_dataset(bundle: dict, output_dir: str | Path, *, cfg: dict, corrections_path: str | Path | None = None) -> dict:
    """Publish a new local version atomically, exclusively; never overwrite legacy.

    Export contains full normalized staging/provenance plus decision/removal trace.
    Files are SHA-256 listed in manifest; source manifest hashes, effective config,
    seed and build code hashes bind the version. No raw snapshot is modified.
    """
    output_dir = Path(output_dir).absolute()
    legacy = (ROOT / "data/processed/dataset.jsonl").resolve()
    if output_dir.resolve() == legacy or output_dir.suffix == ".jsonl":
        raise QualityError("Output must be a new version directory, never dataset.jsonl")
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    lock = output_dir.with_name(f".{output_dir.name}.lock")
    try:
        lock_fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise QualityError("Another exporter holds the version lock") from exc
    staging_dir = None
    try:
        os.close(lock_fd)
        if output_dir.exists() or output_dir.is_symlink():
            raise QualityError("Version output already exists; choose a new version")
        staging_dir = Path(tempfile.mkdtemp(prefix=f".{output_dir.name}.staging-", dir=output_dir.parent))
        for name in ["staging", "findings", "corrections", "quarantine", "excluded", "duplicates", "groups", "not_selected", "dataset"]:
            with (staging_dir / f"{name}.jsonl").open("x", encoding="utf-8") as stream:
                for row in bundle[name].to_dict(orient="records"):
                    stream.write(_json(row) + "\n")
        _write_json(staging_dir / "summary.json", bundle["summary"])
        source_manifests = bundle["staging"][["source", "source_revision", "manifest_sha256"]].drop_duplicates().sort_values("source").to_dict(orient="records")
        code_files = ["src/data_adapters.py", "src/data_quality.py", "src/data_sources.py", "src/math_translation.py", "scripts/build_dataset.py"]
        manifest = {"version": output_dir.name, "quality_version": QUALITY_VERSION, "created_utc": datetime.now(timezone.utc).isoformat(),
                    "seed": bundle["summary"]["seed"], "config": deepcopy(cfg), "config_sha256": _digest(cfg),
                    "source_manifests": source_manifests, "code_sha256": {name: _file_hash(ROOT / name) for name in code_files},
                    "corrections_file_sha256": _file_hash(corrections_path) if corrections_path is not None else None,
                    "translation_inputs": deepcopy(bundle.get("translation_inputs")),
                    "files": [{"path": p.name, "size_bytes": p.stat().st_size, "sha256": _file_hash(p)} for p in sorted(staging_dir.iterdir())],
                    "summary": deepcopy(bundle["summary"]), "semantic_quality": "not_certified"}
        _write_json(staging_dir / "manifest.json", manifest)
        # Cooperative writers share the exclusive lock. A racing external writer
        # must not be overwritten even if it creates an empty directory.
        if output_dir.exists() or output_dir.is_symlink():
            raise QualityError("Version output appeared during export")
        _rename_exclusive(staging_dir, output_dir)
        staging_dir = None
        return manifest
    finally:
        if staging_dir is not None:
            shutil.rmtree(staging_dir)
        lock.unlink(missing_ok=True)


def verify_dataset_version(version_dir: str | Path) -> dict:
    """Read-only verification of retained file hashes, row hashes and accounting.

    This verifies the local export contract, not semantic gold correctness or
    source license. Recorded source hashes identify inputs; raw snapshots are
    separately verified by ``src.data_sources.verify_snapshot``.
    """
    version_dir = Path(version_dir)
    try:
        manifest = json.loads((version_dir / "manifest.json").read_text(encoding="utf-8"))
        expected = {f"{name}.jsonl" for name in ["staging", "findings", "corrections", "quarantine", "excluded", "duplicates", "groups", "not_selected", "dataset"]} | {"summary.json"}
        files = manifest["files"]
        if not isinstance(files, list) or len(files) != len(expected) or {item["path"] for item in files} != expected:
            raise QualityError("Version file inventory mismatch")
        for item in files:
            path = version_dir / item["path"]
            if Path(item["path"]).name != item["path"] or path.is_symlink() or not path.is_file() or path.stat().st_size != item["size_bytes"] or _file_hash(path) != item["sha256"]:
                raise QualityError("Version file integrity mismatch")
        summary = json.loads((version_dir / "summary.json").read_text(encoding="utf-8"))
        if _json(summary) != _json(manifest["summary"]):
            raise QualityError("Summary differs from manifest")
        tables = {name: [json.loads(line) for line in (version_dir / f"{name}.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()] for name in ["staging", "findings", "corrections", "quarantine", "excluded", "duplicates", "groups", "not_selected", "dataset"]}
        staging = tables["staging"]
        by_id = {row["id"]: row for row in staging}
        if len(by_id) != len(staging) or len(staging) != summary["input_rows"]:
            raise QualityError("Staging ID/count accounting mismatch")
        for row in staging:
            if not isinstance(row["id"], str) or not isinstance(row["gold"], str) or row["status"] not in STATUSES or row["content_sha256"] != content_hash(row) or row["group_id"] != _digest(_group_key(row)):
                raise QualityError("Staging row hash/type/group mismatch")
            if not isinstance(row["selected"], bool) or row["selected"] and (row["status"] != "eligible" or row["language"] != "vi" or row["split"] not in SPLITS):
                raise QualityError("Selected row eligibility mismatch")
            if not row["selected"] and row["split"] is not None:
                raise QualityError("Unselected row has split")
        predicates = {"dataset": lambda r: r["selected"], "quarantine": lambda r: r["status"] == "quarantine",
                      "excluded": lambda r: r["status"] == "excluded", "not_selected": lambda r: r["status"] == "eligible" and not r["selected"]}
        for name, predicate in predicates.items():
            expected_rows = {r["id"]: _json(r) for r in staging if predicate(r)}
            actual_rows = {r["id"]: _json(r) for r in tables[name]}
            if len(actual_rows) != len(tables[name]) or actual_rows != expected_rows:
                raise QualityError(f"Version subset mismatch: {name}")
        counts = {key: sum(row["status"] == key for row in staging) for key in sorted(STATUSES)}
        if counts != summary["statuses"] or len(tables["dataset"]) != summary["selected_rows"] or len(tables["not_selected"]) != summary["eligible_not_selected_rows"]:
            raise QualityError("Version row accounting mismatch")
        if len(tables["findings"]) != summary["finding_count"] or len({r["id"] for r in tables["findings"]}) != summary["flagged_row_count"] or any(r["id"] not in by_id for r in tables["findings"]):
            raise QualityError("Finding accounting mismatch")
        if len(tables["corrections"]) != summary["correction_rows"] or len(tables["duplicates"]) != counts["duplicate"]:
            raise QualityError("Decision/removal accounting mismatch")
        for trace in tables["corrections"]:
            row = by_id[trace["id"]]
            if content_hash(trace["before"]) != trace["content_sha256_before"] or content_hash(trace["after"]) != trace["content_sha256_after"] or row["content_sha256"] != trace["content_sha256_after"]:
                raise QualityError("Correction trace hash mismatch")
        for trace in tables["duplicates"]:
            row, representative = by_id[trace["id"]], by_id[trace["representative_id"]]
            if row["status"] != "duplicate" or _exact_key(row) != _exact_key(representative) or row["content_sha256"] != trace["content_sha256"] or representative["content_sha256"] != trace["representative_sha256"]:
                raise QualityError("Duplicate trace mismatch")
        stage_groups = {}
        for row in staging:
            stage_groups.setdefault(row["group_id"], []).append(row)
        recorded_groups = {g["group_id"]: g for g in tables["groups"]}
        if set(recorded_groups) != set(stage_groups) or len(recorded_groups) != len(tables["groups"]):
            raise QualityError("Group inventory mismatch")
        for group_id, members in stage_groups.items():
            recorded = recorded_groups[group_id]
            splits = {row["split"] for row in members if row["selected"]}
            if len(splits) > 1 or recorded["ids"] != sorted(row["id"] for row in members) or recorded["num_rows"] != len(members) or recorded["selected_rows"] != sum(row["selected"] for row in members) or recorded["split"] != (next(iter(splits)) if splits else None):
                raise QualityError("Group membership/split mismatch")
        return {"status": "PASS", "version": manifest["version"], "manifest": manifest, "summary": summary,
                "files_verified": len(files), "staging_rows_verified": len(staging), "group_leakage_count": 0,
                "dataset_sha256": _file_hash(version_dir / "dataset.jsonl"), "manifest_sha256": _file_hash(version_dir / "manifest.json"),
                "semantic_quality": "not_certified"}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        if isinstance(exc, QualityError):
            raise
        raise QualityError("Malformed or incomplete dataset version") from exc
