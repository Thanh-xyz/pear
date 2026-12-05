"""Offline label readiness/export; missing responses never become routing label3."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

from src.config import data_cfg, path
from src.labeling import TIERS, build_labels, load_dataset, read_jsonl_strict
from src.multisource_labels import build_labels_from_manifest


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--responses-dir", type=Path,
                        help="Root containing <version>-<dataset-sha-prefix>/<tier>.jsonl")
    parser.add_argument("--scope-selection", type=Path,
                        help="Pinned selection JSON with dataset identity and selected_ids")
    parser.add_argument("--contract", type=Path, help="Explicit dataset/tier/model/config identities")
    parser.add_argument("--manual-review-ledger", type=Path,
                        help="Opt-in hash-bound review snapshot; raw logs remain unchanged")
    parser.add_argument("--response-sources-manifest", type=Path,
                        help="Hash-bound disjoint physical sources; preserves native record numbering")
    parser.add_argument("--apply-source-reviews", action="store_true",
                        help="Opt in to the per-source manual ledgers declared in the manifest")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check-only", action="store_true")
    mode.add_argument("--output", type=Path)
    parser.add_argument("--allow-incomplete", action="store_true")
    parser.add_argument("--summary-output", type=Path)
    args = parser.parse_args(argv)
    if args.response_sources_manifest and (args.responses_dir or args.manual_review_ledger):
        raise ValueError("Source manifest cannot be combined with a response root or single ledger")
    if args.apply_source_reviews and not args.response_sources_manifest:
        raise ValueError("Per-source reviews require a source manifest")
    if args.output and args.summary_output and args.output.resolve() == args.summary_output.resolve():
        raise ValueError("Label and summary outputs must be different files")
    if (args.output and args.output.exists()) or (args.summary_output and args.summary_output.exists()):
        raise ValueError("Refusing to overwrite label/summary output")
    frame, identity = load_dataset(args.data)
    scope = None
    if args.scope_selection:
        selection = json.loads(args.scope_selection.read_text())
        if any(selection.get(k) != v for k, v in identity.items()):
            raise ValueError("Scope selection differs from dataset identity")
        scope = selection.get("selected_ids")
        if not isinstance(scope, list):
            raise ValueError("Scope selection needs selected_ids")
        if set(scope) - set(frame["id"]):
            raise ValueError("Scope contains unknown dataset IDs")
        declared_split = selection.get("split")
        if declared_split not in (None, "all") and not frame.set_index("id").loc[scope, "split"].eq(declared_split).all():
            raise ValueError("Scope IDs differ from the declared split")
    contract = json.loads(args.contract.read_text()) if args.contract else None
    namespace = f"{identity['dataset_version']}-{identity['dataset_sha256'][:12]}"
    responses_root = args.responses_dir or path(data_cfg()["paths"]["responses_dir"])
    files = {tier: responses_root / namespace / f"{tier}.jsonl" for tier in TIERS}
    if args.response_sources_manifest:
        labels, summary, findings = build_labels_from_manifest(frame, identity,
            args.response_sources_manifest, contract=contract, scope_ids=scope,
            apply_manual=args.apply_source_reviews)
    else:
        responses = {tier: read_jsonl_strict(file) for tier, file in files.items()}
        labels, summary, findings = build_labels(frame, identity, responses, contract=contract, scope_ids=scope,
                                             manual_review_path=args.manual_review_ledger,
                                             response_paths=files if args.manual_review_ledger else None)
    summary.update(identity, mode="export" if args.output else "check_only",
                   response_files_present=({t: summary['per_tier'][t]['response_records'] > 0 for t in TIERS}
                       if args.response_sources_manifest else {t: p.exists() for t, p in files.items()}),
                   contract_sha256=sha256(args.contract.read_bytes()).hexdigest() if args.contract else None,
                   status="READY" if not summary["unknown_rows"] else "INCOMPLETE")
    if args.output:
        if summary["unknown_rows"] and not args.allow_incomplete:
            raise ValueError("Incomplete labels: use check-only or explicitly --allow-incomplete")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as output:
            output.write(labels.to_json(orient="records", lines=True, force_ascii=False))
        summary["output_sha256"] = sha256(args.output.read_bytes()).hexdigest()
    if args.summary_output:
        args.summary_output.parent.mkdir(parents=True, exist_ok=True)
        with args.summary_output.open("x", encoding="utf-8") as output:
            json.dump(dict(summary=summary, findings=findings), output, ensure_ascii=False, indent=2)
            output.write("\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["status"] == "READY" else 2


if __name__ == "__main__":
    raise SystemExit(main())
