"""Synthetic AP9993 round trips, including incomplete runs; no judge."""
import json

import pytest

from eval.tutor_blind_review import SHEET_FIELDS, validate_blind_mapping
from eval.tutor_review_packet import _hash, build_tutor_review_packet
from scripts import build_tutor_val_review_packet as source
from scripts import export_tutor_val_blind_sheet as cli
from tests.test_build_tutor_val_review_packet import panel, run_files, write_rows


def invoke(root, packet, audit, name='out'):
    paths = [root / 'packet.json', root / 'coverage.json']
    for path, obj in zip(paths, (packet, audit)):
        path.write_text(json.dumps(obj))
    before = [p.read_bytes() for p in paths]
    out = root / name
    cli.main(['--packet', str(paths[0]), '--audit', str(paths[1]), '--seed', '123',
              '--output', str(out)])
    assert before == [p.read_bytes() for p in paths]
    return (json.loads((out / 'sheet.json').read_text()),
            json.loads((out / 'private/mapping.json').read_text()))


@pytest.mark.parametrize('case,n', [('both', 40), ('hint', 20), ('partial', 38), ('empty', 0)])
def test_roundtrip(tmp_path, panel, case, n):
    checkpoints = {}
    for mode in source.MODES:
        if case == 'empty' or (case == 'hint' and mode == 'full'):
            continue
        path = tmp_path / mode
        rows = run_files(path, panel[0], mode)
        if case == 'partial' and mode == 'hint':
            rows.pop()
            rows[0]['verify_passed'] = False
            write_rows(path, rows)
        checkpoints[mode + '_checkpoint'] = path
    packet, audit = source.build(**checkpoints)
    sheet, mapping = invoke(tmp_path, packet, audit)
    assert (sheet, mapping) == invoke(tmp_path, packet, audit, 'again')
    assert len(sheet) == len(mapping['entries']) == n
    assert all(set(row) == SHEET_FIELDS and row['review_status'] == 'not_reviewed'
               and len(row['scores']) == 4 and set(row['scores'].values()) == {None}
               for row in sheet)
    bindings = {e['review_id']: (e['id'], e['mode']) for e in mapping['entries']}
    assert set(bindings.values()) == {(qid, m) for qid, r in audit['by_id'].items()
                                      for m in source.MODES if r[m] == 'eligible'}
    for row in sheet:
        qid, mode = bindings[row['review_id']]
        assert row['mode'] == mode and row['response'] == f'  Gợi ý {mode} {qid}\n'
    validate_blind_mapping(packet, mapping)
    with pytest.raises(FileExistsError):
        invoke(tmp_path, packet, audit)
    if n:
        mapping['entries'][0]['id'] = 'changed'
        mapping.pop('mapping_hash')
        mapping['mapping_hash'] = _hash(mapping)
        with pytest.raises(ValueError):
            validate_blind_mapping(packet, mapping)


@pytest.mark.parametrize('field', ['packet_hash', 'split', 'config', 'rubric_version',
                                   'panel_manifest_sha256', 'scope_sha256', 'eligible',
                                   'paired_ids', 'by_id', 'question', 'gold_answer', 'manifest'])
def test_reject_before_writing(tmp_path, panel, field):
    path = tmp_path / 'full'
    run_files(path, panel[0], 'full')
    packet, audit = source.build(full_checkpoint=path)
    if field in ('question', 'gold_answer'):
        samples = [i['payload'] for i in packet['items']]
        samples[0][field] = 'changed'
        packet = build_tutor_review_packet(samples, rubric_version=audit['rubric_version'])
        audit['packet_hash'] = packet['packet_hash']
    elif field == 'manifest':
        (tmp_path / 'manifest.json').write_text('{}')
    elif field == 'by_id':
        audit['by_id']['000'].update(full='missing', hint='eligible')
    else:
        audit[field] = 19 if field == 'eligible' else 'changed'
    with pytest.raises(ValueError):
        invoke(tmp_path, packet, audit)
    assert not (tmp_path / 'out').exists()
