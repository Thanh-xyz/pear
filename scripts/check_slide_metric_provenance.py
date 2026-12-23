"""Read-only explicit slide-to-CSV bindings; PASS is never official certification."""

from __future__ import annotations

import argparse
import csv
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN, ROUND_HALF_UP, localcontext
import hashlib
import io
import json
import os
from pathlib import Path

import pandas as pd

if __package__ in (None, ""):
    from check_result_evidence import _open, _pairs
else:
    from .check_result_evidence import _open, _pairs


ROUNDING = {"half_even": ROUND_HALF_EVEN, "half_up": ROUND_HALF_UP}
KINDS = {"synthetic", "diagnostic", "official", "unknown"}


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _number(value):
    # Strings only: avoid JSON binary-float rounding and implicit missing -> zero.
    if not _text(value) or len(value) > 200 or value != value.strip():
        raise ValueError("missing_or_invalid_number")
    try:
        number = Decimal(value)
    except InvalidOperation:
        raise ValueError("missing_or_invalid_number") from None
    if (not number.is_finite() or abs(number.as_tuple().exponent) > 100
            or abs(number.adjusted()) > 100 or "_" in value):
        raise ValueError("missing_or_invalid_number")
    return number


def _open_root(root):
    """Pin every root component without following links; caller owns the fd.

    Do not resolve or normalize away ``link/..``: that link must be rejected
    before any manifest or CSV is opened, even if the final root is real.
    """
    path = Path(root)
    if not path.is_absolute():
        path = Path.cwd() / path
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory = os.open('/', flags)
    try:
        for part in path.parts[1:]:
            child = os.open(part, flags, dir_fd=directory)
            os.close(directory)
            directory = child
        return directory
    except BaseException:
        os.close(directory)
        raise


def validate_manifest(root, manifest):
    """Read only explicitly bound local files. Inventory coverage is declaration-only.

    Both manifest and CSV use the existing evidence gate's no-symlink/root-safe
    opener. CSV values/row keys remain strings. No prose numbers are extracted.
    """
    output = {"status": "FAIL", "official_verification": "not_performed",
              "coverage_basis": "declared_slide_ids_only_not_prose_audit",
              "checks": [], "findings": [], "uncovered_slide_ids": []}
    fd = None
    try:
        fd = _open_root(root)
        with _open(fd, manifest) as stream:
            data = json.load(stream, object_pairs_hook=_pairs)
        if (not isinstance(data, dict) or set(data) != {"version", "slide_ids", "claims"}
                or type(data["version"]) is not int or data["version"] != 1
                or not isinstance(data["slide_ids"], list) or not data["slide_ids"]
                or not all(_text(s) for s in data["slide_ids"])
                or len(set(data["slide_ids"])) != len(data["slide_ids"])
                or not isinstance(data["claims"], list) or not data["claims"]):
            raise ValueError("invalid_manifest_schema")
        seen, covered = set(), set()
        for index, claim in enumerate(data["claims"]):
            check = {"index": index, "status": "FAIL"}
            output["checks"].append(check)
            try:
                fields = {"claim_id", "slide_id", "metric", "unit", "row", "source",
                          "display_value", "rounding", "evidence_kind"}
                if (not isinstance(claim, dict) or set(claim) != fields
                        or not all(_text(claim[k]) for k in fields - {"row", "rounding"})
                        or claim["slide_id"] not in data["slide_ids"]
                        or claim["evidence_kind"] not in KINDS):
                    raise ValueError("invalid_claim_schema")
                check.update({k: claim[k] for k in fields - {"row", "rounding"}})
                check["row"] = claim["row"]
                if claim["claim_id"] in seen:
                    raise ValueError("duplicate_claim_id")
                seen.add(claim["claim_id"])
                selector, rounding = claim["row"], claim["rounding"]
                if (not isinstance(selector, dict) or not selector
                        or not all(_text(k) and _text(v) for k, v in selector.items())):
                    raise ValueError("invalid_row_identity")
                if (not isinstance(rounding, dict) or set(rounding) != {"mode", "decimals"}
                        or not isinstance(rounding["mode"], str)
                        or rounding["mode"] not in ROUNDING
                        or type(rounding["decimals"]) is not int
                        or not 0 <= rounding["decimals"] <= 30):
                    raise ValueError("invalid_rounding")
                if not claim["source"].endswith(".csv"):
                    raise ValueError("source_must_be_csv")
                with _open(fd, claim["source"]) as stream:
                    raw = stream.read()
                check["source_sha256"] = hashlib.sha256(raw).hexdigest()
                text = raw.decode("utf-8-sig")
                records = list(csv.reader(io.StringIO(text), strict=True))
                if (not records or not records[0] or any(not _text(h) for h in records[0])
                        or len(set(records[0])) != len(records[0])
                        or any(len(r) != len(records[0]) for r in records[1:])):
                    raise ValueError("invalid_csv_shape_or_headers")
                frame = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False,
                                    skip_blank_lines=False)
                required = set(selector) | {claim["metric"], "unit", "evidence_kind"}
                if not required.issubset(frame.columns):
                    raise ValueError("missing_metric_or_identity_or_metadata_column")
                matches = frame.loc[(frame[list(selector)] == pd.Series(selector)).all(axis=1)]
                if len(matches) != 1:
                    raise ValueError("source_row_missing" if matches.empty else "source_row_duplicate")
                row = matches.iloc[0]
                # Physical CSV record, header is record 1 (not a prose line number).
                check["source_record"] = int(matches.index[0]) + 2
                if row["unit"] != claim["unit"] or row["unit"].lower() in {"unknown", "null"}:
                    raise ValueError("unit_mismatch_or_unknown")
                check["source_evidence_kind"] = row["evidence_kind"]
                if row["evidence_kind"] != claim["evidence_kind"]:
                    raise ValueError("evidence_kind_mismatch")
                value = _number(row[claim["metric"]])
                _number(claim["display_value"])
                with localcontext() as context:
                    context.prec = 256
                    rounded = value.quantize(Decimal(1).scaleb(-rounding["decimals"]),
                                             rounding=ROUNDING[rounding["mode"]])
                    expected = format(rounded, f'.{rounding["decimals"]}f')
                check.update(source_value=str(value), expected_display=expected,
                             rounding=rounding)
                if expected != claim["display_value"]:
                    raise ValueError("display_value_mismatch")
                check["status"] = "PASS"
                covered.add(claim["slide_id"])
            except (OSError, ValueError, UnicodeError, csv.Error, InvalidOperation) as exc:
                # Do not expose file bodies or filesystem error messages.
                code = str(exc) if type(exc) is ValueError else "unreadable_or_invalid_source"
                check["reason"] = code
                output["findings"].append({"index": index, "code": code})
        output["uncovered_slide_ids"] = [s for s in data["slide_ids"] if s not in covered]
        output["status"] = ("FAIL" if output["findings"] else
                            "WARN" if output["uncovered_slide_ids"] else "PASS")
    except (OSError, ValueError, UnicodeError, RecursionError):
        output["findings"].append({"code": "unreadable_or_invalid_manifest"})
    finally:
        if fd is not None:
            os.close(fd)
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True)
    parser.add_argument("--manifest", required=True, help="Path relative to root")
    args = parser.parse_args(argv)
    result = validate_manifest(args.root, args.manifest)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return {"PASS": 0, "WARN": 2, "FAIL": 1}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
