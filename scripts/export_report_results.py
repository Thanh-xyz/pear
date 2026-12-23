"""Export existing eval artifacts, without computing or selecting report metrics.

Usage::

    .venv/bin/python scripts/export_report_results.py --input-dir eval/results
    .venv/bin/python scripts/export_report_results.py \
        --input val_results=path/to/val.json --input test_results=path/to/test.csv

Defaults are conventional paths, NOT a claim that held-out results exist. Explicit
--input NAME=PATH entries replace the defaults. JSON accepts a record object or a
list of record objects; nested objects are flattened with dotted column names,
while arrays remain JSON cells. CSV cells are copied as strings (including IDs,
NA-like text and mathematical notation). No rounding, unit conversion, baseline
ratios, threshold selection or inference is performed. Blank cells remain unknown.
export_status=available means readable artifact, not scientific validation.
Missing/empty inputs produce a pending row; malformed inputs fail before writing.
"""
from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
import csv
import hashlib
from io import StringIO
import json
from pathlib import Path
import re

import pandas as pd


DEFAULT_INPUTS = {
    "val_results": "val_results.json",
    "test_results": "test_results.json",
    "router_comparison": "router_comparison.csv",
    "pareto_frontier": "pareto_frontier.csv",
    "ablation_train_size": "ablation_train_size.csv",
    "ablation_features": "ablation_features.csv",
    "ablation_tier_count": "ablation_tier_count.csv",
    "ablation_loso": "ablation_loso.csv",
    "ablation_price_sensitivity": "ablation_price_sensitivity.csv",
    "cache_eval_results": "cache_eval_results.csv",
}
PROVENANCE = ("source_path", "input_sha256", "export_status", "export_reason")


class _JsonNumber(str):
    """A numeric token supplied only by the JSON parser, not a JSON string."""


def _json_cell(value):
    """Serialize arrays losslessly, including numbers in nested containers."""
    if isinstance(value, _JsonNumber):
        return str(value)
    if isinstance(value, list):
        return "[" + ", ".join(_json_cell(item) for item in value) + "]"
    if isinstance(value, dict):
        return "{" + ", ".join(
            json.dumps(key, ensure_ascii=False) + ": " + _json_cell(item)
            for key, item in value.items()
        ) + "}"
    return json.dumps(value, ensure_ascii=False)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _nonfinite(value):
    raise ValueError(f"Nonfinite JSON value: {value}")


def _flatten(record, prefix=""):
    result = {}
    for key, value in record.items():
        name = f"{prefix}.{key}" if prefix else key
        fields = _flatten(value, name) if isinstance(value, dict) else {
            name: _json_cell(value) if isinstance(value, list) else value
        }
        if result.keys() & fields.keys():
            raise ValueError("Ambiguous flattened JSON columns")
        result.update(fields)
    return result


def _read_frame(path: Path, raw: bytes) -> pd.DataFrame:
    text = raw.decode("utf-8-sig")
    if path.suffix.lower() == ".csv":
        rows = list(csv.reader(StringIO(text), strict=True))
        if not rows:
            return pd.DataFrame()
        header, *records = rows
        if len(set(header)) != len(header) or any(not x for x in header):
            raise ValueError("CSV columns must be nonempty and unique")
        if any(len(row) != len(header) for row in records):
            raise ValueError("Ragged CSV records")
        return pd.DataFrame(records, columns=header, dtype=str)
    if path.suffix.lower() != ".json":
        raise ValueError("Only JSON and CSV inputs are supported")
    data = json.loads(text, object_pairs_hook=_unique_object,
                      parse_constant=_nonfinite, parse_int=_JsonNumber, parse_float=_JsonNumber)
    records = [data] if isinstance(data, dict) else data
    if not isinstance(records, list) or any(not isinstance(x, dict) for x in records):
        raise ValueError("JSON must contain an object or a list of objects")
    return pd.DataFrame([_flatten(row) for row in records])


def export_results(inputs: Mapping[str, Path], output_dir: Path = Path("report/results")) -> dict:
    """Validate all inputs before writing one CSV per explicitly named table.

    The SHA-256 covers exactly the bytes parsed, not a re-read of the file.
    Missing-file hashes are blank; empty existing files retain their true hash.
    Existing export tables are refreshed, but input artifacts cannot be targets.
    """
    if not inputs:
        raise ValueError("At least one expected input is required")
    output_dir = Path(output_dir)
    paths = {name: Path(path) for name, path in inputs.items()}
    if any(not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", name)
           for name in paths):
        raise ValueError("Unsafe table name")
    targets = {name: output_dir / f"{name}.csv" for name in paths}
    if {p.resolve() for p in paths.values()} & {p.resolve() for p in targets.values()}:
        raise ValueError("Export would overwrite an input")
    prepared = {}
    for name, path in paths.items():
        digest, reason = "", ""
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            frame, reason = pd.DataFrame(), "missing_input"
        else:
            digest = hashlib.sha256(raw).hexdigest()
            frame = _read_frame(path, raw)
            if frame.empty:
                reason = "empty_input"
        if set(PROVENANCE) & set(frame.columns):
            raise ValueError(f"Reserved provenance column in {path}")
        if frame.empty:
            frame = pd.DataFrame([dict.fromkeys(frame.columns, "")])
        frame["source_path"] = str(path)
        frame["input_sha256"] = digest
        frame["export_status"] = "pending" if reason else "available"
        frame["export_reason"] = reason
        prepared[name] = frame
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, frame in prepared.items():
        frame.to_csv(targets[name], index=False, encoding="utf-8", lineterminator="\n")
    return targets


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input-dir", type=Path, default=Path("eval/results"))
    parser.add_argument("--output-dir", type=Path, default=Path("report/results"))
    parser.add_argument("--input", action="append", metavar="NAME=PATH",
                        help="Explicit expected table (repeatable; replaces defaults)")
    args = parser.parse_args(argv)
    inputs = {}
    if args.input:
        for item in args.input:
            name, sep, path = item.partition("=")
            if not sep or not path or name in inputs:
                parser.error("--input requires unique NAME=PATH entries")
            inputs[name] = Path(path)
    else:
        inputs = {name: args.input_dir / path for name, path in DEFAULT_INPUTS.items()}
    try:
        export_results(inputs, args.output_dir)
    except (OSError, ValueError, csv.Error) as exc:
        parser.exit(2, f"Export failed: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
