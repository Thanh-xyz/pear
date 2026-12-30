"""Synthetic checkpoint outcomes only, with a locally pinned AP9403-shaped cohort."""
from hashlib import sha256
import json

import pytest

from scripts import audit_chain_val_verifier as adapter


def _write(path, rows):
    path.write_text(''.join(json.dumps(row) + '\n' for row in rows), encoding='utf-8')
    return path


@pytest.fixture
def records(tmp_path, monkeypatch):
    questions = [dict(id=f'Q{i:02}', split='val', label=2 if i < 12 else 3, question=f'fixture {i}')
                 for i in range(22)]
    path = _write(tmp_path / 'questions.jsonl', questions)
    manifest = dict(split='val', ids=22, by_label={'2': 12, '3': 10},
                    output_sha256={'questions.jsonl': sha256(path.read_bytes()).hexdigest()})
    raw = json.dumps(manifest).encode()
    (tmp_path / 'manifest.json').write_bytes(raw)
    monkeypatch.setattr(adapter.panel.panel, 'MANIFEST_SHA256', sha256(raw).hexdigest())
    return [dict(q, config='C2', manifest_sha256='a' * 64, final_text='PRIVATE_SOLUTION',
                 verify_passed=True, correct=True) for q in questions]


def test_final_only_matrix_and_cli(records, tmp_path, capsys):
    # First reject has no grade. Only the final pass is a false pass.
    traces = [{'step': 'analyze', 'attempt': 1, 'prompt': 'PRIVATE_PROMPT'}]
    for i, verdict in enumerate([False, True], 1):
        traces += [dict(step='solve', attempt=i),
                   dict(step='verify', attempt=i, parsed_json={'hop_le': verdict})]
    records[1].update(correct=False, traces=traces, total_calls=5)
    records[2].update(verify_passed=False)
    records[3].update(verify_passed=False, correct=False)
    records[4].update(verify_passed=None, correct=False)
    records[5].update(correct=None)
    records[6].update(verify_passed=None, correct=None)
    records[7].update(error='PRIVATE_ERROR', correct=None, final_text=None)
    records[12].update(verify_passed=False, correct=False)
    mix = [dict(records[0], config='C2-mix', manifest_sha256='b' * 64)]
    path = _write(tmp_path / 'in', records[:8] + [records[12]] + mix)
    before = path.read_bytes()
    out = tmp_path / 'out.json'
    args = ['--panel', str(tmp_path), '--checkpoint', str(path), '--fixture', '--output', str(out)]
    assert adapter.main(args) == 0
    raw = out.read_bytes()
    assert sha256(raw).hexdigest() in capsys.readouterr().out
    assert b'PRIVATE' not in raw and b'fixture 0' not in raw
    result = json.loads(raw)
    assert result['simulated'] is True
    assert result['checkpoints'][0]['sha256'] == sha256(before).hexdigest()
    c2, mix = result['rows']
    assert [c2['config'], mix['config']] == ['C2', 'C2-mix']
    for row in (c2, mix):
        assert row['expected'] == 22 and row['scope_binding'] == 'fingerprint_only'
        assert [row['by_label'][k]['expected'] for k in ('2', '3')] == [12, 10]
    assert (c2['observed'], c2['missing'], c2['errors'], c2['paired']) == (9, 13, 1, 5)
    assert (c2['verdict_null'], c2['grade_null'], c2['both_null']) == (2, 2, 1)
    assert c2['matrix'] == {'pass': {'correct': 1, 'incorrect': 1}, 'reject': {'correct': 1, 'incorrect': 2}}
    assert c2['false_pass'] == 1
    assert c2['false_pass_among_graded_passes'] == dict(numerator=1, denominator=2, rate=.5)
    assert c2['false_pass_among_verdicts_on_incorrect'] == dict(numerator=1, denominator=3, rate=1/3)
    assert c2['by_label']['3']['matrix']['reject']['incorrect'] == 1
    trace = c2['trace_coverage']
    assert trace['complete'] == trace['terminal_counts']['reject_then_pass'] == 1
    assert trace['missing_trace'] == 8
    assert mix['paired'] == 1 and mix['false_pass'] == 0
    assert mix['false_pass_among_verdicts_on_incorrect']['rate'] is None
    with pytest.raises(FileExistsError):
        adapter.main(args)
    assert path.read_bytes() == before and out.read_bytes() == raw


def test_missing_checkpoint_and_trace_failure(records, tmp_path):
    records[0].update(correct=False, traces=[dict(step='analyze', attempt=1, error='PRIVATE')])
    path = _write(tmp_path / 'a', records[:1])
    report = adapter.audit([tmp_path / 'absent', path], simulated=True, directory=tmp_path)
    assert report['checkpoints'][0]['status'] == 'missing'
    assert report['checkpoints'][0]['sha256'] is None
    row, absent = report['rows']
    assert row['errors'] == row['trace_coverage']['step_errors_without_record_error'] == 1
    assert row['paired'] == row['false_pass'] == 0
    assert absent['missing'] == 22 and absent['scope_binding'] == 'no_records'
    assert absent['false_pass_among_graded_passes'] == dict(numerator=0, denominator=0, rate=None)


@pytest.mark.parametrize('change', [dict(id='Q00'), dict(split='test'), dict(id='outside'),
                                    dict(label=3), dict(config='C0'), dict(config='C1'),
                                    dict(verify_passed=1), dict(correct='false'), dict(error='error'),
                                    dict(manifest_sha256='b' * 64)])
def test_reject_invalid_shards(records, tmp_path, change):
    a = _write(tmp_path / 'a', records[:1])
    b = _write(tmp_path / 'b', [{**records[1], **change}])
    with pytest.raises(ValueError):
        adapter.audit([a, b], simulated=True, directory=tmp_path)


def test_scope_binding_and_pin(records, tmp_path):
    _, _, scope = adapter.panel._panel(tmp_path)
    payload = dict(scope_count=22, scope_sha256=scope, split='val', configs=['C2'])
    fp = adapter.panel._digest(payload)
    sidecar = _write(tmp_path / 'a.manifest.json', [dict(schema_version=1, payload=payload, fingerprint=fp)])
    a = _write(tmp_path / 'a', [dict(r, manifest_sha256=fp) for r in records])
    result = adapter.audit([a], simulated=True, directory=tmp_path)
    assert result['rows'][0]['scope_binding'] == 'sidecar'
    assert result['rows'][0]['paired'] == 22
    assert result['checkpoints'][0]['sidecar_sha256'] == sha256(sidecar.read_bytes()).hexdigest()
    b = _write(tmp_path / 'b', [dict(records[0], config='C2-mix', manifest_sha256=fp)])
    with pytest.raises(ValueError, match='manifest mismatch'):
        adapter.audit([b, a], simulated=True, directory=tmp_path)
    (tmp_path / 'questions.jsonl').write_bytes(b'')
    with pytest.raises(ValueError, match='SHA-256'):
        adapter.audit([a], simulated=True, directory=tmp_path)
