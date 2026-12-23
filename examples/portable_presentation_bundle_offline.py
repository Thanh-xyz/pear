"""Create/read a tiny SYNTHETIC data bundle; stdlib only, no model/backend.

The reader and integrity/link validators stay in the repository environment.
This is not a self-contained application or an authenticity verifier.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


SYNTHETIC_ROWS = (
    {"id": "synthetic-001", "question": "SYNTHETIC: 2 + 3 = ?", "answer": "5"},
    {"id": "synthetic-002", "question": "SYNTHETIC: 4 + 1 = ?", "answer": "5"},
)
README = """# Synthetic presentation bundle

Only invented examples; not benchmark results, labels or real user data.
See the [guide](docs/guide.md#offline-scope), [examples](data/examples.json)
and [integrity manifest](manifest.json).
The reader and validators remain in the repo environment, not in this bundle.
SHA-256 checks accidental changes, not authenticity of a rewritten manifest.
"""
GUIDE = """# Offline scope

Two invented arithmetic examples, no inference, backend, downloads or network.
Return to the [README](../README.md) or open [examples](../data/examples.json).
This only rehearses moving offline preparation artifacts (week08:28,32,36).
It does not certify a clean clone, video, presentation or the full README.
"""


def create_bundle(destination: Path | str) -> Path:
    """Create a NEW directory from literal synthetic content, never copy repo data.

    Refuse an existing destination rather than merge with unrelated/private files.
    Manifest keys are relative POSIX paths; the manifest does not hash itself.
    """
    root = Path(destination).resolve()
    root.mkdir(parents=True, exist_ok=False)
    payloads = {
        "README.md": README,
        "docs/guide.md": GUIDE,
        "data/examples.json": json.dumps(
            {"synthetic": True, "usage": None, "cost_usd": None,
             "records": list(SYNTHETIC_ROWS)}, ensure_ascii=False, indent=2) + "\n",
    }
    manifest = {}
    for name, text in payloads.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        data = text.encode("utf-8")
        path.write_bytes(data)
        manifest[name] = hashlib.sha256(data).hexdigest()
    (root / "manifest.json").write_text(
        json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return root


def read_bundle(bundle_root: Path | str) -> dict:
    """Read the fixed data file relative to explicit bundle root, not repo cwd.

    This is a data reader, NOT an integrity/security check. Run the existing
    bundle validator first; do not use this example to ingest untrusted bundles.
    """
    return json.loads((Path(bundle_root) / "data/examples.json").read_text(encoding="utf-8"))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "read"))
    parser.add_argument("--bundle-root", required=True, type=Path)
    args = parser.parse_args(argv)
    if args.action == "create":
        print(create_bundle(args.bundle_root))
    else:
        print(json.dumps(read_bundle(args.bundle_root), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
