"""From repo root: PYTHONPATH=. .venv/bin/python <path>/guard_collect.py run ...

Only protects this entry point. Keep the original registry ACTIVE for exports.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


HELDOUT_KEY = '96c4a0108029326df9c9b97bb2d747c7f90fdb1ec70d84becaf02ff88b40198f'


def _dispatch(argv):
    from scripts.collect_labels_extended import main
    return main(argv)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('command', choices=['run', 'export'])
    parser.add_argument('--job', required=True, type=Path, action='append')
    for option in ('proof', 'proof-sha256', 'free-evidence', 'free-sha256', 'max-ids', 'deadline-seconds'):
        parser.add_argument('--' + option)
    args = vars(parser.parse_args(argv))
    jobs = args.pop('job')
    if len(jobs) != 1:
        parser.error('exactly one --job required')
    job = jobs[0].resolve(strict=True)
    if args.pop('command') == 'export':
        if any(value is not None for value in args.values()):
            parser.error('export accepts only --job')
        from src.resumable_collection import export_collection
        print(json.dumps(export_collection(job)))
        return 0

    plan = json.loads((job / 'plan.json').read_text())
    if plan.get('job_key') != HELDOUT_KEY or plan.get('splits') != ['val', 'test']:
        raise PermissionError('collection_refused_export_only: only heldout-v1 may run')
    options = [f"--{key.replace('_', '-')}={value}" for key, value in args.items() if value is not None]
    return _dispatch(['run', f'--job={job}', *options])


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except PermissionError as exc:
        raise SystemExit(str(exc)) from exc
