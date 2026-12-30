"""Synthetic outcomes only. No chain runner, no client, no held-out dataset."""
from hashlib import sha256
import json

import pytest

from scripts import summarize_chain_val_panel as adapter


def _write(path, records):
    path.write_text(''.join(json.dumps(r) + '\n' for r in records), encoding='utf-8')
    return path


@pytest.fixture
def packet(tmp_path, monkeypatch):
    # Exercise the real digest checks even on source-only checkouts without audit data.
    rows = [{'id': f'Q{i:02}', 'split': 'val', 'label': 3 if i < 10 else 2,
             'question': f'fixture {i}'} for i in range(22)]
    questions = _write(tmp_path / 'questions.jsonl', rows)
    manifest = {'split': 'val', 'ids': 22, 'by_label': {'2': 12, '3': 10},
                'output_sha256': {'questions.jsonl': sha256(questions.read_bytes()).hexdigest()}}
    raw = json.dumps(manifest).encode()
    (tmp_path / 'manifest.json').write_bytes(raw)
    monkeypatch.setattr(adapter.panel, 'MANIFEST_SHA256', sha256(raw).hexdigest())
    return rows


def _fixture(packet):
    return [dict(id=q['id'], split='val', label=q['label'], config=cfg, manifest_sha256=str(j) * 64,
                 final_text='mock', correct=i != 0, cost_usd=0.25, latency_s=i, verify_loops=i % 2)
            for j, cfg in enumerate(adapter.CONFIGS) for i, q in enumerate(packet)]


def test_complete_and_cli(packet, tmp_path):
    records = _fixture(packet)
    assert len(records) == 88
    path = _write(tmp_path / 'mock.jsonl', records)
    before = path.read_bytes()
    output = tmp_path / 'result.json'
    args = ['--panel', str(tmp_path), '--checkpoint', str(path), '--output', str(output), '--simulated']
    assert adapter.main(args) == 0
    result = json.loads(output.read_bytes())
    assert result['simulated'] is True
    assert result['panel']['manifest_sha256'] == adapter.panel.MANIFEST_SHA256
    assert result['checkpoints'][0]['sha256'] == sha256(before).hexdigest()
    assert [r['config'] for r in result['rows']] == ['C0', 'C1', 'C2', 'C2-mix']
    for row in result['rows']:
        assert row['scope_binding'] == 'fingerprint_only'
        assert row['expected'] == row['observed'] == row['graded'] == 22
        assert row['missing'] == row['errors'] == 0
        assert row['accuracy'] == 21 / 22
        assert row['grade_coverage'] == 1 and row['confirmed_correct_rate'] == row['accuracy']
        assert row['incorrect'] == 1
        assert row['mean_cost_usd'] == row['panel_mean_cost_usd'] == .25
        assert row['mean_verify_loops'] == .5
        assert row['n_latency_known'] == row['n_verify_known'] == 22
        assert row['label3_rescue_rate'] == row['label3_rescue_rate_graded'] == .9
        assert row['label3_rescue_count'] == row['label3_graded'] - 1 == 9
        assert row['latency_s_p50'] == 10.5
        assert row['latency_s_p95'] == pytest.approx(19.95)
    with pytest.raises(FileExistsError):
        adapter.main(args)
    with pytest.raises(SystemExit):
        adapter.main([*args[:4], '--output', str(path), '--simulated'])
    assert path.read_bytes() == before


def test_partial_errors_and_absent_configs(packet, tmp_path):
    records = _fixture(packet)[:4]
    records[2].update(correct=None, error='step_error', final_text=None, cost_usd=None, latency_s=None)
    records[3].update(correct=None, verify_loops=None)
    a = _write(tmp_path / 'a', records[:2])
    b = _write(tmp_path / 'b', records[2:])
    result = adapter.summarize([a, b, tmp_path / 'absent'], directory=tmp_path, simulated=True)
    assert result['checkpoints'][-1]['status'] == 'missing'
    row, *empty = result['rows']
    assert (row['expected'], row['observed'], row['missing'], row['graded']) == (22, 4, 18, 2)
    assert row['errors'] == row['valid_ungraded'] == row['correct'] == 1
    assert row['accuracy'] == .5
    assert row['incorrect'] == row['label3_errors'] == row['label3_valid_ungraded'] == 1
    assert row['grade_coverage'] == 2 / 22 and row['confirmed_correct_rate'] == 1 / 22
    assert row['label3_rescue_rate'] == 1 / 10
    assert row['label3_rescue_rate_graded'] == 1 / 2
    assert row['label3_missing'] == 6
    assert row['label3_missing_ids'] == [f'Q{i:02}' for i in range(4, 10)]
    assert row['mean_cost_usd'] is row['panel_mean_cost_usd'] is None
    assert row['unknown_cost_count'] == 1
    assert row['n_cost_known'] == 3
    assert row['n_latency_known'] == row['n_verify_known'] == 3
    assert row['mean_verify_loops'] == pytest.approx(1 / 3)
    assert len(empty) == 3
    for row in empty:
        assert row['scope_binding'] == 'no_records'
        assert row['coverage_status'] == 'missing'
        assert row['missing'] == len(row['missing_ids']) == 22
        assert row['errors'] == row['graded'] == row['observed'] == 0
        assert row['incorrect'] == row['grade_coverage'] == row['confirmed_correct_rate'] == 0
        assert row['label3_missing'] == 10 and row['label3_rescue_rate'] == 0
        assert row['accuracy'] is row['label3_rescue_rate_graded'] is row['mean_cost_usd'] is None
        assert row['latency_s_p50'] is row['latency_s_p95'] is row['mean_verify_loops'] is None
    partial = adapter.summarize([a], directory=tmp_path, simulated=True)['rows'][0]
    assert partial['mean_cost_usd'] == .25 and partial['panel_mean_cost_usd'] is None


def test_complete_but_no_grades(packet, tmp_path):
    records = _fixture(packet)[:22]
    for row in records:
        row.update(correct=None, cost_usd=None)
        if row['label'] == 3:
            row.update(error='missing_answer', final_text=None)
    path = _write(tmp_path / 'unknown.jsonl', records)
    result = adapter.summarize([path], directory=tmp_path, simulated=True)
    row = result['rows'][0]
    assert row['coverage_status'] == 'complete' and row['grade_coverage'] == 0
    assert row['errors'] == row['label3_errors'] == 10 and row['valid_ungraded'] == 12
    assert row['graded'] == row['correct'] == row['incorrect'] == 0
    assert row['accuracy'] is row['label3_rescue_rate_graded'] is row['panel_mean_cost_usd'] is None
    assert row['unknown_cost_count'] == 22


@pytest.mark.parametrize('change', [
    {'id': 'alien'}, {'label': 2}, {'label': 3.0}, {'split': 'train'}, {'config': 'C3'},
    {'id': 'Q00', 'mode': 'full'}, {'manifest_sha256': 'a' * 64}, {'manifest_sha256': None},
    {'error': 'step_error'}, {'correct': 0}, {'cost_usd': -1}, {'final_text': ''}, {'mode': 'full'},
])
def test_invalid_across_shards(packet, tmp_path, change):
    first, second = _fixture(packet)[:2]
    a = _write(tmp_path / 'a', [first])
    b = _write(tmp_path / 'b', [{**second, **change}])
    with pytest.raises(ValueError):
        adapter.summarize([a, b], directory=tmp_path, simulated=True)


@pytest.mark.parametrize('name', ['manifest.json', 'questions.jsonl'])
def test_pin_drift(packet, tmp_path, name):
    with (tmp_path / name).open('ab') as stream:
        stream.write(b' ')
    with pytest.raises(ValueError, match='SHA-256'):
        adapter.summarize([], directory=tmp_path, simulated=True)


@pytest.mark.parametrize('drift, message', [
    ({'scope_sha256': 'f' * 64}, 'scope'), ({'scope_count': 22.0}, 'scope'),
    ({'tutor_mode': 'invalid'}, 'tutor mode'), ({'configs': ['C1']}, 'manifest mismatch'),
])
def test_bound_runner_export(packet, tmp_path, drift, message):
    scope = {q['id']: [q['question'], q['label'], None, None, None, None] for q in packet}
    payload = dict(scope_count=22, scope_sha256=adapter._digest(scope), split='val', configs=['C0'])
    manifest = dict(schema_version=1, payload=payload, fingerprint=adapter._digest(payload))
    sidecar = _write(tmp_path / 'a.manifest.json', [manifest])
    record = dict(_fixture(packet)[0], manifest_sha256=manifest['fingerprint'])
    path = _write(tmp_path / 'a', [record])
    result = adapter.summarize([path], directory=tmp_path, simulated=True)
    assert result['checkpoints'][0]['sidecar_sha256'] == sha256(sidecar.read_bytes()).hexdigest()
    payload.update(drift)
    manifest['fingerprint'] = adapter._digest(payload)
    _write(sidecar, [manifest])
    _write(path, [dict(record, manifest_sha256=manifest['fingerprint'])])
    with pytest.raises(ValueError, match=message):
        adapter.summarize([path], directory=tmp_path, simulated=True)


@pytest.mark.parametrize('reverse', [False, True])
def test_one_runner_binding_for_multiple_shards(packet, tmp_path, reverse):
    scope = {q['id']: [q['question'], q['label'], None, None, None, None] for q in packet}
    payload = dict(scope_count=22, scope_sha256=adapter._digest(scope), split='val',
                   configs=['C0'], tutor_mode='full')
    fp = adapter._digest(payload)
    _write(tmp_path / 'a.manifest.json', [dict(schema_version=1, payload=payload, fingerprint=fp)])
    first, second = [dict(r, manifest_sha256=fp) for r in _fixture(packet)[:2]]
    a = _write(tmp_path / 'a', [first])
    b = _write(tmp_path / 'b', [second])
    paths = [b, a] if reverse else [a, b]
    row = adapter.summarize(paths, directory=tmp_path, simulated=True)['rows'][0]
    assert row['observed'] == 2 and row['scope_binding'] == 'sidecar' and row['tutor_mode'] == 'full'
    for change in ({'config': 'C1'}, {'mode': 'hint'}):
        _write(b, [{**second, **change}])
        with pytest.raises(ValueError, match='checkpoint .* mismatch'):
            adapter.summarize(paths, directory=tmp_path, simulated=True)


def test_installed_ap9403_with_synthetic_outcomes(tmp_path):
    if not adapter.panel.PACKET.exists():
        pytest.skip('AP9403 local audit packet not installed')
    raw = (adapter.panel.PACKET / 'questions.jsonl').read_bytes()
    packet = [json.loads(line) for line in raw.splitlines()]
    path = _write(tmp_path / 'synthetic.jsonl', _fixture(packet))
    report = adapter.summarize([path], simulated=True)
    assert report['panel']['questions_sha256'] == sha256(raw).hexdigest()
    assert sum(r['observed'] for r in report['rows']) == 88
    assert all(r['label3_graded'] == 10 for r in report['rows'])
