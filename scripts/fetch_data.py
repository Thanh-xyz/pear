"""Download or verify immutable raw source snapshots; no .env/model API access.

    python -m scripts.fetch_data --sources vimathqa vigsm8k vnhsge math_vi --json
    python -m scripts.fetch_data --verify-only --json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from src.data_sources import ROOT, MAX_BYTES, SHA, SnapshotError, file_sha256, snapshot_source, verify_snapshot


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "configs/data.yaml")
    parser.add_argument("--sources", nargs="+", default=None)
    parser.add_argument("--raw-root", type=Path, default=None)
    parser.add_argument("--max-bytes", type=int, default=MAX_BYTES, help="Total selected source-file bytes across this invocation")
    parser.add_argument("--verify-only", action="store_true", help="Offline, no network or writes")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    results = []
    name = None
    try:
        cfg = yaml.safe_load(args.config.read_text(encoding="utf-8"))
        names = args.sources or list(cfg["sources"])
        if not names or len(names) != len(set(names)) or any(name not in cfg["sources"] for name in names):
            raise SnapshotError("Unknown or duplicate requested source")
        raw_root = args.raw_root or Path(cfg.get("snapshots", {}).get("root", "data/raw"))
        if not raw_root.is_absolute():
            raw_root = ROOT / raw_root
        remaining = args.max_bytes
        for name in names:
            source_cfg = cfg["sources"][name]
            if args.verify_only:
                revision = source_cfg.get("revision", "")
                if not isinstance(revision, str) or not SHA.fullmatch(revision):
                    raise SnapshotError("Offline verification requires configured full revision SHA")
                result = verify_snapshot(raw_root / name / revision, source=name, cfg=source_cfg)
            else:
                result = snapshot_source(name, source_cfg, raw_root=raw_root, max_bytes=remaining)
                manifest = json.loads((raw_root / name / result["revision"] / "manifest.json").read_text())
                remaining -= manifest["download_bytes"]
            results.append(result)
        output = {"status": "PASS" if all(item["status"] == "PASS" for item in results) else "FAIL",
                  "scope": "raw_integrity_only", "config_sha256": file_sha256(args.config),
                  "verify_only": args.verify_only, "snapshots": results}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        output = {"status": "FAIL", "scope": "raw_integrity_only", "snapshots": results,
                  "failed_source": name if name in {"vimathqa", "vigsm8k", "vnhsge", "math_vi"} else None,
                  "error_class": type(exc).__name__,
                  "error": "Snapshot operation failed; inspect source availability/config/byte cap and existing integrity without overwriting snapshots"}
    if args.json:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        print(f"{output['status']} | raw snapshots only; no content QA")
        for item in output.get("snapshots", []):
            print(f"{item['source']}: {item['status']}, rows={item['num_rows']}, revision={item['revision']}")
        if "error" in output:
            print(output["error"])
    return 0 if output["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
