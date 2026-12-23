import json
from hashlib import sha256
from itertools import product
from pathlib import Path
from unittest.mock import Mock

import pytest

from scripts.collect_cascade import collect_one, decide_label, export_cascade, next_tier
from src.collection_ledger import Ledger, LedgerBlocked, initialize
from src.labeling import TIERS


@pytest.mark.parametrize('grades', product((False, True), repeat=3))
def test_all_grades(grades):
    assert decide_label(*grades) == (grades.index(True) if any(grades) else 3)


def test_missing_grade():
    with pytest.raises(ValueError):
        decide_label(False, None, False)
    with pytest.raises(ValueError):
        next_tier((False, None))


@pytest.fixture
def job(tmp_path):
    root = tmp_path / 'cascade'
    registry = tmp_path / 'registry.json'
    plan = dict(job_key='offline', dataset_sha256='synthetic', collection_mode='cascade', ordered_ids=['001'],
                input_pins=[], runtime_pins=[], policy=dict(max_http=10,
                max_generation_attempts=5, max_aux_http=1, max_output_tokens=500,
                max_modeled_cost_usd=1))
    slots = [dict(id='001', tier=t, slot_key=f'001/{t}') for t in TIERS]
    initialize(root, plan, slots, registry_path=registry)
    return root, registry


def simulate(ledger, attempt, identifier, tier):
    ledger.http_result(ledger.reserve_http(attempt, 'generation', 20, 0.01), 200)
    return dict(id=identifier, tier=tier, text='synthetic')


@pytest.mark.parametrize('label', range(4))
def test_short_circuit_and_resume(job, label):
    generate = Mock(side_effect=simulate)
    expected = TIERS[:label + 1]

    def grade(row):
        return TIERS.index(row['tier']) == label

    for chunk in ('first', 'resume'):
        with Ledger(*job) as ledger:
            assert collect_one(ledger, '001', chunk, generate, grade) == label
            assert not ledger.pending()
            assert [row['tier'] for row in ledger.responses()] == list(expected)
            statuses = ledger.db.execute('SELECT status FROM slots ORDER BY position')
            assert [r[0] for r in statuses] == ['complete'] * len(expected) + [
                'skipped_cascade'] * (3 - len(expected))
    assert tuple(c.args[-1] for c in generate.call_args_list) == expected


    record = exported(job)
    assert record['label'] == label
    assert record['status'] == 'assigned'
    assert set(record['response_sha256']) == set(expected)
    assert record['skipped'] == list(TIERS[len(expected):])


def exported(job):
    result = export_cascade(*job)
    assert result == export_cascade(*job)
    path = Path(result['path'])
    assert path.name == 'labels-cascade.jsonl'
    assert sha256(path.read_bytes()).hexdigest() == result['sha256']
    return json.loads(path.read_text())


@pytest.mark.parametrize('unknown', TIERS)
def test_unknown_stops_without_skipping(job, unknown):
    generate = Mock(side_effect=simulate)
    for chunk in ('first', 'resume'):
        with Ledger(*job) as ledger:
            assert collect_one(ledger, '001', chunk, generate,
                               lambda row: None if row['tier'] == unknown else False) is None
            assert not ledger.pending()
    assert generate.call_count == TIERS.index(unknown) + 1
    record = exported(job)
    assert record['label'] is None and record['status'] == 'unknown_review'
    assert record['reason'] == f'ungraded_{unknown}'
    assert not record['skipped']


def test_resume_legacy_ungraded(job):
    with Ledger(*job) as ledger:
        attempt = ledger.begin_attempt('001/local', 'legacy')
        ledger.finish_attempt(attempt, 'complete', simulate(ledger, attempt, '001', 'local'))
    generate = Mock(side_effect=AssertionError)
    for chunk in ('resume', 'again'):
        with Ledger(*job) as ledger:
            assert collect_one(ledger, '001', chunk, generate, lambda row: None) is None
    generate.assert_not_called()
    assert exported(job)['status'] == 'unknown_review'


def test_unconfirmed_transport(job):
    def fail_after_dispatch(ledger, attempt, identifier, tier):
        ledger.reserve_http(attempt, 'generation', 20, 0.01)
        raise TimeoutError

    generate = Mock(side_effect=fail_after_dispatch)
    with Ledger(*job) as ledger:
        with pytest.raises(TimeoutError):
            collect_one(ledger, '001', 'first', generate, bool)
        assert ledger.snapshot()['manual_blocked']
        with pytest.raises(LedgerBlocked, match='unresolved_attempts'):
            collect_one(ledger, '001', 'resume', generate, bool)
        generate.assert_called_once()


@pytest.mark.parametrize('exc', [
    LedgerBlocked('cascade_low_ram'),
    LedgerBlocked('cascade_local_digest_drift'),
    ValueError('expired_free_proof'),
])
def test_pre_dispatch_error_does_not_manual_block(job, exc):
    calls = []

    def pre_fail_then_ok(ledger, attempt, identifier, tier):
        calls.append(attempt)
        if len(calls) == 1:
            raise exc
        return simulate(ledger, attempt, identifier, tier)

    generate = Mock(side_effect=pre_fail_then_ok)
    with Ledger(*job) as ledger:
        with pytest.raises(type(exc)):
            collect_one(ledger, '001', 'first', generate, bool)
        assert not ledger.snapshot()['manual_blocked']
        assert ledger.attempt_records()[0]['state'] == 'not_sent'
        with pytest.raises(LedgerBlocked, match='chunk_already_stopped'):
            collect_one(ledger, '001', 'first', generate, bool)
        assert collect_one(ledger, '001', 'resume', generate, bool) == 0


def test_deferred_transport_failure_is_skipped_not_resent(job, tmp_path):
    from scripts.run_cascade import pending_ids
    from src.collection_cloud_defer import apply_defer, propose_defer

    def fail_flash(ledger, attempt, identifier, tier):
        if tier == 'local':
            return simulate(ledger, attempt, identifier, tier)
        ledger.reserve_http(attempt, 'generation', 20, 0.01)
        raise TimeoutError

    root, registry = job
    with Ledger(*job) as ledger:
        with pytest.raises(TimeoutError):
            collect_one(ledger, '001', 'first', fail_flash, lambda row: False)
        attempt = ledger.attempt_records()[-1]['attempt_id']
    proposal = tmp_path / 'defer.json'
    digest = propose_defer(root, attempt, proposal, registry_path=registry)['sha256']
    apply_defer(root, proposal, digest, registry_path=registry)

    generate = Mock(side_effect=AssertionError)
    with Ledger(*job) as ledger:
        assert not ledger.snapshot()['manual_blocked']
        assert pending_ids(ledger) == []
        assert collect_one(ledger, '001', 'resume', generate, lambda row: False) is None
    generate.assert_not_called()
    assert exported(job)['label'] is None
