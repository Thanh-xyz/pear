"""Write a new offline diagnostic audit directory; never overwrite evidence."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from src.routing_eda import build_routing_eda


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope-contract", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args(argv)
    if args.output_dir and args.output_dir.exists():
        raise ValueError("Refusing to overwrite diagnostic output directory")
    audit, tables = build_routing_eda(args.scope_contract)
    text = json.dumps(audit, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.output_dir:
        args.output_dir.mkdir(parents=True, exist_ok=False)
        path = args.output_dir / "audit.json"
        with path.open("x", encoding="utf-8") as stream:
            stream.write(text)
        for name, frame in tables.items():
            with (args.output_dir / (name + ".csv")).open("x", encoding="utf-8") as stream:
                frame.to_csv(stream, index=False)
        print(json.dumps({"status": audit["status"], "scope_rows": audit["scope_rows"],
                          "audit_sha256": sha256(path.read_bytes()).hexdigest(),
                          "table_rows": audit["table_rows"], "output_dir": str(args.output_dir)}))
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
