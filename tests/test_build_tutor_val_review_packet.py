"""Only synthetic AP9981 and run_chains v1 files under tmp_path; no client."""
from hashlib import sha256
import json

import pytest

from eval.tutor_review_packet import load_tutor_review_packet, validate_tutor_review_packet
from scripts import build_tutor_val_review_packet as adapter


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def write_rows(path, rows):
    data = ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows).encode()
    path.write_bytes(data)
    return sha256(data).hexdigest()


def pin_panel(tmp_path, monkeypatch, questions, jobs):
    hashes = {'questions.jsonl': write_rows(tmp_path / 'questions.jsonl', questions),
              'invocations.jsonl': write_rows(tmp_path / 'invocations.jsonl', jobs)}
    metadata = json.dumps({'output_sha256': hashes, 'split': 'val', 'scope': 'val-only',
                           'review_status': 'not_reviewed', 'invocations': 40}).encode()
    (tmp_path / 'manifest.json').write_bytes(metadata)
    monkeypatch.setattr(adapter, 'PANEL', tmp_path)
    monkeypatch.setattr(adapter, 'MANIFEST_SHA256', sha256(metadata).hexdigest())


@pytest.fixture
def panel(tmp_path, monkeypatch):
    questions = [dict(id=f'{i:03}', question=f'Câu {i}: $α²$?', gold=f'00{i}', label=2 + i % 2,
                      split='val', review_status='not_reviewed') for i in range(20)]
    jobs = [dict(id=q['id'], mode=mode, config='C3', split='val', status='not_run',
                 review_status='not_reviewed') for q in questions for mode in ('full', 'hint')]
    pin_panel(tmp_path, monkeypatch, questions, jobs)
    return questions, jobs


def run_files(path, questions, mode, **changes):
    # Independent copy of the runner wire format, including null aliases in scope.
    scope = {q['id']: (q['question'], q['label'], None, q['gold'], None, None) for q in questions}
    payload = dict(scope_count=20, scope_sha256=digest(scope), split='val', configs=['C3'],
                   tutor_mode=mode, solve_tier='pro', aux_tier='flash', max_verify_retries=2,
                   code_sha256={'runner': digest('code')}, prompt_sha256={'tutor': digest('prompt')},
                   inline_prompts_sha256=digest([]), model_profile_sha256=None,
                   client={'name': 'fixture'}, grader={'name': 'fixture'},
                   execution_identity_sha256=digest(None))
    payload.update(changes)
    manifest = dict(schema_version=1, payload=payload, fingerprint=digest(payload))
    path.with_name(path.name + '.manifest.json').write_text(json.dumps(manifest))
    rows = [dict(id=q['id'], split='val', config='C3', label=q['label'], error=None,
                 manifest_sha256=manifest['fingerprint'], verify_passed=True,
                 final_text=f"  Gợi ý {mode} {q['id']}\n", solved_text='private solve',
                 correct=False if mode == 'full' else None) for q in questions]
    write_rows(path, rows[::-1])
    return rows


def test_roundtrip_and_immutable_inputs(tmp_path, panel):
    full, hint = tmp_path / 'hint.jsonl', tmp_path / 'full.jsonl'  # misleading names
    run_files(full, panel[0], 'full')
    run_files(hint, panel[0], 'hint')
    before = {p: p.read_bytes() for p in tmp_path.iterdir()}
    out = tmp_path / 'review'
    args = ['--full-checkpoint', str(full), '--hint-checkpoint', str(hint),
            '--output', str(out), '--rubric-version', 'fixture-v2']
    adapter.main(args)
    packet = load_tutor_review_packet(out / 'packet.json')
    audit = json.loads((out / 'coverage.json').read_text())
    assert validate_tutor_review_packet(packet) == dict(n_rows=40, n_reviewed=0, n_not_reviewed=40)
    assert audit['packet_hash'] == packet['packet_hash']
    assert audit['paired_ids'] == audit['expected_ids'] == 20
    assert audit['observed'] == audit['eligible'] == audit['expected_invocations'] == 40
    assert audit['counts'] == {'eligible': 40}
    assert audit['inputs']['hint']['checkpoint_sha256'] == sha256(before[hint]).hexdigest()
    payloads = [item['payload'] for item in packet['items']]
    assert {(r['config'], r['id'], r['mode']) for r in payloads} == {
        ('C3', j['id'], j['mode']) for j in panel[1]}
    for p in payloads:
        assert p['gold_answer'] == panel[0][int(p['id'])]['gold']
        assert p['rubric_version'] == 'fixture-v2'
        assert p['response'] == f"  Gợi ý {p['mode']} {p['id']}\n"
    with pytest.raises(FileExistsError):
        adapter.main(args)
    assert all(p.read_bytes() == data for p, data in before.items())
    with pytest.raises(ValueError, match='tutor_mode'):
        adapter.build(full_checkpoint=hint, hint_checkpoint=full)


def test_partial_failures_are_not_ratings(tmp_path, panel):
    full, hint = tmp_path / 'a', tmp_path / 'b'
    rows = run_files(full, panel[0], 'full')
    run_files(hint, panel[0], 'hint')
    rows[0].update(verify_passed=False, error='step_error', final_text=None, correct=None)
    rows[1].update(error='step_error', final_text=None, correct=None)
    rows[2].update(verify_passed=None, error='step_error', correct=None)
    rows[3].update(verify_passed=None)
    rows[4].update(final_text='  ')
    rows[5].update(error='grader_ValueError', correct=None)  # even with final_text present
    rows[6].pop('error')
    write_rows(full, rows[:-1])
    packet, audit = adapter.build(full_checkpoint=full, hint_checkpoint=hint)
    assert audit['counts'] == dict(verify_failed=1, post_verify_error=2, runner_error=1,
                                   verify_unknown=1, missing_final_text=1, unknown_outcome=1,
                                   missing=1, eligible=32)
    assert (audit['observed'], audit['missing'], audit['errors'], audit['paired_ids']) == (39, 1, 7, 12)
    assert audit['by_id']['000'] == dict(full='verify_failed', hint='eligible', paired=False)
    assert audit['by_id']['019'] == dict(full='missing', hint='eligible', paired=False)
    assert audit['by_id']['018']['paired']
    assert len(packet['items']) == 32
    assert all(i['payload']['response'].startswith('  Gợi ý') for i in packet['items'])


def test_missing_mode_and_empty_packet(tmp_path, panel):
    hint = tmp_path / 'a'
    run_files(hint, panel[0], 'hint')
    packet, audit = adapter.build(hint_checkpoint=hint)
    assert audit['paired_ids'] == 0 and audit['missing'] == len(packet['items']) == 20
    assert all(i['payload']['mode'] == 'hint' for i in packet['items'])
    hint.write_bytes(b'')
    packet, audit = adapter.build(hint_checkpoint=hint)
    assert validate_tutor_review_packet(packet)['n_rows'] == 0
    assert audit['missing'] == audit['expected_invocations'] == 40
    assert audit['eligible'] == audit['paired_ids'] == audit['errors'] == 0
    assert len(audit['by_id']) == 20


@pytest.mark.parametrize('name', ['manifest.json', 'questions.jsonl', 'invocations.jsonl'])
def test_tampered_panel_bytes(tmp_path, panel, name):
    path = tmp_path / name
    path.write_bytes(path.read_bytes() + b'\n')
    with pytest.raises(ValueError, match='SHA-256 mismatch'):
        adapter.build()


@pytest.mark.parametrize('change', ['duplicate', 'missing', 'config', 'split', 'id', 'gold'])
def test_invalid_panel_grid(tmp_path, panel, monkeypatch, change):
    questions, jobs = panel
    if change == 'duplicate':
        jobs[0] = jobs[1]
    elif change == 'missing':
        jobs.pop()
    elif change == 'gold':
        questions[0]['gold'] = 0
    else:
        jobs[0][change] = 'other'
    pin_panel(tmp_path, monkeypatch, questions, jobs)
    with pytest.raises(ValueError):
        adapter.build()


@pytest.mark.parametrize('change', [dict(split='train'), dict(configs=['C3', 'C2']),
                                    dict(scope_sha256=digest('different gold')), dict(scope_count=19),
                                    dict(tutor_mode='other'), dict(prompt_sha256={'tutor': digest('new')})])
def test_rehashed_manifest_drift(tmp_path, panel, change):
    full, hint = tmp_path / 'a', tmp_path / 'b'
    run_files(full, panel[0], 'full')
    run_files(hint, panel[0], 'hint', **change)
    with pytest.raises(ValueError):
        adapter.build(full_checkpoint=full, hint_checkpoint=hint)


@pytest.mark.parametrize('change', [dict(split='train'), dict(config='C2'), dict(id='outside'),
                                    dict(id=0), dict(label=3), dict(manifest_sha256='stale'),
                                    dict(mode='hint'), dict(tutor_mode='hint'), dict(verify_passed=1),
                                    dict(id='001', label=3)])
def test_bad_checkpoint(tmp_path, panel, change):
    path = tmp_path / 'a'
    rows = run_files(path, panel[0], 'full')
    rows[0].update(change)
    write_rows(path, rows)
    with pytest.raises(ValueError):
        adapter.build(full_checkpoint=path)


def test_missing_bad_sidecar_and_ambiguous_json(tmp_path, panel):
    path = tmp_path / 'a'
    path.touch()
    with pytest.raises(FileNotFoundError):
        adapter.build(full_checkpoint=path)
    run_files(path, panel[0], 'full')
    path.write_text('{"id":"000","id":"001"}\n')
    with pytest.raises(ValueError, match='Duplicate JSON'):
        adapter.build(full_checkpoint=path)
    sidecar = tmp_path / 'a.manifest.json'
    manifest = json.loads(sidecar.read_text())
    manifest['payload']['solve_tier'] = 'changed'
    sidecar.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match='fingerprint'):
        adapter.build(full_checkpoint=path)
