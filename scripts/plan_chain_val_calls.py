"""Offline logical call counts for a fresh run of the pinned AP9403 val panel."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path


PACKET = Path(__file__).resolve().parents[1] / 'data/processed/audits/2026-12-26/chain-hard-val'
MANIFEST_SHA256 = 'bc4751979bfb9fbe25a39783fcbee0d896d863555fcbc2da2cd6ff0f7891598d'


def validate_rows(rows):
    ids = set()
    counts = Counter()
    for row in rows:
        if not isinstance(row, dict) or row.get('split') != 'val':
            raise ValueError('invalid split: expected val')
        key = row.get('id')
        if not isinstance(key, str) or not key.strip() or key in ids:
            raise ValueError('invalid or duplicate id')
        ids.add(key)
        label = row.get('label')
        if type(label) is not int or label not in (2, 3):
            raise ValueError('invalid hard-val label')
        counts[str(label)] += 1
    return dict(counts)


def load_panel(directory):
    raw = (directory / 'manifest.json').read_bytes()
    if sha256(raw).hexdigest() != MANIFEST_SHA256:
        raise ValueError('manifest.json SHA-256 mismatch')
    manifest = json.loads(raw)
    # The pinned manifest authenticates the packet digest, not just its counts.
    questions = (directory / 'questions.jsonl').read_bytes()
    digest = sha256(questions).hexdigest()
    if digest != manifest['output_sha256']['questions.jsonl']:
        raise ValueError('questions.jsonl SHA-256 mismatch')
    counts = validate_rows(json.loads(line) for line in questions.splitlines())
    n = sum(counts.values())
    if manifest['split'] != 'val' or n != manifest['ids'] or counts != manifest['by_label']:
        raise ValueError('panel disagrees with AP9403 manifest')
    return {'packet': 'AP9403', 'split': 'val', 'questions': n, 'by_label': counts,
            'manifest_sha256': MANIFEST_SHA256, 'questions_sha256': digest}


def scenario(n, rounds):
    # Mirror run_chains defaults and chain.py trace names. Analyze runs only once.
    configs = {}
    total_steps = Counter()
    total_tiers = Counter()
    for config, steps in {
        'C0': {'solve_zero_shot': n},
        'C1': {'solve_cot': n},
        'C2': {'analyze': n, 'solve': n * rounds, 'verify': n * rounds},
        'C2-mix': {'analyze': n, 'solve': n * rounds, 'verify': n * rounds},
    }.items():
        tiers = Counter()
        step_tiers = {}
        for step, calls in steps.items():
            mixed_aux = config == 'C2-mix' and step in ('analyze', 'verify')
            tier = 'flash' if mixed_aux else 'pro'
            step_tiers[step] = tier
            tiers[tier] += calls
        configs[config] = {'by_step': steps, 'step_tiers': step_tiers,
                           'by_tier': dict(tiers), 'logical_calls': sum(steps.values())}
        total_steps.update(steps)
        total_tiers.update(tiers)
    return {'solve_verify_rounds': rounds, 'configs': configs,
            'by_step': dict(total_steps), 'by_tier': dict(total_tiers),
            'logical_calls': sum(total_steps.values()), 'tokens': None, 'cost_usd': None}


def plan(max_verify_retries=2, directory=PACKET):
    if type(max_verify_retries) is not int or max_verify_retries < 0:
        raise ValueError('max_verify_retries must be a nonnegative integer')
    panel = load_panel(directory)
    n = panel['questions']
    return {'panel': panel, 'max_verify_retries': max_verify_retries,
            'transport_retries_included': False, 'transport_attempts': None,
            'scenarios': {'verify_first_pass': scenario(n, 1),
                          'all_verify_retries': scenario(n, 1 + max_verify_retries)}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--max-verify-retries', type=int, default=2)
    args = parser.parse_args(argv)
    try:
        result = plan(args.max_verify_retries)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
