"""Propose or apply hash-bound MANUAL grades to cascade ledger slots left in `unknown_review`.

Only rows with a boolean ``proposed_correct`` are applied; ``null`` rows stay untouched.
`propose` is read-only and prints the exact slot transitions plus the proposal sha256.
`apply` needs that sha256, backs the ledger up first, verifies every precondition
(slot still `unknown_review`/`ungraded_<tier>`, response text hash unchanged) and then
writes all transitions in ONE transaction under the ledger lock. Any mismatch aborts
with nothing written.

Transitions for a graded slot ``X/<tier>`` with value v:
  X/<tier>            unknown_review -> complete, reason ``correct_<tier>=<v>`` (same as the normal path)
  later tiers of X    unknown_review(``ungraded_<tier>``) -> skipped_cascade ``correct_<tier>`` if v
                      else -> pending (reason NULL) so the driver continues up the cascade.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.collection_ledger import DEFAULT_REGISTRY, Ledger  # noqa: E402

TIERS = ("local", "flash", "pro")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def plan_transitions(db: sqlite3.Connection, proposal: list[dict], hashes: dict[str, str],
                     skip_applied: bool = False) -> list[dict]:
    """Verify preconditions against `db` and return the list of slot transitions."""
    out, seen = [], set()
    for row in proposal:
        value = row.get("proposed_correct")
        if type(value) is not bool:
            continue
        key, tier = row["slot_key"], row["tier"]
        ident = key.rsplit("/", 1)[0]
        if key in seen or key != f"{ident}/{tier}" or tier not in TIERS:
            raise ValueError(f"bad_or_duplicate_row:{key}")
        seen.add(key)
        slot = tuple(db.execute("SELECT status,reason FROM slots WHERE slot_key=?", (key,)).fetchone() or ())
        if skip_applied and slot == ("complete", f"correct_{tier}={int(value)}"):
            continue
        if slot != ("unknown_review", f"ungraded_{tier}"):
            raise ValueError(f"precondition_failed:{key}:{slot}")
        attempt = db.execute(
            "SELECT response FROM attempts WHERE slot_key=? AND state='complete' "
            "ORDER BY created_at DESC LIMIT 1", (key,)).fetchone()
        text = json.loads(attempt[0]).get("text") if attempt else None
        text = text if isinstance(text, str) else ""
        if hashlib.sha256(text.encode()).hexdigest() != hashes.get(key):
            raise ValueError(f"response_hash_mismatch:{key}")
        steps = [dict(slot_key=key, before=list(slot), after=["complete", f"correct_{tier}={int(value)}"])]
        for later in TIERS[TIERS.index(tier) + 1:]:
            lkey = f"{ident}/{later}"
            lslot = tuple(db.execute("SELECT status,reason FROM slots WHERE slot_key=?", (lkey,)).fetchone() or ())
            if lslot != ("unknown_review", f"ungraded_{tier}"):
                raise ValueError(f"downstream_precondition_failed:{lkey}:{lslot}")
            after = ["skipped_cascade", f"correct_{tier}"] if value else ["pending", None]
            steps.append(dict(slot_key=lkey, before=list(lslot), after=after))
        out.append(dict(slot_key=key, value=value, reason_vi=row.get("reason_vi"),
                        source=row.get("source_of_verdict"), steps=steps))
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=("propose", "apply"))
    p.add_argument("--job", type=Path, required=True)
    p.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    p.add_argument("--proposal", type=Path, required=True, help="unknown-review-proposal.jsonl")
    p.add_argument("--hashes", type=Path, required=True, help="adjudicate jsonl carrying response_text_sha256 per slot_key")
    p.add_argument("--sha256", help="sha256 of the proposal file (apply only)")
    p.add_argument("--skip-applied", action="store_true", help="skip rows already applied with the same value")
    p.add_argument("--overlay-out", type=Path, help="write hash-bound grade overlay for run_cascade --manual-grades")
    p.add_argument("--audit", type=Path, help="audit json output (apply only)")
    p.add_argument("--backup", type=Path, help="ledger backup path (apply only)")
    a = p.parse_args(argv)
    digest = _sha(a.proposal)
    proposal = _load(a.proposal)
    hashes = {r["slot_key"]: r["response_text_sha256"] for r in _load(a.hashes)}
    if a.overlay_out:
        overlay = {r["slot_key"]: {"value": r["proposed_correct"], "response_text_sha256": hashes[r["slot_key"]]}
                   for r in proposal if type(r.get("proposed_correct")) is bool}
        a.overlay_out.write_text(json.dumps(overlay, sort_keys=True, indent=1) + "\n", encoding="utf-8")
    ledger_path = a.job / "ledger.sqlite"
    if a.command == "propose":
        db = sqlite3.connect(f"file:{ledger_path}?mode=ro", uri=True)
        trans = plan_transitions(db, proposal, hashes, a.skip_applied)
        print(json.dumps(dict(proposal_sha256=digest, graded_slots=len(trans),
                              true=sum(t["value"] for t in trans),
                              false=sum(not t["value"] for t in trans),
                              slot_updates=sum(len(t["steps"]) for t in trans)), ensure_ascii=False))
        return 0
    if a.sha256 != digest:
        raise SystemExit("proposal_sha256_mismatch")
    if not a.audit or not a.backup:
        raise SystemExit("apply requires --audit and --backup")
    if a.backup.exists() or a.audit.exists():
        raise SystemExit("backup_or_audit_exists")
    with Ledger(a.job, registry_path=a.registry) as ledger:
        ledger.db.commit()
        trans = plan_transitions(ledger.db, proposal, hashes, a.skip_applied)
        a.backup.parent.mkdir(parents=True, exist_ok=True)
        dst = sqlite3.connect(a.backup)
        ledger.db.backup(dst)
        dst.close()
        before = {r[0]: (r[1], r[2]) for r in ledger.db.execute("SELECT slot_key,status,reason FROM slots")}
        with ledger.db:
            for t in trans:
                for s in t["steps"]:
                    ledger.db.execute("UPDATE slots SET status=?, reason=? WHERE slot_key=? AND status='unknown_review'",
                                      (*s["after"], s["slot_key"]))
        after = {r[0]: (r[1], r[2]) for r in ledger.db.execute("SELECT slot_key,status,reason FROM slots")}
        changed = {k for k in before if before[k] != after[k]}
        expected = {s["slot_key"] for t in trans for s in t["steps"]}
        if changed != expected:
            raise SystemExit(f"unexpected_changes:{len(changed ^ expected)}")
    audit = dict(proposal_sha256=digest, backup=str(a.backup), backup_sha256=_sha(a.backup),
                 graded_slots=len(trans), slot_updates=len(expected), transitions=trans)
    a.audit.parent.mkdir(parents=True, exist_ok=True)
    a.audit.write_text(json.dumps(audit, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(dict(applied=True, graded_slots=len(trans), slot_updates=len(expected),
                          audit=str(a.audit), backup_sha256=audit["backup_sha256"]), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
