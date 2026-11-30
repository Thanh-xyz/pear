"""Build a new offline dataset version from verified pinned source snapshots.

    python -m scripts.build_dataset --version <new-version>

Legacy data/processed/dataset.jsonl is never overwritten. Untranslated MATH is
retained in staging, deferred from the Vietnamese dataset; no API is called.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from src.data_adapters import normalize_snapshots
from src.data_quality import QualityError, export_dataset, load_corrections, prepare_dataset
from src.data_sources import ROOT, SnapshotError
from src.math_translation import ingest_translations
from src.reporting import new_report_run


def build_dataset(cfg: dict, *, corrections: list[dict], sources=None, raw_root=None, translation_files=None) -> dict:
    """Shared notebook/CLI entry point; pure offline reader, no export side effect."""
    staging, findings = normalize_snapshots(cfg, raw_root=raw_root)
    inputs = None
    if translation_files is not None:
        staging, findings, inputs = ingest_translations(staging, findings, *translation_files)
    bundle = prepare_dataset(staging, findings, corrections, source_quotas={source: item.get("n") for source, item in cfg["sources"].items()},
                           split_ratios=cfg["split"], seed=cfg.get("seed", 42), sources=sources)
    if inputs is not None:
        bundle["translation_inputs"] = inputs
    return bundle


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", type=Path, default=ROOT / "configs/data.yaml")
    ap.add_argument("--sources", nargs="+", default=None)
    ap.add_argument("--raw-root", type=Path, default=None)
    ap.add_argument("--corrections", type=Path, default=ROOT / "configs/data_corrections.jsonl")
    ap.add_argument("--version", default=None)
    ap.add_argument("--output", "--out", type=Path, default=None, help="New version directory; never an existing dataset file")
    ap.add_argument("--translation-batch", type=Path)
    ap.add_argument("--translation-responses", type=Path)
    ap.add_argument("--translation-reviews", type=Path)
    args = ap.parse_args(argv)
    translation_files = (args.translation_batch, args.translation_responses, args.translation_reviews)
    if any(translation_files) and not all(translation_files):
        ap.error("Translation batch, responses and reviews must be supplied together")
    if args.version is not None and (not args.version or args.version in {".", ".."} or Path(args.version).name != args.version):
        ap.error("--version must be one directory name")
    try:
        cfg = yaml.safe_load(args.config.read_text(encoding="utf-8"))
        if not isinstance(cfg, dict):
            raise QualityError("Config must be a mapping")
        corrections = load_corrections(args.corrections)
        version = args.version or new_report_run("snapshot-dataset").run_id
        output = args.output or ROOT / "data/processed/versions" / version
        if output.exists() or output.is_symlink():
            raise QualityError("Output exists; choose a new version directory")
        options = {"translation_files": translation_files} if all(translation_files) else {}
        bundle = build_dataset(cfg, corrections=corrections, sources=args.sources, raw_root=args.raw_root, **options)
        manifest = export_dataset(bundle, output, cfg=cfg, corrections_path=args.corrections)
    except (QualityError, SnapshotError, OSError, ValueError, KeyError, yaml.YAMLError) as error:
        print(json.dumps({"status": "FAIL", "error": str(error)}, ensure_ascii=False))
        return 1
    print(json.dumps({"status": "PASS", "output": str(output), "version": manifest["version"], "summary": manifest["summary"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
