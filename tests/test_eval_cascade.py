import json

import pytest

from scripts.eval_cascade import main, summarize


PLAN = dict(ordered_ids=['01'], collection_mode='cascade')


@pytest.fixture
def first_correct():
    return dict(id='01', status='assigned', label=0, correct_local=True,
                response_sha256={'local': 'a' * 64}, skipped=['flash', 'pro'],
                slot_status=dict(local='complete', flash='skipped_cascade', pro='skipped_cascade'))


def test_export_skipped(tmp_path, first_correct, capsys):
    plan = tmp_path / 'plan.json'
    plan.write_text(json.dumps(PLAN))
    path = tmp_path / 'labels-cascade.jsonl'
    path.write_text(json.dumps(first_correct) + '\n')
    main(['--plan', str(plan), '--from-export', str(path)])
    result = json.loads(capsys.readouterr().out)
    assert result['accuracy'] == result['assigned'] == result['tiers']['local']['graded'] == 1
    assert result['unknown_review'] == result['incomplete'] == 0
    assert result['skipped_by_id'] == {'01': ['flash', 'pro']}
    for tier in ('flash', 'pro'):
        counts = result['tiers'][tier]
        assert counts['graded'] == counts['responses'] == 0
        assert counts['accuracy'] is counts['mean_cost_usd'] is None


def test_ungraded_and_pending(first_correct):
    first_correct.update(status='unknown_review', label=None, correct_local=None, skipped=[],
                         slot_status=dict.fromkeys(['local', 'flash', 'pro'], 'unknown_review'))
    result = summarize([first_correct], dict(PLAN, ordered_ids=['01', '02']))
    assert result['unknown_review'] == result['incomplete'] == 1
    assert result['accuracy'] is None
    assert result['tiers']['local']['responses'] == 1
    assert result['tiers']['flash']['responses'] == 0


def test_reject_fake_skipped_grade(first_correct):
    with pytest.raises(ValueError, match='skipped'):
        summarize([dict(first_correct, correct_flash=False)], PLAN)


def test_all_wrong(first_correct):
    tiers = ['local', 'flash', 'pro']
    first_correct.update(label=3, correct_local=False, correct_flash=False, correct_pro=False,
                         response_sha256=dict.fromkeys(tiers, 'a' * 64), skipped=[],
                         slot_status=dict.fromkeys(tiers, 'complete'))
    result = summarize([first_correct], PLAN)
    assert result['accuracy'] == 0
    assert result['label_counts']['3'] == 1


def test_zero_assigned():
    report = summarize([], PLAN)
    assert report['assigned'] == 0 and report['accuracy'] is None
    assert report['accuracy_reason'] == 'no_assigned_ids'


def test_heldout_local_alone_is_incomplete():
    row = dict(id='01', label_status='assigned', label=0, correct_local=True,
               response_status_local='valid', response_record_sha256_local='a' * 64)
    result = summarize([row], {'ordered_ids': ['01']})
    assert result['assigned'] == 0 and result['incomplete'] == 1
    assert result['accuracy'] is None and result['accuracy_reason'] == 'missing_required_evidence'
    assert result['missing_required_evidence_by_tier'] == {'flash': 1, 'pro': 1}
    assert result['tiers']['local']['graded'] == 1
    assert result['tiers']['flash']['accuracy'] is None


@pytest.mark.parametrize('digest', [None, '', 'z' * 64, 'abc'])
def test_cascade_missing_digest(first_correct, digest):
    first_correct['response_sha256']['local'] = digest
    result = summarize([first_correct], PLAN)
    assert result['assigned'] == 0 and result['incomplete'] == 1
    assert result['accuracy'] is None and result['accuracy_reason'] == 'missing_required_evidence'
    assert result['tiers']['local']['graded'] == result['tiers']['local']['responses'] == 0
    assert result['tiers']['local']['accuracy'] is None


def test_missing_required_slot(first_correct):
    del first_correct['slot_status']['local']
    result = summarize([first_correct], PLAN)
    assert result['accuracy'] is None and result['incomplete'] == 1


def test_split_and_mixed_skips(tmp_path, first_correct):
    from hashlib import sha256

    path = tmp_path / 'dataset.jsonl'
    path.write_text('{"id":"02","split":"test"}\n{"id":"01","split":"val"}\n')
    plan = dict(PLAN, ordered_ids=['01', '02'], dataset_path=str(path),
                dataset_sha256=sha256(path.read_bytes()).hexdigest())
    second = dict(first_correct, id='02', label=1, correct_local=False, correct_flash=True,
                  response_sha256=dict(local='a' * 64, flash='b' * 64), skipped=['pro'],
                  slot_status=dict(local='complete', flash='complete', pro='skipped_cascade'))
    result = summarize([first_correct, second], plan)
    assert result['assigned_by_split'] == {'val': 1, 'test': 1}
    flash, pro = result['tiers']['flash'], result['tiers']['pro']
    assert flash['graded'] == flash['skipped_cascade'] == flash['accuracy'] == 1
    assert pro['skipped_cascade'] == 2 and pro['graded'] == 0
    assert flash['mean_cost_usd'] is pro['mean_cost_usd'] is pro['accuracy'] is None
    assert pro['accuracy_reason'] == 'no_graded_responses'
    with pytest.raises(ValueError, match='Split mismatch'):
        summarize([dict(first_correct, split='test')], plan)
    path.write_text('')
    with pytest.raises(ValueError, match='Dataset digest'):
        summarize([first_correct], plan)
