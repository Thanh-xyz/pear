"""Synthetic fixture ratings only, generated from the AP10003 exporter."""
from hashlib import sha256
import json

import pytest

from eval.tutor_blind_review import build_blind_review
from scripts import import_tutor_val_blind_ratings as cli
from tests.test_export_tutor_val_blind_sheet import invoke, panel, run_files, source


@pytest.fixture
def returned(tmp_path, panel, request):
    checkpoints = {}
    for mode in getattr(request, 'param', source.MODES):
        path = tmp_path / mode
        run_files(path, panel[0], mode)
        checkpoints[mode + '_checkpoint'] = path
    packet, audit = source.build(**checkpoints)
    sheet, mapping = invoke(tmp_path, packet, audit)
    sheet.reverse()
    for i, row in enumerate(sheet):
        row.update(reviewer_kind='fixture', reviewer='synthetic', review_status='reviewed',
                   scores=dict.fromkeys(row['scores'], 1 + i % 5))
    paths = dict(packet=tmp_path / 'packet.json', coverage=tmp_path / 'coverage.json',
                 mapping=tmp_path / 'out/private/mapping.json',
                 reference_mapping=tmp_path / 'trusted.json', sheet=tmp_path / 'returned.json')
    paths['reference_mapping'].write_text(json.dumps(mapping))
    paths['sheet'].write_text(json.dumps(sheet))
    return paths, sheet, mapping, packet


def run(paths, out, kind='fixture', entry=cli.main):
    args = ['--output', str(out), '--reviewer-kind', kind]
    for key, path in paths.items():
        args.extend(['--' + key.replace('_', '-'), str(path)])
    entry(args)


def test_roundtrip(returned, tmp_path, capsys):
    paths, sheet, mapping, packet = returned
    out = tmp_path / 'ratings'
    hashes = {k: sha256(p.read_bytes()).hexdigest() for k, p in paths.items()}
    run(paths, out)
    raw = (out / 'ratings.json').read_bytes()
    manifest = json.loads((out / 'manifest.json').read_bytes())
    assert manifest['input_sha256'] == hashes
    assert manifest['ratings_sha256'] == sha256(raw).hexdigest()
    assert manifest['packet_hash'] == packet['packet_hash']
    summary = {'n_ratings': 40, 'by_mode': {'full': 20, 'hint': 20},
               'by_reviewer_kind': {'fixture': 40}}
    assert json.loads(capsys.readouterr().out) == summary
    assert summary.items() <= manifest.items()
    bindings = {e['review_id']: e for e in mapping['entries']}
    expected = []
    for row in sheet:
        entry = bindings[row['review_id']]
        expected.append({**{k: entry[k] for k in ('config', 'id', 'mode', 'payload_hash')},
                         **{k: row[k] for k in ('reviewer', 'reviewer_kind', 'review_status', 'scores')}})
    assert json.loads(raw) == expected
    with pytest.raises(FileExistsError):
        run(paths, out)
    assert (out / 'ratings.json').read_bytes() == raw


@pytest.mark.parametrize('returned', [('hint',), ()], indirect=True, ids=['hint-only', 'empty'])
def test_only_eligible_responses(returned, tmp_path):
    paths, sheet, _, _ = returned
    out = tmp_path / 'ratings'
    if not sheet:
        with pytest.raises(ValueError, match='No eligible responses'):
            run(paths, out)
        assert not out.exists()
        return
    run(paths, out)
    manifest = json.loads((out / 'manifest.json').read_bytes())
    assert manifest['by_mode'] == {'hint': 20}
    assert manifest['by_reviewer_kind'] == {'fixture': 20}
    assert len(json.loads((out / 'ratings.json').read_bytes())) == 20


@pytest.mark.parametrize('case', ['missing', 'missing_field', 'review_id', 'duplicate',
                                  'question', 'mode', 'response', 'rubric', 'rubric_version',
                                  'missing_score', 'blank_reviewer',
                                  'low', 'high', 'kind', 'reference', 'null', 'coverage',
                                  'packet', 'duplicate_key', 'samefile', 'review_status'])
def test_reject(returned, tmp_path, case):
    paths, sheet, mapping, packet = returned
    row = sheet[0]
    if case == 'missing':
        sheet.pop()
    elif case == 'missing_field':
        del row['review_id']
    elif case == 'missing_score':
        row['scores'].popitem()
    elif case == 'blank_reviewer':
        row['reviewer'] = '  '
    elif case == 'duplicate':
        sheet[-1] = row
    elif case in ('low', 'high'):
        row['scores'][next(iter(row['scores']))] = 0 if case == 'low' else 6
    elif case == 'reference':
        _, other = build_blind_review(packet, seed=987)
        paths['reference_mapping'].write_text(json.dumps(other))
    elif case == 'samefile':
        paths['reference_mapping'] = paths['mapping']
    elif case == 'null':
        paths['reference_mapping'].write_text('null')
    elif case in ('packet', 'coverage'):
        obj = json.loads(paths[case].read_bytes())
        obj['packet_hash'] = 'bad'
        paths[case].write_text(json.dumps(obj))
    elif case not in ('kind', 'duplicate_key'):
        row[case] = 'changed'
    data = json.dumps(sheet)
    if case == 'duplicate_key':
        data = data.replace('{', '{"review_id":"ambiguous",', 1)
    paths['sheet'].write_text(data)
    out = tmp_path / 'ratings'
    with pytest.raises(ValueError):
        run(paths, out, 'human' if case == 'kind' else 'fixture')
    assert not out.exists()


@pytest.mark.parametrize('case', ['missing_file', 'invalid_mapping'])
def test_cli_private_errors(returned, tmp_path, capsys, case):
    paths, _, mapping, _ = returned
    if case == 'missing_file':
        paths['mapping'] = tmp_path / 'private-missing.json'
    else:
        mapping['entries'][0]['id'] = 'private-invalid-id'
        paths['mapping'].write_text(json.dumps(mapping))
    out = tmp_path / 'ratings'
    with pytest.raises(SystemExit) as error:
        run(paths, out, entry=cli._entrypoint)
    captured = capsys.readouterr()
    message = str(error.value) + captured.out + captured.err
    assert 'private-' not in message and str(tmp_path) not in message
    assert mapping['entries'][0]['review_id'] not in message
    assert not out.exists()
