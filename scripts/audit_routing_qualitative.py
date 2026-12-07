"""Read-only qualitative examples or an exclusive new artifact directory."""
import argparse
import json
from pathlib import Path

from src.routing_qualitative import prepare_qualitative_packet, build_qualitative_audit


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--audit-sha256", required=True)
    parser.add_argument("--observations", type=Path)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args(argv)
    if args.output_dir and args.output_dir.exists():
        raise ValueError("Refusing to overwrite output directory")
    packet = prepare_qualitative_packet(args.audit, args.audit_sha256)
    observations = json.loads(args.observations.read_text()) if args.observations else None
    audit, tables = build_qualitative_audit(packet, observations)
    text = json.dumps(audit, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.output_dir:
        args.output_dir.mkdir(parents=True, exist_ok=False)
        (args.output_dir / "packet.json").write_text(json.dumps(packet, ensure_ascii=False, indent=2) + "\n")
        (args.output_dir / "audit.json").write_text(text)
        for name, table in tables.items():
            table.to_csv(args.output_dir / (name + ".csv"), index=False)
        print(json.dumps({"selected_rows": audit["selected_rows"], "observed_rows": audit["observed_rows"]}))
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
