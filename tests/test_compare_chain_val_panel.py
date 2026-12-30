"""Offline comparisons on a pinned synthetic panel, never model responses."""
from hashlib import sha256
import json

import pytest

from scripts import compare_chain_val_panel as cli


def _write(path, records):
    path.write_text(''.join(json.dumps(row) + '\n' for row in records), encoding='utf-8')
    return path


@pytest.fixture
def records(tmp_path, monkeypatch):
    questions = [dict(id=f'Q{i:02}', split='val', label=3 if i < 10 else 2, question=f'mock {i}')
                 for i in range(22)]
    path = _write(tmp_path / 'questions.jsonl', questions)
    manifest = dict(split='val', ids=22, by_label={'2': 12, '3': 10},
                    output_sha256={path.name: sha256(path.read_bytes()).hexdigest()})
    raw = json.dumps(manifest).encode()
    (tmp_path / 'manifest.json').write_bytes(raw)
    monkeypatch.setattr(cli.adapter.panel, 'MANIFEST_SHA256', sha256(raw).hexdigest())
    correct = [{0, 1, 10}, {0, 2, 3, 11}, {0, 1, 2}, {1, 4, 5}]
    return [dict(id=q['id'], split='val', label=q['label'], config=cfg, manifest_sha256=str(j) * 64,
                 final_text='fixture', correct=i in correct[j], cost_usd=j, latency_s=4 - j)
            for j, cfg in enumerate(cli.adapter.CONFIGS) for i, q in enumerate(questions)]


def _partition(row, expected):
    assert row['expected'] == expected == row['n_missing'] + row['n_both_checkpoints']
    assert row['n_missing'] == row['n_left_only'] + row['n_right_only'] + row['n_neither']
    assert row['n_both_checkpoints'] == row['n_mode_mismatch'] + row['n_matched']
    assert row['n_matched'] == row['n_error'] + row['n_unknown'] + row['n_pair_graded']
    assert row['n_pair_graded'] == sum(row[key] for key in (
        'both_correct', 'both_wrong', 'left_only_correct', 'right_only_correct'))
    assert row['grade_coverage'] == row['n_pair_graded'] / expected


def test_complete_cli_and_permutation(records, tmp_path):
    assert len(records) == 88
    path = _write(tmp_path / 'mock.jsonl', records)
    before = path.read_bytes()
    out = tmp_path / 'comparison.json'
    args = ['--panel', str(tmp_path), '--checkpoint', str(path), '--output', str(out)]
    with pytest.raises(SystemExit):
        cli.main(args)
    assert cli.main([*args, '--simulated']) == 0
    report = json.loads(out.read_bytes())
    assert report['simulated'] is True
    assert report['panel']['manifest_sha256'] == cli.adapter.panel.MANIFEST_SHA256
    assert report['panel']['by_label'] == {'2': 12, '3': 10}
    assert report['checkpoints'][0]['sha256'] == sha256(before).hexdigest()
    assert report['configs'][1]['manifest_sha256'] == '1' * 64
    assert 'right minus left' in report['definitions']['delta']
    pairs = [('C0', 'C1'), ('C0', 'C2'), ('C0', 'C2-mix'),
             ('C1', 'C2'), ('C1', 'C2-mix'), ('C2', 'C2-mix')]
    for key, expected, order in [('rows', 22, pairs), ('label3_vs_c0', 10, pairs[:3])]:
        assert [(r['left_config'], r['right_config']) for r in report[key]] == order
        for row in report[key]:
            _partition(row, expected)
            assert row['n_pair_graded'] == expected
    row = report['rows'][0]
    assert (row['both_correct'], row['left_only_correct'], row['right_only_correct'], row['both_wrong']) == (1, 2, 3, 16)
    assert row['delta_accuracy'] == 1 / 22
    hard = report['label3_vs_c0'][0]
    assert hard['incremental_right_rescues'] == 2 and hard['lost_left_rescues'] == 1
    assert hard['incremental_right_rescue_rate_expected'] == .2
    assert hard['lost_left_rescue_rate_expected'] == .1
    with pytest.raises(FileExistsError):
        cli.main([*args, '--simulated'])
    assert path.read_bytes() == before
    reverse = _write(tmp_path / 'reverse', reversed(records))
    other = cli.compare([reverse], directory=tmp_path, simulated=True)
    assert other.pop('checkpoints') != report.pop('checkpoints')
    assert other == report


def test_partial_and_independent_telemetry(records, tmp_path):
    # C0-only Q01, C1-only Q02, neither Q00; error at Q03 and null grade at Q04.
    a, b = records[:22], records[22:44]
    b[3].update(error='timeout', final_text=None, correct=None, latency_s=None)
    a[4].update(correct=None, cost_usd=None)
    a[5]['cost_usd'] = None
    left = _write(tmp_path / 'a', [a[1], *a[3:]])
    right = _write(tmp_path / 'b', b[2:])
    report = cli.compare([right, left, tmp_path / 'absent'], directory=tmp_path, simulated=True)
    for row in report['rows']:
        _partition(row, 22)
    for row in report['label3_vs_c0']:
        _partition(row, 10)
    row = report['rows'][0]
    assert row['n_left_only'] == row['n_right_only'] == row['n_neither'] == 1
    assert row['n_matched'] == 19 and row['n_pair_graded'] == 17
    assert row['n_error'] == row['n_unknown'] == 1
    hard = report['label3_vs_c0'][0]
    assert hard['n_pair_graded'] == hard['both_wrong'] == 5
    assert hard['incremental_right_rescues'] == hard['lost_left_rescues'] == 0
    cost, latency = row['telemetry']['cost_usd'], row['telemetry']['latency_s']
    assert cost['n_pair_measured'] == 17 and cost['mean_delta'] == 1
    assert latency['n_pair_measured'] == 18 and latency['mean_delta'] == -1
    empty = report['rows'][-1]
    assert empty['n_neither'] == 22 and empty['delta_accuracy'] is None
    assert empty['telemetry']['cost_usd']['mean_delta'] is None
    assert report['checkpoints'][-1]['status'] == 'missing'


def test_modes_and_null_telemetry(records, tmp_path):
    a, b, c = records[0], records[22], records[44]
    a.update(mode='full', cost_usd=None)
    b.update(tutor_mode='full', latency_s=None, correct=None)
    path = _write(tmp_path / 'mock', [a, b, c])
    matched, mismatch = cli.compare([path], directory=tmp_path, simulated=True)['rows'][:2]
    assert matched['n_matched'] == matched['n_unknown'] == 1
    assert matched['left_accuracy'] is matched['delta_accuracy'] is None
    for field in matched['telemetry'].values():
        assert field['n_pair_measured'] == 0 and field['n_missing'] == 1
        assert field['left_mean'] is field['right_mean'] is field['mean_delta'] is None
    assert mismatch['n_mode_mismatch'] == mismatch['n_both_checkpoints'] == 1
    assert mismatch['n_matched'] == mismatch['n_pair_graded'] == 0
    _partition(mismatch, 22)


@pytest.mark.parametrize('change', [
    {'split': 'test'}, {'label': 2}, {'id': 'unknown'}, {'config': 'C3'}, {'id': 'Q00'},
    {'manifest_sha256': 'a' * 64}, {'mode': 'full'}, {'correct': 1}, {'error': 'oops'},
    {'latency_s': -1}, {'final_text': ''},
])
def test_reject_invalid_even_without_matches(records, tmp_path, change):
    a = _write(tmp_path / 'a', records[:1])
    b = _write(tmp_path / 'b', [{**records[1], **change}])
    with pytest.raises(ValueError):
        cli.compare([a, b], directory=tmp_path, simulated=True)


def test_invalid_sidecar_and_output_alias(records, tmp_path):
    path = _write(tmp_path / 'mock', records)
    sidecar = tmp_path / 'mock.manifest.json'
    with pytest.raises(SystemExit):
        cli.main(['--panel', str(tmp_path), '--checkpoint', str(path), '--simulated', '--output', str(sidecar)])
    assert not sidecar.exists()
    _write(sidecar, [{}])
    with pytest.raises(ValueError, match='manifest'):
        cli.compare([path], directory=tmp_path, simulated=True)


def test_ap10102_pinned_cli_and_runner_scope(tmp_path):
    # Pins independent of the synthetic `records` fixture. AP10102's published
    # full.json identifies AP9403 as its input packet, not as a runner manifest.
    packet = cli.adapter.panel.PACKET
    if not packet.exists():
        pytest.skip('AP10102 input packet not installed')
    manifest = (packet / 'manifest.json').read_bytes()
    questions = (packet / 'questions.jsonl').read_bytes()
    manifest_sha = 'bc4751979bfb9fbe25a39783fcbee0d896d863555fcbc2da2cd6ff0f7891598d'
    questions_sha = '9f03fbdc6580b4cec5017c90b84941ae2a666b1dc9dd1587f012d7ea5f53d4b4'
    scope_sha = 'f38194a6007053894389596ae98fca0d20a5b7b83abc65213ac740c5688ba0fe'
    assert sha256(manifest).hexdigest() == manifest_sha
    assert sha256(questions).hexdigest() == questions_sha
    payload = dict(scope_sha256=scope_sha, scope_count=22, split='val', configs=['C0', 'C1'])
    fp = cli.adapter._digest(payload)
    path = _write(tmp_path / 'mock.jsonl', [
        dict(id=q['id'], label=q['label'], split='val', config=cfg, manifest_sha256=fp,
             final_text='fixture', correct=True)
        for q in map(json.loads, questions.splitlines()) for cfg in payload['configs']])
    sidecar = tmp_path / 'mock.jsonl.manifest.json'
    _write(sidecar, [dict(schema_version=1, payload=payload, fingerprint=fp)])
    out = tmp_path / 'ok.json'
    args = ['--checkpoint', str(path), '--simulated', '--output']
    assert cli.main([*args, str(out)]) == 0
    report = json.loads(out.read_bytes())
    assert report['panel'] == dict(packet='AP9403', checkpoint_checker='AP10102', split='val',
                                   questions=22, by_label={'2': 12, '3': 10}, scope_sha256=scope_sha,
                                   manifest_sha256=manifest_sha, questions_sha256=questions_sha)
    assert report['panel'] == cli.adapter.summarize([path], simulated=True)['panel']
    assert report['rows'][0]['n_pair_graded'] == 22
    assert report['configs'][0]['scope_binding'] == 'sidecar'

    rejected = tmp_path / 'rejected.json'
    # Cohort metadata is not proof of a runner binding, even if the file is genuine.
    sidecar.write_bytes(manifest)
    with pytest.raises(ValueError, match='AP10102: invalid checkpoint manifest'):
        cli.main([*args, str(rejected)])
    payload['scope_sha256'] = questions_sha
    _write(sidecar, [dict(schema_version=1, payload=payload, fingerprint=cli.adapter._digest(payload))])
    with pytest.raises(ValueError, match='AP10102: .*scope'):
        cli.main([*args, str(rejected)])
    assert not rejected.exists()


@pytest.mark.parametrize('packet', ['AP9403', 'AP10102', 'other'])
def test_cli_rejects_self_declared_packet_without_pin(tmp_path, packet):
    questions = _write(tmp_path / 'questions.jsonl', [
        dict(id=str(i), split='val', label=3 if i < 10 else 2, question='mock') for i in range(22)])
    _write(tmp_path / 'manifest.json', [dict(packet=packet, split='val', ids=22, by_label={'2': 12, '3': 10},
        output_sha256={questions.name: sha256(questions.read_bytes()).hexdigest()})])
    out = tmp_path / 'wrong.json'
    with pytest.raises(ValueError, match='AP10102: .*SHA-256'):
        cli.main(['--panel', str(tmp_path), '--simulated', '--output', str(out)])
    assert not out.exists()
