"""AP10102 checkpoint checker for the pinned AP9403 val cohort. No inference or regrading."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval import chain_eval
from scripts import plan_chain_val_calls as panel


CONFIGS = ('C0', 'C1', 'C2', 'C2-mix')


def _panel(directory):
    try:
        info = panel.load_panel(directory)
    except ValueError as exc:
        raise ValueError(f'AP10102: invalid val packet: {exc}') from exc
    raw = (directory / 'questions.jsonl').read_bytes()
    if (info.get('packet') != 'AP9403' or info.get('split') != 'val'
            or sha256(raw).hexdigest() != info['questions_sha256']
            or info['questions'] != 22 or info['by_label'] != {'2': 12, '3': 10}):
        raise ValueError('AP10102: expected the pinned AP9403 val cohort')
    questions = [json.loads(line) for line in raw.splitlines()]
    # Same signature as run_chains_batch, including absent gold aliases as null.
    fields = ('question', 'label', 'answer', 'gold', 'gold_answer', 'answer_type')
    scope = {q['id']: [q.get(k) for k in fields] for q in questions}
    scope_sha = _digest(scope)
    info = {**info, 'checkpoint_checker': 'AP10102', 'scope_sha256': scope_sha}
    return info, {q['id']: q['label'] for q in questions}, scope_sha


def _digest(value):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(',', ':'))
    return sha256(raw.encode('ascii')).hexdigest()


def _json(raw):
    return json.loads(raw.decode('utf-8'), object_pairs_hook=chain_eval._unique_json_object,
                      parse_constant=chain_eval._invalid_json_constant)


def _binding(path, scope_sha):
    """Check a runner sidecar when supplied alongside a checkpoint export."""
    sidecar = path.with_name(path.name + '.manifest.json')
    if not sidecar.exists():
        return None, None
    raw = sidecar.read_bytes()
    manifest = _json(raw)
    payload = manifest.get('payload') if isinstance(manifest, dict) else None
    if (not isinstance(payload, dict) or type(manifest.get('schema_version')) is not int
            or manifest['schema_version'] != 1 or type(payload.get('scope_count')) is not int
            or manifest.get('fingerprint') != _digest(payload)
            or payload.get('scope_sha256') != scope_sha or payload.get('scope_count') != 22
            or payload.get('split') != 'val'):
        raise ValueError('AP10102: invalid checkpoint manifest or runner scope for pinned val packet')
    configs = payload.get('configs')
    if (not isinstance(configs, list) or not configs or any(c not in CONFIGS for c in configs)
            or len(set(configs)) != len(configs)):
        raise ValueError('Invalid checkpoint manifest configs')
    if 'tutor_mode' in payload and payload['tutor_mode'] not in chain_eval.TUTOR_MODES:
        raise ValueError('Invalid checkpoint manifest tutor mode')
    return manifest, sha256(raw).hexdigest()


def _read(paths, labels, scope_sha):
    groups = {cfg: {} for cfg in CONFIGS}
    fingerprints = {}
    modes = {}
    sources = []
    # A runner export can be sharded with a sidecar next to just one shard.
    # Bind every row bearing that fingerprint, regardless of argument order.
    shards = [(path, *_binding(path, scope_sha)) for path in paths]
    payloads = {binding['fingerprint']: binding['payload']
                for _, binding, _ in shards if binding is not None}
    for path, binding, sidecar_sha in shards:
        raw = path.read_bytes() if path.exists() else None
        sources.append({'name': path.name, 'status': 'missing' if raw is None else 'present',
                        'sha256': sha256(raw).hexdigest() if raw is not None else None,
                        'sidecar_sha256': sidecar_sha})
        for number, line in enumerate((raw or b'').splitlines(), 1):
            if not line.strip():
                continue
            row = _json(line)
            location = f'{path.name}:{number}'
            if not isinstance(row, dict) or row.get('split') != 'val':
                raise ValueError(f'{location}: expected val split')
            qid, cfg = row.get('id'), row.get('config')
            if not isinstance(qid, str) or qid not in labels:
                raise ValueError(f'{location}: AP10102: id outside pinned val packet')
            if type(row.get('label')) is not int or row['label'] != labels[qid]:
                raise ValueError(f'{location}: panel label mismatch')
            if cfg not in CONFIGS:
                raise ValueError(f'{location}: invalid config')
            if qid in groups[cfg]:
                raise ValueError(f'{location}: duplicate (id, config)')
            fp = row.get('manifest_sha256')
            if (not isinstance(fp, str) or not re.fullmatch('[0-9a-f]{64}', fp)
                    or fingerprints.setdefault(cfg, fp) != fp):
                raise ValueError(f'{location}: missing or inconsistent fingerprint')
            payload = payloads.get(fp)
            if ((binding is not None and fp != binding['fingerprint'])
                    or (payload is not None and cfg not in payload['configs'])):
                raise ValueError(f'{location}: checkpoint manifest mismatch')
            mode = row.get('tutor_mode', row.get('mode'))
            if payload is not None and 'tutor_mode' in payload:
                declared = payload['tutor_mode']
                if mode is not None and mode != declared:
                    raise ValueError(f'{location}: checkpoint tutor mode mismatch')
                mode = declared
            if modes.setdefault(cfg, mode) != mode:
                raise ValueError(f'{location}: mixed tutor modes')
            groups[cfg][qid] = row
    return groups, fingerprints, modes, sources, set(payloads)


def _summary(cfg, group, labels, fingerprint, mode, bound_fingerprints):
    records = [group[qid] for qid in sorted(group)]
    # One config at a time: even the empty group has a defined overall summary.
    stats = chain_eval.summarize_chain_logs(records)['overall']
    n = len(records)
    missing = sorted(labels.keys() - group.keys())
    hard = sum(label == 3 for label in labels.values())
    rescued = stats['label3_rescue_count']
    hard_errors = sum(r['label'] == 3 and bool(r.get('error')) for r in records)
    correct = sum(r.get('correct') is True for r in records)
    return {
        'config': cfg, 'manifest_sha256': fingerprint, 'tutor_mode': mode,
        'scope_binding': ('no_records' if not n else 'sidecar' if fingerprint in bound_fingerprints
                          else 'fingerprint_only'),
        'coverage_status': 'missing' if not n else 'partial' if missing else 'complete',
        'expected': len(labels), 'observed': n, 'missing': len(missing), 'missing_ids': missing,
        'graded': stats['n_graded'], 'errors': stats['n_error'],
        'valid_ungraded': stats['n_valid'] - stats['n_graded'],
        'correct': correct, 'incorrect': stats['n_graded'] - correct,
        'grade_coverage': stats['n_graded'] / len(labels),
        'confirmed_correct_rate': correct / len(labels),
        'accuracy': stats['accuracy'] if stats['n_graded'] else None,
        'label3_expected': hard, 'label3_observed': stats['label3_total'],
        'label3_missing': hard - stats['label3_total'], 'label3_graded': stats['label3_graded'],
        'label3_missing_ids': [qid for qid in missing if labels[qid] == 3],
        'label3_errors': hard_errors,
        'label3_valid_ungraded': stats['label3_total'] - hard_errors - stats['label3_graded'],
        'label3_rescue_count': rescued, 'label3_rescue_rate': rescued / hard,
        'label3_rescue_rate_graded': stats['label3_rescue_rate_graded'],
        'mean_cost_usd': stats['mean_cost_usd'],
        'panel_mean_cost_usd': None if missing else stats['mean_cost_usd'],
        'unknown_cost_count': stats['unknown_cost_count'],
        'n_cost_known': n - stats['unknown_cost_count'],
        'latency_s_p50': stats['latency_s_p50'], 'latency_s_p95': stats['latency_s_p95'],
        'n_latency_known': sum(r.get('latency_s') is not None for r in records),
        'mean_verify_loops': stats['mean_verify_loops'],
        'n_verify_known': sum(stats['verify_loops_distribution'].values()),
        'verify_loops_distribution': stats['verify_loops_distribution'],
    }


def load_checkpoints(checkpoints, *, simulated: bool, directory=panel.PACKET):
    """Shared AP10102 entry point: bind all checkpoint shards to one verified cohort."""
    if type(simulated) is not bool:
        raise ValueError('Declare simulated explicitly')
    info, labels, scope_sha = _panel(Path(directory))
    groups, fps, modes, sources, bound = _read(map(Path, checkpoints), labels, scope_sha)
    return info, labels, groups, fps, modes, sources, bound


def summarize(checkpoints, *, simulated: bool, directory=panel.PACKET):
    info, labels, groups, fps, modes, sources, bound = load_checkpoints(
        checkpoints, simulated=simulated, directory=directory)
    return {
        'simulated': simulated, 'panel': info, 'checkpoints': sources,
        'definitions': {
            'scope_binding': ('sidecar verifies runner scope against AP9403; fingerprint_only checks '
                              'ID/label/split and fingerprint consistency, not question/gold identity'),
            'coverage_status': 'checkpoint presence only; complete does not mean all outcomes are graded',
            'grade_coverage': 'graded / 22; missing, errors and valid_ungraded are disjoint exclusions',
            'confirmed_correct_rate': 'correct / 22; lower bound, not accuracy',
            'accuracy': 'correct / graded; null without grades. Errors, ungraded and missing are not wrong.',
            'label3_rescue_rate': 'confirmed rescues / 10; lower bound, not accuracy',
            'label3_rescue_rate_graded': 'confirmed rescues / label3_graded; null without grades',
            'mean_cost_usd': 'strict observed mean including errors; null if empty or any cost unknown',
            'panel_mean_cost_usd': 'strict mean over 22; null if any record or cost missing',
            'telemetry': 'latency and verify loops use known observed measurements including errors',
        },
        'rows': [_summary(cfg, groups[cfg], labels, fps.get(cfg), modes.get(cfg), bound) for cfg in CONFIGS],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--panel', type=Path, default=panel.PACKET)
    parser.add_argument('--checkpoint', action='append', type=Path, default=[], help='Repeat for shards')
    parser.add_argument('--output', type=Path, required=True, help='New JSON file only')
    kind = parser.add_mutually_exclusive_group(required=True)
    kind.add_argument('--simulated', action='store_true')
    kind.add_argument('--real', action='store_true', help='Caller declares non-simulated inputs')
    args = parser.parse_args(argv)
    for path in args.checkpoint:
        if args.output.resolve() in (path.resolve(), Path(str(path) + '.manifest.json').resolve()):
            parser.error('Output cannot be a checkpoint or sidecar')
    result = summarize(args.checkpoint, directory=args.panel, simulated=args.simulated)
    raw = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) + '\n'
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as stream:
        stream.write(raw)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
