import hashlib
import json

import pytest

from eval.cache_pair_review import load_pair_packet, validate_pair_packet
from scripts.build_cache_pair_review_packet import build_review_packet, main
from scripts.live_cache_paraphrase_pairs import check_pair, digest


def write(path, rows):
    path.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows), encoding='utf-8')


@pytest.fixture
def sample(tmp_path):
    train, pairs = tmp_path / 'train.jsonl', tmp_path / 'pairs.jsonl'
    base = dict(id='0007', source='A', group_id='001', split='train',
                question=r' Tính $x^2 + 3$? ', gold='03')
    write(train, [base])
    rows = []
    for kind, text in [('paraphrase', r' $x^2 + 3$ bằng gì? '),
                       ('number_changed', r' Tính $x^2 + 4$? ')]:
        rows.append(dict(id=base['id'], group_id='001', source='A', split='train',
                         pair_type=kind, text=text, text_sha256=digest(text),
                         original_sha256=digest(base['question']),
                         input_sha256=hashlib.sha256(train.read_bytes()).hexdigest(),
                         check=check_pair(base['question'], text, kind)))
    write(pairs, rows)
    return train, pairs, base, rows


def test_cli_roundtrip(sample, tmp_path, capsys):
    train, pairs, base, rows = sample
    output = tmp_path / 'packet.json'
    args = ['--train', str(train), '--pairs', str(pairs), '--output', str(output)]
    assert main(args) == 0
    packet = load_pair_packet(output)
    audit = json.loads(capsys.readouterr().out)
    assert audit['packet_hash'] == packet['packet_hash']
    assert audit['accepted_pairs'] == 2 and audit['originals'] == 1
    assert audit['rejected_rows'] == audit['missing_pairs'] == 0
    assert validate_pair_packet(packet) == {'rows': 2, 'reviewed_rows': 0}
    for row, case in zip(rows, packet['cases']):
        assert case['base_id'] == '0007' and case['base_question'] == base['question']
        assert case['query_question'] == row['text'] and case['proposed_label'] == row['pair_type']
        assert case['provenance']['group_id'] == '001' and 'gold' not in case['provenance']
        assert case['confirmed_label'] is None and case['review_status'] == 'not_reviewed'
    with pytest.raises(FileExistsError):
        main(args)


@pytest.mark.parametrize('field,value', [('source', 'B'), ('group_id', '1'), ('split', 'test'),
                                         ('id', 7), ('id', '7'), ('pair_type', 'negative'),
                                         ('original_sha256', 'bad'), ('text_sha256', 'bad'),
                                         ('input_sha256', 'bad'), ('check', {'passed': False})])
def test_reject_tampering(sample, field, value):
    train, pairs, _, rows = sample
    rows[0][field] = value
    write(pairs, rows)
    packet, audit = build_review_packet(train, pairs)
    assert audit['rejected_rows_by_reason'] == {field: 1}
    assert [c['proposed_label'] for c in packet['cases']] == ['number_changed']


def test_recompute_check_and_reject_all_duplicates(sample, tmp_path, capsys):
    train, pairs, _, rows = sample
    rows[0].update(text='Changed 22', text_sha256=digest('Changed 22'))
    write(pairs, rows + [rows[1]])
    output = tmp_path / 'empty.json'
    assert main(['--train', str(train), '--pairs', str(pairs), '--output', str(output)]) == 1
    assert not output.exists()
    audit = json.loads(capsys.readouterr().out)
    assert audit['rejected_rows_by_reason'] == {'check': 1, 'duplicate': 2}
    assert audit['rejected_pairs'] == 2 and audit['rejected_rows'] == 3


def test_selection_missing_and_upstream_rejections(sample, tmp_path):
    train, pairs, base, rows = sample
    del base['split']
    originals = [base, dict(base, id='008', group_id='002'), dict(base, id='009', group_id='003')]
    write(train, originals)
    sha = hashlib.sha256(train.read_bytes()).hexdigest()
    selected = [dict(id=b['id'], group_id=b['group_id'], source='A', question_sha256=digest(b['question']))
                for b in originals[:2]]
    manifest = dict(selected=selected, split='train', count=2, input_sha256=sha)
    write(tmp_path / 'selection.json', [manifest])
    write(pairs, [dict(rows[0], input_sha256=sha)])
    write(tmp_path / 'rejected.jsonl', [dict(rows[1], input_sha256=sha, check={'passed': False}),
                                       dict(id='008', reason='provider_or_json_error')])
    packet, audit = build_review_packet(train, pairs)
    assert len(packet['cases']) == 1 and audit['originals'] == 2
    assert audit['by_type']['paraphrase'] == dict(accepted=1, missing=1, rejected=0)
    assert audit['by_type']['number_changed'] == dict(accepted=0, missing=1, rejected=1)
    assert audit['provider_error_rows'] == 1 and audit['missing_pairs'] == 2
    selected[0]['question_sha256'] = 'bad'
    write(tmp_path / 'selection.json', [manifest])
    with pytest.raises(ValueError, match='Selection'):
        build_review_packet(train, pairs)


@pytest.mark.parametrize('change', [{'split': 'val'}, {'split': None}, {'id': 7}, {}])
def test_bad_train_or_duplicate(sample, change):
    train, pairs, base, _ = sample
    write(train, [dict(base, **change)] if change else [base, base])
    with pytest.raises(ValueError):
        build_review_packet(train, pairs)
