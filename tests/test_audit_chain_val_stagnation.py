from hashlib import sha256
import json

import pytest

from scripts import audit_chain_val_stagnation as cli


def write(path, rows):
    path.write_text(''.join(json.dumps(r) + '\n' for r in rows), encoding='utf-8')
    return path


@pytest.fixture
def packet(tmp_path, monkeypatch):
    rows = [dict(id=f'Q{i}', label=2 if i < 12 else 3, split='val', question=f'fixture {i}')
            for i in range(22)]
    questions = write(tmp_path / 'questions.jsonl', rows)
    raw = json.dumps(dict(split='val', ids=22, by_label={'2': 12, '3': 10},
                          output_sha256={'questions.jsonl': sha256(questions.read_bytes()).hexdigest()})).encode()
    (tmp_path / 'manifest.json').write_bytes(raw)
    monkeypatch.setattr(cli.panel.panel, 'MANIFEST_SHA256', sha256(raw).hexdigest())
    return rows


def record(q, texts='AA', **changes):
    traces = [dict(step='analyze', attempt=1)]
    for i, text in enumerate(texts, 1):
        traces.extend([dict(step='solve', attempt=i, text=text),
                       dict(step='verify', attempt=i, parsed_json={'hop_le': i == len(texts)})])
    row = dict(q, config='C2', simulated=True, manifest_sha256='a' * 64, traces=traces, total_calls=len(traces),
               final_text='private', verify_loops=len(texts))
    row.update(changes)
    return row


def test_cli_coverage(packet, tmp_path):
    failed = record(packet[1], error='step_error', final_text=None, total_calls=4, verify_loops=1)
    failed['traces'].pop()
    failed['traces'][-1]['error'] = 'private'
    path = write(tmp_path / 'shard', [record(packet[0]), failed, record(packet[2], traces=None),
                 record(packet[12], 'ABA'), record(packet[13], 'AB'), record(packet[14], 'AAA'),
                 record(packet[15], 'AB', total_calls=9)])
    out = tmp_path / 'out.json'
    args = ['--panel', str(tmp_path), '--checkpoint', str(path), '--output', str(out), '--simulated']
    assert cli.main(args) == 0
    raw = out.read_bytes()
    assert b'private' not in raw
    rows = {r['config']: r for r in json.loads(raw)['rows']}
    assert rows['C2-mix']['n_unknown'] == 22
    r = rows['C2']
    assert (r['observed'], r['missing'], r['n_unknown'], r['n_confirmed_no_repeat']) == (7, 15, 18, 1)
    assert (r['n_records_with_findings'], r['n_findings']) == (3, 4)
    assert (r['n_consecutive_repeat'], r['n_return_to_earlier']) == (3, 1)
    assert r['sufficient_coverage'] == 5 / 22 and r['complete_coverage'] == 4 / 22
    assert r['by_label']['2']['n_unknown'] == 11
    assert r['by_label']['2']['sufficient_coverage'] == 1 / 12
    assert r['by_label']['3']['complete_coverage'] == 3 / 10
    with pytest.raises(FileExistsError):
        cli.main(args)
    assert out.read_bytes() == raw
    with pytest.raises(SystemExit):
        cli.main(args + ['--real'])


@pytest.mark.parametrize('change', [dict(id='outside'), dict(split='test'), dict(label=3),
                                    dict(manifest_sha256='b' * 64), dict(simulated=False)])
def test_reject_shard(packet, tmp_path, change):
    paths = [write(tmp_path / 'a', [record(packet[0], simulated=True)]),
             write(tmp_path / 'b', [record(packet[1], **change)])]
    with pytest.raises(ValueError):
        cli.audit(paths, simulated=True, directory=tmp_path)


def test_runner_binding(packet, tmp_path):
    _, _, scope = cli.panel._panel(tmp_path)
    payload = dict(scope_sha256=scope, scope_count=22, configs=['C2-mix'], split='val')
    fp = cli.panel._digest(payload)
    runner = record(packet[0], manifest_sha256=fp, config='C2-mix')
    del runner['simulated']  # Legacy runner rows carry no fixture marker.
    path = write(tmp_path / 'a', [runner])
    with pytest.raises(ValueError, match='sidecar'):
        cli.audit([path], simulated=False, directory=tmp_path)
    sidecar = tmp_path / 'a.manifest.json'
    write(sidecar, [dict(schema_version=1, payload=payload, fingerprint=fp)])
    result = cli.audit([path], simulated=False, directory=tmp_path)
    assert result['rows'][-1]['n_findings'] == 1
    fixture = write(tmp_path / 'fixture', [record(packet[1], simulated=True)])
    with pytest.raises(ValueError, match='simulated provenance'):
        cli.audit([path, fixture], simulated=True, directory=tmp_path)
    payload['scope_sha256'] = '0' * 64
    write(sidecar, [dict(schema_version=1, payload=payload, fingerprint=cli.panel._digest(payload))])
    with pytest.raises(ValueError, match='scope'):
        cli.audit([path], simulated=False, directory=tmp_path)
