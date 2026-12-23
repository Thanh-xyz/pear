"""Audit PENDING/TODO tags, Markdown image links, and numeric reconciliation against report/results."""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
import csv
import json
import math
from pathlib import Path
import re
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPORT_PATHS: tuple[str, ...] = ("report/draft.md", "report/slides_outline.md")
DEFAULT_RESULTS_REL = Path("report/results")
DEFAULT_TOL = 1e-3

_TAG_RE = re.compile(r"\[PENDING_[A-Z0-9_]+\]|\bTODO\b")
_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*$")
_INLINE_METRIC_RE = re.compile(r"<!--\s*metric:\s*([^>]+?)\s*-->")
_TABLE_METRIC_RE = re.compile(r"<!--\s*metric_table:\s*([^>]+?)\s*-->")
_PENDING_CELL_RE = re.compile(r"\[PENDING_[A-Z0-9_]+\]|\bTODO\b|^[…—\-]+$")
_NUMBER_TOKEN_RE = re.compile(r"[-+]?\d+(?:[.,]\d+)?%?")


def _classify_tag(tag: str) -> str:
    upper = tag.upper()
    if "VAL" in upper:
        return "VAL"
    if "TEST" in upper:
        return "TEST"
    return "other"


def _strip_md_wrappers(text: str) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"<!--.*?-->", "", cleaned).strip()
    cleaned = cleaned.strip("`").strip("*").strip("_").strip()
    return cleaned


def parse_markdown_number(raw: str) -> float | None:
    """Parse a numeric token from Markdown (supports decimal comma, %, and bold/code wrappers)."""
    cleaned = _strip_md_wrappers(raw)
    if not cleaned or _PENDING_CELL_RE.search(cleaned):
        return None
    # Remove common unit suffixes/prefixes after checking for pending markers.
    cleaned = cleaned.replace("USD", "").replace("$", "").strip()
    if cleaned.endswith("s") and len(cleaned) > 1 and cleaned[-2].isdigit():
        cleaned = cleaned[:-1].strip()
    cleaned = cleaned.rstrip("%").strip()
    # Handle thousands separator vs decimal comma:
    # If there is a comma and no dot, treat comma as decimal separator (e.g., 0,7764 or 84,47).
    if "," in cleaned and "." not in cleaned:
        parts = cleaned.split(",")
        if len(parts) == 2:
            cleaned = f"{parts[0]}.{parts[1]}"
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned and "." in cleaned:
        cleaned = cleaned.replace(",", "")
    try:
        value = float(cleaned)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8-sig").splitlines()


def scan_pending_tags(
    root: Path, report_paths: Sequence[str] = DEFAULT_REPORT_PATHS
) -> dict[str, Any]:
    """Scan report files for [PENDING_*] and TODO tags by file, line, and group."""
    findings: list[dict[str, Any]] = []
    by_file: dict[str, dict[str, Any]] = {}
    by_group: dict[str, int] = {"VAL": 0, "TEST": 0, "other": 0}
    missing_files: list[str] = []

    for rel_path in report_paths:
        target = root / rel_path
        if not target.is_file():
            missing_files.append(rel_path)
            by_file[rel_path] = {
                "exists": False,
                "total": 0,
                "VAL": 0,
                "TEST": 0,
                "other": 0,
            }
            continue

        file_counts = {"exists": True, "total": 0, "VAL": 0, "TEST": 0, "other": 0}
        for line_no, line in enumerate(_read_lines(target), 1):
            for match in _TAG_RE.finditer(line):
                tag = match.group(0)
                group = _classify_tag(tag)
                findings.append(
                    {
                        "file": rel_path,
                        "line_number": line_no,
                        "tag": tag,
                        "group": group,
                    }
                )
                file_counts["total"] += 1
                file_counts[group] += 1
                by_group[group] += 1
        by_file[rel_path] = file_counts

    total = sum(by_group.values())
    return {
        "total": total,
        "by_group": by_group,
        "by_file": by_file,
        "missing_files": missing_files,
        "findings": findings,
    }


def _extract_image_target(raw_target: str) -> str:
    text = raw_target.strip()
    if text.startswith("<") and ">" in text:
        return text[1 : text.index(">")].strip()
    # Split off optional title: path/to/file.png "title"
    return text.split(maxsplit=1)[0].strip()


def check_image_links(
    root: Path, report_paths: Sequence[str] = DEFAULT_REPORT_PATHS
) -> dict[str, Any]:
    """Verify that all local Markdown image links ![alt](path) exist on disk."""
    checked = 0
    external_skipped = 0
    broken: list[dict[str, Any]] = []
    valid: list[dict[str, Any]] = []

    for rel_path in report_paths:
        target = root / rel_path
        if not target.is_file():
            continue
        in_fence = False
        for line_no, line in enumerate(_read_lines(target), 1):
            if _FENCE_RE.match(line):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            for match in _IMAGE_RE.finditer(line):
                alt = match.group(1)
                raw_dest = match.group(2)
                dest = _extract_image_target(raw_dest)
                if not dest or dest.startswith(("http://", "https://", "data:", "#")):
                    external_skipped += 1
                    continue
                checked += 1
                if dest.startswith("/"):
                    resolved = (root / dest.lstrip("/")).resolve()
                else:
                    resolved = (target.parent / dest).resolve()
                if resolved.is_file():
                    valid.append(
                        {
                            "file": rel_path,
                            "line_number": line_no,
                            "alt": alt,
                            "target": dest,
                        }
                    )
                else:
                    broken.append(
                        {
                            "file": rel_path,
                            "line_number": line_no,
                            "alt": alt,
                            "target": dest,
                            "reason": "file_not_found",
                        }
                    )

    return {
        "ok": not broken,
        "checked_count": checked,
        "external_skipped": external_skipped,
        "valid_count": len(valid),
        "broken_count": len(broken),
        "broken": broken,
    }


def _parse_kv_spec(spec_text: str) -> dict[str, str]:
    tokens = spec_text.strip().split()
    if not tokens:
        return {}
    parsed: dict[str, str] = {"source_file": tokens[0]}
    for token in tokens[1:]:
        if "=" in token:
            key, val = token.split("=", 1)
            parsed[key.strip()] = val.strip()
    return parsed


def load_results_dir(results_dir: Path) -> dict[str, Any]:
    """Load *.csv and *.json artifacts from results_dir without crashing when missing/empty."""
    if not results_dir.exists() or not results_dir.is_dir():
        return {"status": "results_dir_missing", "files": {}, "csv_count": 0, "json_count": 0}

    files: dict[str, Any] = {}
    csv_count = 0
    json_count = 0
    for path in sorted(results_dir.iterdir()):
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        if suffix == ".csv":
            with path.open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream))
            files[path.name] = {"type": "csv", "rows": rows}
            csv_count += 1
        elif suffix == ".json":
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            files[path.name] = {"type": "json", "data": data}
            json_count += 1

    if csv_count == 0 and json_count == 0:
        return {"status": "results_dir_empty", "files": {}, "csv_count": 0, "json_count": 0}
    return {"status": "ok", "files": files, "csv_count": csv_count, "json_count": json_count}


def _lookup_json_path(data: Any, dotted_path: str) -> Any:
    current = data
    for part in dotted_path.split("."):
        if isinstance(current, Mapping) and part in current:
            current = current[part]
        elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
            current = current[int(part)]
        else:
            raise KeyError(dotted_path)
    return current


def _lookup_source_value(
    loaded_files: Mapping[str, Any], rule: Mapping[str, Any]
) -> float:
    source_file = str(rule["source_file"])
    if source_file not in loaded_files:
        raise FileNotFoundError(f"Missing result artifact: {source_file}")
    entry = loaded_files[source_file]
    if entry["type"] == "json":
        json_path = str(rule.get("source_json_path") or rule.get("path") or "")
        if not json_path:
            raise KeyError("Missing source_json_path/path for JSON rule")
        raw_val = _lookup_json_path(entry["data"], json_path)
        return float(raw_val)

    rows: list[dict[str, str]] = entry["rows"]
    source_col = str(rule.get("source_col") or rule.get("col") or "")
    if not source_col:
        raise KeyError("Missing source_col/col for CSV rule")

    target_row: dict[str, str] | None = None
    if "source_row" in rule or "row" in rule:
        idx = int(rule.get("source_row", rule.get("row")))
        if 0 <= idx < len(rows):
            target_row = rows[idx]
    elif "source_key_col" in rule and "source_key_val" in rule:
        kcol = str(rule["source_key_col"])
        kval = str(rule["source_key_val"])
        for row in rows:
            if (row.get(kcol) or "").strip() == kval:
                target_row = row
                break
    elif "key" in rule and ":" in str(rule["key"]):
        kcol, kval = str(rule["key"]).split(":", 1)
        for row in rows:
            if (row.get(kcol) or "").strip() == kval:
                target_row = row
                break
    if target_row is None or source_col not in target_row:
        raise KeyError(f"Row or column not found in {source_file}")
    parsed = parse_markdown_number(target_row[source_col])
    if parsed is None:
        raise ValueError(f"Non-numeric source value in {source_file}:{source_col}")
    return parsed


def _parse_md_tables(lines: Sequence[str]) -> list[dict[str, Any]]:
    """Extract Markdown tables along with their preceding heading and line numbers."""
    tables: list[dict[str, Any]] = []
    current_heading = ""
    i = 0
    in_fence = False
    while i < len(lines):
        line = lines[i]
        if _FENCE_RE.match(line):
            in_fence = not in_fence
            i += 1
            continue
        if in_fence:
            i += 1
            continue
        heading_match = _HEADING_RE.match(line)
        if heading_match:
            current_heading = heading_match.group(1).strip()
            i += 1
            continue
        if "|" in line and i + 1 < len(lines) and re.match(r"^\s*\|?[\s:\-|]+\|\s*$", lines[i + 1]):
            headers = [_strip_md_wrappers(cell) for cell in line.strip().strip("|").split("|")]
            table_marker = None
            if i > 0:
                m = _TABLE_METRIC_RE.search(lines[i - 1])
                if m:
                    table_marker = _parse_kv_spec(m.group(1))
            rows: list[dict[str, Any]] = []
            j = i + 2
            while j < len(lines) and "|" in lines[j] and lines[j].strip().startswith("|"):
                cells = [cell.strip() for cell in lines[j].strip().strip("|").split("|")]
                if len(cells) < len(headers):
                    cells.extend([""] * (len(headers) - len(cells)))
                rows.append({"line_number": j + 1, "cells": cells[: len(headers)]})
                j += 1
            tables.append(
                {
                    "heading": current_heading,
                    "headers": headers,
                    "rows": rows,
                    "marker": table_marker,
                }
            )
            i = j
            continue
        i += 1
    return tables


def _compare_numeric(
    *,
    rule_id: str,
    report_file: str,
    line_number: int,
    raw_report: str,
    expected_raw: float,
    scale: float,
    tol: float,
) -> dict[str, Any]:
    expected = expected_raw * scale
    if _PENDING_CELL_RE.search(_strip_md_wrappers(raw_report)):
        return {
            "status": "pending_skipped",
            "id": rule_id,
            "file": report_file,
            "line_number": line_number,
        }
    actual = parse_markdown_number(raw_report)
    if actual is None:
        return {
            "status": "parse_error",
            "id": rule_id,
            "file": report_file,
            "line_number": line_number,
            "raw": raw_report,
            "expected": expected,
        }
    diff = abs(actual - expected)
    if diff <= tol:
        return {
            "status": "matched",
            "id": rule_id,
            "file": report_file,
            "line_number": line_number,
            "actual": actual,
            "expected": expected,
            "diff": diff,
        }
    return {
        "status": "mismatch",
        "id": rule_id,
        "file": report_file,
        "line_number": line_number,
        "actual": actual,
        "expected": expected,
        "diff": diff,
        "tol": tol,
    }


def reconcile_report_numbers(
    root: Path,
    report_paths: Sequence[str] = DEFAULT_REPORT_PATHS,
    results_dir: Path | None = None,
    mapping: Sequence[Mapping[str, Any]] | None = None,
    tol: float = DEFAULT_TOL,
) -> dict[str, Any]:
    """Reconcile report numbers (via inline markers or mapping rules) against results_dir."""
    resolved_results = results_dir if results_dir is not None else (root / DEFAULT_RESULTS_REL)
    loaded = load_results_dir(resolved_results)
    if loaded["status"] != "ok":
        return {
            "ok": True,
            "status": loaded["status"],
            "results_dir": str(resolved_results),
            "checked_count": 0,
            "matched_count": 0,
            "pending_skipped_count": 0,
            "mismatch_count": 0,
            "error_count": 0,
            "mismatches": [],
            "errors": [],
        }

    files_data = loaded["files"]
    outcomes: list[dict[str, Any]] = []

    # Cache file lines and parsed tables per report file.
    report_cache: dict[str, tuple[list[str], list[dict[str, Any]]]] = {}
    for rel_path in report_paths:
        target = root / rel_path
        if target.is_file():
            lines = _read_lines(target)
            report_cache[rel_path] = (lines, _parse_md_tables(lines))

    # 1. Process inline <!-- metric: ... --> and <!-- metric_table: ... --> markers.
    for rel_path, (lines, tables) in report_cache.items():
        for line_no, line in enumerate(lines, 1):
            for match in _INLINE_METRIC_RE.finditer(line):
                spec = _parse_kv_spec(match.group(1))
                scale = float(spec.get("scale", 1.0))
                rule_tol = float(spec.get("tol", tol))
                rule_id = spec.get("id", f"{rel_path}:{line_no}")
                try:
                    expected_raw = _lookup_source_value(files_data, spec)
                except (FileNotFoundError, KeyError, ValueError) as exc:
                    outcomes.append(
                        {"status": "error", "id": rule_id, "file": rel_path, "line_number": line_no, "reason": str(exc)}
                    )
                    continue
                cleaned_line = _INLINE_METRIC_RE.sub("", line)
                num_matches = _NUMBER_TOKEN_RE.findall(cleaned_line)
                if _PENDING_CELL_RE.search(cleaned_line) and not num_matches:
                    outcomes.append(
                        {"status": "pending_skipped", "id": rule_id, "file": rel_path, "line_number": line_no}
                    )
                    continue
                if not num_matches:
                    outcomes.append(
                        {"status": "error", "id": rule_id, "file": rel_path, "line_number": line_no, "reason": "no_number_on_line"}
                    )
                    continue
                outcomes.append(
                    _compare_numeric(
                        rule_id=rule_id,
                        report_file=rel_path,
                        line_number=line_no,
                        raw_report=num_matches[-1],
                        expected_raw=expected_raw,
                        scale=scale,
                        tol=rule_tol,
                    )
                )

        for table in tables:
            marker = table.get("marker")
            if not marker:
                continue
            source_file = marker.get("source_file", "")
            key_col = marker.get("key_col", "")
            scale = float(marker.get("scale", 1.0))
            rule_tol = float(marker.get("tol", tol))
            if source_file not in files_data or files_data[source_file]["type"] != "csv":
                outcomes.append(
                    {"status": "error", "id": f"{rel_path}:table", "file": rel_path, "line_number": 0, "reason": f"Missing CSV {source_file}"}
                )
                continue
            csv_rows = files_data[source_file]["rows"]
            csv_headers = list(csv_rows[0].keys()) if csv_rows else []
            for row in table["rows"]:
                row_key = _strip_md_wrappers(row["cells"][0])
                for col_idx, header in enumerate(table["headers"][1:], 1):
                    if header not in csv_headers:
                        continue
                    spec = {
                        "source_file": source_file,
                        "source_key_col": key_col or csv_headers[0],
                        "source_key_val": row_key,
                        "source_col": header,
                    }
                    rule_id = f"{row_key}.{header}"
                    try:
                        expected_raw = _lookup_source_value(files_data, spec)
                    except (FileNotFoundError, KeyError, ValueError) as exc:
                        outcomes.append(
                            {"status": "error", "id": rule_id, "file": rel_path, "line_number": row["line_number"], "reason": str(exc)}
                        )
                        continue
                    outcomes.append(
                        _compare_numeric(
                            rule_id=rule_id,
                            report_file=rel_path,
                            line_number=row["line_number"],
                            raw_report=row["cells"][col_idx],
                            expected_raw=expected_raw,
                            scale=scale,
                            tol=rule_tol,
                        )
                    )

    # 2. Process explicit mapping rules if provided.
    for idx, rule in enumerate(mapping or ()):
        rel_path = str(rule.get("report_file", ""))
        rule_id = str(rule.get("id", f"rule_{idx}"))
        scale = float(rule.get("scale", 1.0))
        rule_tol = float(rule.get("tol", tol))
        if rel_path not in report_cache:
            outcomes.append(
                {"status": "error", "id": rule_id, "file": rel_path, "line_number": 0, "reason": "report_file_missing"}
            )
            continue
        lines, tables = report_cache[rel_path]
        try:
            expected_raw = _lookup_source_value(files_data, rule)
        except (FileNotFoundError, KeyError, ValueError) as exc:
            outcomes.append(
                {"status": "error", "id": rule_id, "file": rel_path, "line_number": 0, "reason": str(exc)}
            )
            continue

        if "pattern" in rule:
            regex = re.compile(str(rule["pattern"]))
            matched_line = None
            raw_val = None
            for line_no, line in enumerate(lines, 1):
                m = regex.search(line)
                if m:
                    matched_line = line_no
                    raw_val = m.group(1) if m.lastindex else m.group(0)
                    break
            if matched_line is None or raw_val is None:
                outcomes.append(
                    {"status": "error", "id": rule_id, "file": rel_path, "line_number": 0, "reason": "pattern_not_found"}
                )
                continue
            outcomes.append(
                _compare_numeric(
                    rule_id=rule_id,
                    report_file=rel_path,
                    line_number=matched_line,
                    raw_report=raw_val,
                    expected_raw=expected_raw,
                    scale=scale,
                    tol=rule_tol,
                )
            )
        else:
            row_key = str(rule.get("row_key", ""))
            column = str(rule.get("column", ""))
            heading_filter = str(rule.get("table_heading", ""))
            found_cell: tuple[int, str] | None = None
            for table in tables:
                if heading_filter and heading_filter not in table["heading"]:
                    continue
                if column not in table["headers"]:
                    continue
                col_idx = table["headers"].index(column)
                for row in table["rows"]:
                    first_cell = _strip_md_wrappers(row["cells"][0])
                    if first_cell == row_key or first_cell.startswith(f"{row_key} "):
                        found_cell = (row["line_number"], row["cells"][col_idx])
                        break
                if found_cell is not None:
                    break
            if found_cell is None:
                outcomes.append(
                    {"status": "error", "id": rule_id, "file": rel_path, "line_number": 0, "reason": "table_cell_not_found"}
                )
                continue
            outcomes.append(
                _compare_numeric(
                    rule_id=rule_id,
                    report_file=rel_path,
                    line_number=found_cell[0],
                    raw_report=found_cell[1],
                    expected_raw=expected_raw,
                    scale=scale,
                    tol=rule_tol,
                )
            )

    mismatches = [o for o in outcomes if o["status"] == "mismatch"]
    errors = [o for o in outcomes if o["status"] in {"error", "parse_error"}]
    matched = [o for o in outcomes if o["status"] == "matched"]
    pending_skipped = [o for o in outcomes if o["status"] == "pending_skipped"]
    return {
        "ok": not mismatches and not errors,
        "status": "ok",
        "results_dir": str(resolved_results),
        "checked_count": len(matched) + len(mismatches),
        "matched_count": len(matched),
        "pending_skipped_count": len(pending_skipped),
        "mismatch_count": len(mismatches),
        "error_count": len(errors),
        "mismatches": mismatches,
        "errors": errors,
    }


def run_report_check(
    root: Path,
    *,
    report_paths: Sequence[str] = DEFAULT_REPORT_PATHS,
    results_dir: Path | None = None,
    mapping_path: Path | None = None,
    tol: float = DEFAULT_TOL,
    strict: bool = False,
) -> dict[str, Any]:
    """Run full report audit: pending tags, image links, and numeric reconciliation."""
    pending = scan_pending_tags(root, report_paths)
    images = check_image_links(root, report_paths)

    mapping_data: list[Mapping[str, Any]] | None = None
    if mapping_path is not None:
        raw_map = json.loads(mapping_path.read_text(encoding="utf-8-sig"))
        if not isinstance(raw_map, list):
            raise ValueError("Mapping file must contain a JSON list of rules")
        mapping_data = raw_map
    else:
        default_map = (results_dir or (root / DEFAULT_RESULTS_REL)) / "metrics_map.json"
        if default_map.is_file():
            raw_map = json.loads(default_map.read_text(encoding="utf-8-sig"))
            if isinstance(raw_map, list):
                mapping_data = raw_map

    reconciliation = reconcile_report_numbers(
        root,
        report_paths=report_paths,
        results_dir=results_dir,
        mapping=mapping_data,
        tol=tol,
    )

    blocking_issues: list[str] = []
    warnings: list[str] = []

    if pending["missing_files"]:
        blocking_issues.append("missing_report_files")
    if not images["ok"]:
        blocking_issues.append("broken_image_links")
    if reconciliation["mismatch_count"] > 0:
        blocking_issues.append("number_mismatch")
    if reconciliation["error_count"] > 0:
        blocking_issues.append("reconciliation_error")

    if reconciliation["status"] in {"results_dir_missing", "results_dir_empty"}:
        warnings.append(reconciliation["status"])
    if pending["total"] > 0:
        if strict:
            blocking_issues.append("pending_or_todo_remaining")
        else:
            warnings.append("pending_or_todo_remaining")

    return {
        "overall_status": "FAIL" if blocking_issues else "PASS",
        "strict": strict,
        "blocking_issues": blocking_issues,
        "warnings": warnings,
        "pending": pending,
        "images": images,
        "reconciliation": reconciliation,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="check_report_numbers",
        description=__doc__,
        allow_abbrev=False,
        exit_on_error=False,
    )
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--reports", nargs="+", default=list(DEFAULT_REPORT_PATHS))
    parser.add_argument("--results-dir", type=Path, default=None)
    parser.add_argument("--mapping", type=Path, default=None)
    parser.add_argument("--tol", type=float, default=DEFAULT_TOL)
    parser.add_argument("--strict", action="store_true", help="Fail if any PENDING or TODO tag remains")
    parser.add_argument("--json", action="store_true", help="Print full structured report as JSON")
    try:
        args, unknown = parser.parse_known_args(argv)
        if unknown:
            parser.print_usage(sys.stderr)
            return 1
        result = run_report_check(
            args.root,
            report_paths=args.reports,
            results_dir=args.results_dir,
            mapping_path=args.mapping,
            tol=args.tol,
            strict=args.strict,
        )
    except (argparse.ArgumentError, OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Cannot check report numbers: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))
    else:
        p = result["pending"]
        img = result["images"]
        rec = result["reconciliation"]
        print(
            f"Report check {result['overall_status']} "
            f"(strict={result['strict']}, pending={p['total']} "
            f"[VAL={p['by_group']['VAL']}, TEST={p['by_group']['TEST']}, other={p['by_group']['other']}], "
            f"images_broken={img['broken_count']}, mismatches={rec['mismatch_count']}, results={rec['status']})"
        )
        for issue in result["blocking_issues"]:
            print(f"BLOCK {issue}")
        for warning in result["warnings"]:
            print(f"WARN {warning}")
        for item in img["broken"]:
            print(f"BROKEN_IMAGE {item['file']}:{item['line_number']} {item['target']}")
        for mm in rec["mismatches"]:
            print(
                f"MISMATCH {mm['file']}:{mm['line_number']} {mm['id']} "
                f"report={mm['actual']} expected={mm['expected']} diff={mm['diff']}"
            )
    return 0 if result["overall_status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
