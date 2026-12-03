"""Offline baseline replay/readiness. Never calls a model or exports labels."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

from src.baselines import baseline_report
from src.labeling import TIERS, load_dataset, read_jsonl_strict


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--contract", type=Path, required=True)
    p.add_argument("--responses-dir", type=Path, required=True)
    p.add_argument("--split", choices=["val", "test", "train"], default="val")
    p.add_argument("--scope-selection", type=Path)
    p.add_argument("--allow-train-pilot", action="store_true")
    p.add_argument("--check-only", action="store_true")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--summary-output", type=Path)
    args = p.parse_args(argv)
    if args.split == "train" and not (args.allow_train_pilot and args.scope_selection):
        p.error("Train requires --allow-train-pilot and a pinned --scope-selection")
    if args.allow_train_pilot and args.split != "train":
        p.error("--allow-train-pilot requires --split train")
    if args.summary_output and args.summary_output.exists():
        raise ValueError("Refusing to overwrite existing baseline summary")
    dataset, identity = load_dataset(args.data)
    scope = None
    if args.scope_selection:
        selection = json.loads(args.scope_selection.read_text())
        if any(selection.get(k) != v for k, v in identity.items()):
            raise ValueError("Scope selection differs from dataset identity")
        if selection.get("split") not in (None, args.split):
            raise ValueError("Scope selection split mismatch")
        scope = selection.get("selected_ids")
        if not isinstance(scope, list):
            raise ValueError("Scope selection needs selected_ids")
    contract = json.loads(args.contract.read_text())
    namespace = f"{identity['dataset_version']}-{identity['dataset_sha256'][:12]}"
    paths = {t: args.responses_dir / namespace / f"{t}.jsonl" for t in TIERS}
    responses = {t: read_jsonl_strict(file) for t, file in paths.items()}
    report = baseline_report(dataset, identity, responses, contract=contract, split=args.split,
                             scope_ids=scope, seed=args.seed, check_only=args.check_only)
    report.update(mode="check_only" if args.check_only else "offline_replay",
                  contract_sha256=sha256(args.contract.read_bytes()).hexdigest(),
                  scope_selection_sha256=(sha256(args.scope_selection.read_bytes()).hexdigest()
                                          if args.scope_selection else None),
                  response_files_present={t: path.exists() for t, path in paths.items()})
    if args.summary_output:
        args.summary_output.parent.mkdir(parents=True, exist_ok=True)
        with args.summary_output.open("x", encoding="utf-8") as file:
            json.dump(report, file, ensure_ascii=False, indent=2, allow_nan=False)
            file.write("\n")
    print(json.dumps(report, ensure_ascii=False, allow_nan=False))
    return 2 if report["status"] == "INCOMPLETE" else 0


if __name__ == "__main__":
    raise SystemExit(main())
