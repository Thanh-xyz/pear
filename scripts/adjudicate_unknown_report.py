"""Read-only report: second-pass `adjudicate-v1` verdicts for ledger `unknown_review` slots.

Opens the cascade ledger read-only, never writes to it, never edits runtime-pinned files.
Every row is `review_status=not_reviewed`; a verdict is only a proposal for a human.
Gold is the labeling job's own gold (this is label review, not model training).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.answer_adjudicate import VERSION, adjudicate  # noqa: E402
from src.answer_extract import grade_detailed  # noqa: E402


def build_rows(ledger: Path) -> list[dict]:
    uri = f"file:{ledger}?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    sql = ("SELECT s.slot_key, a.response FROM slots s JOIN attempts a ON a.slot_key=s.slot_key "
           "WHERE s.status='unknown_review' AND a.state='complete' ORDER BY s.position, a.created_at")
    latest: dict[str, dict] = {}
    for slot_key, raw in db.execute(sql):
        try:
            latest[slot_key] = json.loads(raw)
        except (TypeError, ValueError):
            continue
    rows = []
    for slot_key, resp in latest.items():
        text = resp.get("text") if isinstance(resp.get("text"), str) else ""
        gold, atype = str(resp.get("gold", "")), str(resp.get("answer_type", ""))
        detail = grade_detailed(text, gold, atype) if text.strip() else {}
        candidate = detail.get("candidate")
        verdict = adjudicate(candidate, gold, atype) if candidate else None
        rows.append({
            "id": resp.get("id"), "slot_key": slot_key, "split": resp.get("split"),
            "tier": resp.get("tier"), "source": resp.get("source"), "answer_type": atype,
            "gold": gold, "candidate": candidate, "strict_status": detail.get("status"),
            "verdict": verdict, "rule_version": VERSION,
            "response_text_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "manual_proposed_correct": None, "review_status": "not_reviewed",
        })
    return rows


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ledger", type=Path, default=ROOT / "data/responses/resumable-labels-cascade-v1/ledger.sqlite")
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args(argv)
    rows = build_rows(args.ledger)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    by = Counter((r["split"], r["tier"], {True: "đúng", False: "sai", None: "chưa kết luận"}[r["verdict"]]) for r in rows)
    for key in sorted(by, key=str):
        print(key, by[key])
    print("rows", len(rows), "sha256", hashlib.sha256(args.output.read_bytes()).hexdigest())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
