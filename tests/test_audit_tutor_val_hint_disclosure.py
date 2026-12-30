"""Synthetic AP9993 round trip only."""
import json

import pytest

from scripts import audit_tutor_val_hint_disclosure as adapter
from scripts import build_tutor_val_review_packet as source
from tests.test_build_tutor_val_review_packet import pin_panel, run_files, write_rows


@pytest.fixture
def evidence(tmp_path, monkeypatch):
    questions = [dict(id=f'{i:03}', question='private question', gold='987654',
                      label=2, split='val', review_status='not_reviewed') for i in range(20)]
    questions[3]['gold'] = r'\frac{1}{2}'
    questions[4]['question'] += ' 987654'
    jobs = [dict(id=q['id'], mode=m, split='val', config='C3', status='not_run',
                 review_status='not_reviewed') for q in questions for m in source.MODES]
    pin_panel(tmp_path, monkeypatch, questions, jobs)
    for mode in source.MODES:
        path = tmp_path / mode
        rows = run_files(path, questions, mode)
        rows[0]['final_text'] = 'private response 987654, 987654'
        if mode == 'hint':
            rows[2]['verify_passed'] = False
            rows[4]['final_text'] = '987654'
            rows = rows[:5]
        write_rows(path, rows)
    return tmp_path


def build(root, hint=True):
    out = root / 'review'
    args = ['--full-checkpoint', str(root / 'full'), '--output', str(out)]
    if hint:
        args.extend(['--hint-checkpoint', str(root / 'hint')])
    source.main(args)
    return out / 'packet.json', out / 'coverage.json'


def test_redacted_tables(evidence):
    packet, audit = build(evidence)
    output = evidence / 'report.json'
    args = ['--packet', str(packet), '--audit', str(audit), '--output', str(output)]
    adapter.main(args)
    text = output.read_text()
    assert '987654' not in text and 'private' not in text and 'excerpt' not in text
    report = json.loads(text)
    assert report['review_status'] == 'not_reviewed'
    assert report['n_findings'] == 3 and report['n_with_candidates'] == 2
    assert report['manual_review_ids'] == ['000', '003', '004']
    assert report['warning_id_counts'] == dict(literal_match=1, literal_also_in_question=1,
                                               unsupported_gold_literal=1)
    rows = report['by_id']
    assert len(rows) == 20 and rows[0]['matches'] == 2 and rows[1]['matches'] == 0
    assert all(rows[i]['matches'] is None for i in (2, 3, 5))
    assert report['by_mode']['full']['out_of_scope'] == 20
    hint = report['by_mode']['hint']
    assert (hint['scanned'], hint['unscannable'], hint['errors'], hint['missing']) == (3, 1, 1, 15)
    with pytest.raises(FileExistsError):
        adapter.main(args)


def test_full_only(evidence):
    report = adapter.diagnose(*build(evidence, hint=False))
    assert report['by_mode']['hint']['missing'] == 20
    assert report['manual_review_ids'] == []
    assert all(row['matches'] is None for row in report['by_id'])


@pytest.mark.parametrize('field', ['packet_hash', 'scope_sha256', 'panel_manifest_sha256',
                                   'eligible', 'by_id', 'payload'])
def test_invalid_before_scan(evidence, field, monkeypatch):
    packet, audit = build(evidence)
    path = packet if field == 'payload' else audit
    data = json.loads(path.read_text())
    if field == 'payload':
        data['items'][0]['payload']['response'] = 'changed'
    elif field == 'by_id':
        data[field]['005'], data[field]['001'] = data[field]['001'], data[field]['005']
    else:
        data[field] = 'incorrect'
    path.write_text(json.dumps(data))
    monkeypatch.setattr(adapter, 'triage_tutor_hint_disclosure', lambda _: pytest.fail('early scan'))
    with pytest.raises(ValueError):
        adapter.diagnose(packet, audit)
