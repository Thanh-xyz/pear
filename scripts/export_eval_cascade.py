"""One-command CLI to export cascade labels and run read-only evaluation.

Reuses ``export_cascade`` from ``scripts/collect_cascade.py`` and
``summarize`` / ``markdown`` from ``scripts/eval_cascade.py`` without
modifying either module or calling any external model API.
"""
import argparse
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.collect_cascade import export_cascade
from scripts.eval_cascade import markdown, summarize
from src.collection_ledger import LedgerBlocked, _digest

DEFAULT_REGISTRY = Path('data/processed/label-collection-cascade-registry.json')


def _read_ledger_usage(ledger_path: Path) -> tuple[int | None, float | None]:
    """Read total HTTP count and modeled cost (USD) from a closed ledger."""
    if not ledger_path.exists():
        return None, None
    if any(Path(str(ledger_path) + suffix).exists() for suffix in ('-wal', '-journal')):
        return None, None
    uri = ledger_path.resolve().as_uri() + '?mode=ro&immutable=1'
    with closing(sqlite3.connect(uri, uri=True)) as db:
        rows = db.execute('SELECT cost_usd FROM http').fetchall()
    http_count = len(rows)
    if http_count == 0:
        return 0, None
    total_cost = sum((Decimal(row[0]) for row in rows), Decimal(0))
    return http_count, float(total_cost)


def _format_summary(report: dict, out_dir: Path, sha256_hex: str, md_text: str) -> str:
    """Build a concise stdout summary reusing eval_cascade.markdown."""
    lines = [md_text.rstrip('\n')]
    skipped_total = sum(c['skipped_cascade'] for c in report['tiers'].values())
    acc_reason = report['accuracy_reason'] or 'ok'
    http_str = 'N/A' if report.get('http') is None else str(report['http'])
    cost = report.get('modeled_cost_reserved_usd')
    cost_str = 'N/A' if cost is None else f'${cost:.6f}'
    lines.extend([
        '',
        f'SHA-256: {sha256_hex}',
        f'Out dir: {out_dir}',
        f'Accuracy reason: {acc_reason}',
        f'Skipped_cascade (tiers): {skipped_total} | IDs with skips: {len(report["skipped_by_id"])}',
        f'Unknown_review: {report["unknown_review"]} | Incomplete: {report["incomplete"]}',
        f'HTTP total: {http_str} | Modeled cost (USD): {cost_str}',
    ])
    return '\n'.join(lines)


def _print_dry_run(job_dir: Path, registry: Path, out_dir: Path | None) -> None:
    target_dir = out_dir or (job_dir / 'exports' / 'cascade' / '<sha256>')
    plan_path = job_dir / 'plan.json'
    ledger_path = job_dir / 'ledger.sqlite'
    lines = [
        '[dry-run] No files will be written and no ledger lock will be modified.',
        f'[dry-run] Job dir: {job_dir} (plan.json exists={plan_path.exists()}, ledger.sqlite exists={ledger_path.exists()})',
        f'[dry-run] Registry: {registry} (exists={registry.exists()})',
        '[dry-run] Step 1: Call export_cascade(job_dir, registry) -> labels-cascade.jsonl + SHA-256',
        '[dry-run] Step 2: Evaluate exported rows with eval_cascade.summarize & eval_cascade.markdown',
        f'[dry-run] Step 3: Write labels-cascade.jsonl, labels-cascade.jsonl.sha256, eval-cascade.json, eval-cascade.md to {target_dir}',
        '[dry-run] Step 4: Print summary table (assigned by split, accuracy + reason, skipped_cascade, unknown_review, HTTP/cost)',
    ]
    print('\n'.join(lines))


def run_export_eval(job_dir: Path, registry: Path, out_dir: Path | None = None,
                    dry_run: bool = False) -> int:
    """Export cascade labels, run evaluation, and write outputs unless dry_run."""
    if dry_run:
        _print_dry_run(job_dir, registry, out_dir)
        return 0

    try:
        exported = export_cascade(job_dir, registry)
    except LedgerBlocked as exc:
        reason = str(exc)
        if 'collection_locked' in reason:
            hint = 'Ledger dang bi khoa boi tien trinh khac (vi du driver thu nhan). Hay cho driver dung roi chay lai.'
        else:
            hint = 'Kiem tra trang thai job cascade, registry hoac ledger truoc khi chay lai.'
        print(f'ERROR: LedgerBlocked ({reason}). {hint}', file=sys.stderr)
        return 2

    export_path = Path(exported['path'])
    body = export_path.read_bytes()
    digest = sha256(body).hexdigest()
    if digest != exported['sha256']:
        raise ValueError(f'Export SHA-256 mismatch: {digest} != {exported["sha256"]}')

    plan = json.loads((job_dir / 'plan.json').read_bytes())
    rows = [json.loads(line) for line in body.splitlines() if line.strip()]
    http_count, modeled_cost = _read_ledger_usage(job_dir / 'ledger.sqlite')

    report = summarize(rows, plan)
    report.update(
        plan_sha256=_digest(plan),
        input_sha256=digest,
        export_sha256=digest,
        http=http_count,
        modeled_cost_reserved_usd=modeled_cost,
    )

    target_dir = out_dir if out_dir is not None else export_path.parent
    target_dir.mkdir(parents=True, exist_ok=True)
    out_jsonl = target_dir / 'labels-cascade.jsonl'
    if out_jsonl.resolve() != export_path.resolve():
        out_jsonl.write_bytes(body)
    (target_dir / 'labels-cascade.jsonl.sha256').write_text(
        f'{digest}  labels-cascade.jsonl\n', encoding='utf-8'
    )
    (target_dir / 'eval-cascade.json').write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8'
    )
    md_text = '\n'.join(markdown(report)) + '\n'
    (target_dir / 'eval-cascade.md').write_text(md_text, encoding='utf-8')

    print(_format_summary(report, target_dir, digest, md_text))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job-dir', type=Path, required=True,
                        help='Path to the cascade collection job directory.')
    parser.add_argument('--registry', type=Path, default=DEFAULT_REGISTRY,
                        help='Path to the cascade collection registry JSON.')
    parser.add_argument('--out-dir', type=Path, default=None,
                        help='Directory to write labels-cascade.jsonl, .sha256, JSON, and Markdown.')
    parser.add_argument('--dry-run', action='store_true',
                        help='List planned actions without acquiring locks or writing files.')
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return run_export_eval(
        job_dir=args.job_dir,
        registry=args.registry,
        out_dir=args.out_dir,
        dry_run=args.dry_run,
    )


if __name__ == '__main__':
    raise SystemExit(main())
