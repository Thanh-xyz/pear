"""Offline AP9981 → Tutor review packet. Omit an unavailable mode explicitly.

Each supplied JSONL must have its own run_chains v1 .manifest.json sidecar.
The two runs must differ only in tutor_mode. Never infer it from a filename.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

if __name__ == '__main__' and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.chain_eval import _invalid_json_constant, _unique_json_object
from eval.tutor_review_packet import build_tutor_review_packet, export_tutor_review_packet


PANEL = Path(__file__).resolve().parents[1] / 'data/processed/audits/2026-12-26/tutor-val-panel'
MANIFEST_SHA256 = 'dea22ec47b7358686b737c08271721d9e3a9e8087818316d8767fdc87a94966d'
MODES = ('full', 'hint')
SCOPE_FIELDS = ('question', 'label', 'answer', 'gold', 'gold_answer', 'answer_type')


def _digest(value):
    # run_chains._digest uses ASCII escapes, unlike the review packet hashes.
    raw = json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False,
                     separators=(',', ':')).encode('ascii')
    return sha256(raw).hexdigest()


def _object(raw):
    obj = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_json_object,
                     parse_constant=_invalid_json_constant)
    if not isinstance(obj, dict):
        raise ValueError('Expected a JSON object')
    return obj


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _load_panel():
    def pinned(name, expected):
        raw = (PANEL / name).read_bytes()
        if sha256(raw).hexdigest() != expected:
            raise ValueError(f'AP9981 {name} SHA-256 mismatch')
        return raw

    manifest = _object(pinned('manifest.json', MANIFEST_SHA256))
    if (manifest.get('split') != 'val' or manifest.get('scope') != 'val-only'
            or manifest.get('review_status') != 'not_reviewed' or manifest.get('invocations') != 40):
        raise ValueError('Invalid AP9981 manifest')

    def rows(name):
        raw = pinned(name, manifest['output_sha256'][name])
        return map(_object, raw.splitlines())

    questions = {}
    for row in rows('questions.jsonl'):
        if (row.get('split') != 'val' or row.get('review_status') != 'not_reviewed'
                or not all(_text(row.get(k)) for k in ('id', 'question', 'gold'))
                or type(row.get('label')) is not int or row['label'] not in (2, 3)
                or row['id'] in questions):
            raise ValueError('Invalid or duplicate AP9981 question')
        questions[row['id']] = row

    pending = {(qid, mode) for qid in questions for mode in MODES}
    for job in rows('invocations.jsonl'):
        key = job.get('id'), job.get('mode')
        if (job.get('split') != 'val' or job.get('config') != 'C3'
                or job.get('review_status') != 'not_reviewed' or job.get('status') != 'not_run'
                or not _text(key[0]) or key[1] not in MODES or key not in pending):
            raise ValueError('Invalid or duplicate AP9981 invocation')
        pending.remove(key)
    if len(questions) != 20 or pending:
        raise ValueError('Expected 20 AP9981 IDs × full/hint')
    return questions


def _manifest(path, expected_mode, scope_hash):
    raw = path.with_name(path.name + '.manifest.json').read_bytes()
    manifest = _object(raw)
    payload = manifest.get('payload')
    if (type(manifest.get('schema_version')) is not int or manifest['schema_version'] != 1
            or not isinstance(payload, dict) or manifest.get('fingerprint') != _digest(payload)):
        raise ValueError('Invalid runner manifest or fingerprint')
    if (payload.get('split') != 'val' or payload.get('configs') != ['C3']
            or payload.get('scope_count') != 20 or payload.get('scope_sha256') != scope_hash):
        raise ValueError('Runner split/config/scope does not match AP9981')
    if payload.get('tutor_mode') != expected_mode:
        raise ValueError(f'Runner tutor_mode does not match {expected_mode} slot')
    required = {'solve_tier', 'aux_tier', 'max_verify_retries', 'code_sha256', 'prompt_sha256',
                'inline_prompts_sha256', 'model_profile_sha256', 'client', 'grader',
                'execution_identity_sha256'}
    if not required <= payload.keys():
        raise ValueError('Incomplete runner provenance')
    common = _digest({k: v for k, v in payload.items() if k != 'tutor_mode'})
    return payload['tutor_mode'], manifest['fingerprint'], common, sha256(raw).hexdigest()


def _status(row):
    if row is None:
        return 'missing'
    verified, error = row.get('verify_passed'), row.get('error')
    if verified is not None and type(verified) is not bool:
        raise ValueError('Invalid verify_passed')
    if error is not None and not _text(error):
        raise ValueError('Invalid runner error')
    if verified is False:
        return 'verify_failed'
    if verified is None:
        return 'runner_error' if error else 'verify_unknown'
    # step_error does not identify the failed step; even grading can fail.
    if error:
        return 'post_verify_error'
    if 'error' not in row:
        return 'unknown_outcome'
    if not _text(row.get('final_text')):
        return 'missing_final_text'
    return 'eligible'


def build(*, full_checkpoint: Path | None = None, hint_checkpoint: Path | None = None,
          rubric_version: str = 'week05-v1') -> tuple[dict, dict]:
    """Return a sealed packet and a separate coverage audit. No writes or grading."""
    questions = _load_panel()
    scope_hash = _digest({qid: [q.get(k) for k in SCOPE_FIELDS] for qid, q in questions.items()})
    records, inputs = {}, {}
    common = None
    for slot, path in (('full', full_checkpoint), ('hint', hint_checkpoint)):
        if path is None:
            continue
        mode, fingerprint, provenance, sidecar_hash = _manifest(Path(path), slot, scope_hash)
        if common is not None and common != provenance:
            raise ValueError('Runner provenance differs across modes')
        common = provenance
        raw = Path(path).read_bytes()
        inputs[mode] = {'checkpoint_sha256': sha256(raw).hexdigest(),
                        'sidecar_sha256': sidecar_hash, 'fingerprint': fingerprint}
        for line in raw.splitlines():
            if not line.strip():
                continue
            row = _object(line)
            qid = row.get('id')
            if (not _text(qid) or qid not in questions or row.get('split') != 'val'
                    or row.get('config') != 'C3' or row.get('manifest_sha256') != fingerprint
                    or any(row.get(k, mode) != mode for k in ('mode', 'tutor_mode'))
                    or type(row.get('label')) is not int or row['label'] != questions[qid]['label']):
                raise ValueError('Checkpoint identity or provenance mismatch')
            if (qid, mode) in records:
                raise ValueError('Duplicate checkpoint invocation')
            records[qid, mode] = row

    samples, by_id = [], {}
    counts = Counter()
    for qid, question in questions.items():
        statuses = {}
        for mode in MODES:
            row = records.get((qid, mode))
            status = _status(row)
            statuses[mode] = status
            counts[status] += 1
            if status == 'eligible':
                samples.append({'id': qid, 'config': 'C3', 'mode': mode,
                                'question': question['question'], 'gold_answer': question['gold'],
                                'response': row['final_text']})
        by_id[qid] = {**statuses, 'paired': all(s == 'eligible' for s in statuses.values())}
    packet = build_tutor_review_packet(samples, rubric_version=rubric_version)
    audit = {
        'panel_manifest_sha256': MANIFEST_SHA256, 'inputs': inputs, 'scope_sha256': scope_hash,
        'packet_hash': packet['packet_hash'], 'rubric_version': rubric_version,
        'split': 'val', 'config': 'C3', 'expected_ids': len(questions),
        'expected_invocations': len(questions) * len(MODES), 'observed': len(records),
        'eligible': len(samples), 'missing': counts['missing'], 'errors': len(records) - len(samples),
        'counts': dict(counts), 'paired_ids': sum(r['paired'] for r in by_id.values()), 'by_id': by_id,
    }
    return packet, audit


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--full-checkpoint', type=Path)
    parser.add_argument('--hint-checkpoint', type=Path)
    parser.add_argument('--rubric-version', default='week05-v1')
    parser.add_argument('--output', type=Path, required=True, help='New directory (never overwritten)')
    args = parser.parse_args(argv)
    packet, audit = build(full_checkpoint=args.full_checkpoint, hint_checkpoint=args.hint_checkpoint,
                          rubric_version=args.rubric_version)
    args.output.mkdir(parents=True, exist_ok=False)
    export_tutor_review_packet(packet, args.output / 'packet.json')
    with (args.output / 'coverage.json').open('x', encoding='utf-8') as stream:
        json.dump(audit, stream, ensure_ascii=False, sort_keys=True, indent=2)
        stream.write('\n')
    print(json.dumps({k: v for k, v in audit.items() if k not in ('by_id', 'inputs')}))


if __name__ == '__main__':
    main()
