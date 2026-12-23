from unittest.mock import ANY, MagicMock, Mock, patch

import pytest
import requests

from scripts import cascade_transport as transport
from scripts.collect_cascade import collect_one
from src.collection_ledger import Ledger, LedgerBlocked, initialize
from src.labeling import TIERS


@pytest.fixture
def transport_job(tmp_path, monkeypatch):
    job = tmp_path / 'cascade', tmp_path / 'registry.json'
    model = transport.collection.MODELS['local']
    contract = dict(model=model, generation_config_sha256='offline')
    plan = dict(job_key='offline', dataset_sha256='synthetic', collection_mode='cascade',
                dataset_version='offline', dataset_manifest_sha256='synthetic',
                input_pins=[], runtime_pins=[], ordered_ids=['001'], account='offline',
                contract=dict(tiers=dict(local=contract)), local_model_digest='digest',
                memory_min_available_mib=1, prices=dict(local={'in': 0, 'out': 0}),
                chunk_max_http=10, chunk_deadline_seconds=300, chunk_max_output_tokens=50000,
                chunk_modeled_cost_usd=1, policy=dict(max_http=10, max_generation_attempts=5,
                max_aux_http=2, max_output_tokens=50000, max_modeled_cost_usd=1))
    slots = [dict(id='001', tier=t, slot_key=f'001/{t}') for t in TIERS]
    initialize(job[0], plan, slots, registry_path=job[1])
    clock = Mock(return_value=1800000000.0)
    monkeypatch.setattr(transport, 'time', Mock(time=clock))
    monkeypatch.setattr(transport, 'above_threshold', Mock(return_value=True))
    monkeypatch.setattr(transport.collection, '_profile_contract', Mock())
    monkeypatch.setattr(transport.collection, 'validate_free_evidence', Mock())
    item = dict(id='001', source='offline', split='val', question='1+1?', answer_type='mcq', gold='A')
    monkeypatch.setattr(transport, '_items', Mock(return_value={'001': item}))
    monkeypatch.setattr(transport, 'generation_fingerprint', Mock(return_value='offline'))
    tags = MagicMock(status_code=200, headers={})
    tags.__enter__.return_value = tags
    tags.__exit__.return_value = False
    tags.json.return_value = dict(models=[dict(name=model, digest='digest')])
    http = Mock()
    monkeypatch.setattr(requests.Session, 'request', http)

    def post(prompt, *, system, max_output_tokens, max_retries, **kwargs):
        assert max_retries == 0
        messages = [dict(role='system', content=system), dict(role='user', content=prompt)]
        return requests.post('http://localhost:11434/api/chat', json=dict(
            model=model, messages=messages, stream=False,
            options=dict(temperature=0.0, num_predict=max_output_tokens)))

    monkeypatch.setattr(transport, 'get_client', Mock(return_value=Mock(model=model, generate=post)))
    return job, clock, http, tags


@pytest.fixture
def limited_job(transport_job):
    job, clock, http, tags = transport_job
    rejected = MagicMock(status_code=429, headers={'retry-after': '120'})
    http.side_effect = [tags, rejected]
    sleep = Mock()
    with Ledger(*job, clock=clock) as ledger:
        generate = transport.make_generate(ledger, ledger.plan, None, None, cooldown_sleep=sleep)
        with patch.object(ledger, 'finish_attempt', wraps=ledger.finish_attempt) as finish:
            with pytest.raises(transport.CascadeRateLimited, match='cascade_http_429'):
                collect_one(ledger, '001', 'first', generate, Mock())
        finish.assert_called_once_with(ANY, 'rate_limited', reason='http_429', not_before=clock() + 120)
        assert ledger.snapshot()['not_before_epoch'] == clock() + 120
        sleep.assert_called_once_with(120)
        tags.__exit__.assert_called_once()
        assert http.call_count == 2
    return job, clock


def test_429_finishes_once(limited_job):
    job, clock = limited_job
    with Ledger(*job, clock=clock) as ledger:
        assert ledger.db.execute('SELECT state FROM attempts').fetchone()[0] == 'rate_limited'
        assert ledger.snapshot()['not_before_epoch'] == clock() + 120


def test_resume_only_after_cooldown_in_new_chunk(limited_job):
    job, clock = limited_job

    def success(ledger, attempt, identifier, tier):
        ledger.http_result(ledger.reserve_http(attempt, 'generation', 20, 0.01), 200)
        return dict(id=identifier, tier=tier, text='2')

    generate = Mock(side_effect=success)
    with Ledger(*job, clock=clock) as ledger:
        with pytest.raises(LedgerBlocked, match='rate_limit_cooldown'):
            collect_one(ledger, '001', 'next', generate, bool)
        clock.return_value += 121
        with pytest.raises(LedgerBlocked, match='chunk_already_stopped'):
            collect_one(ledger, '001', 'first', generate, bool)
        generate.assert_not_called()
        assert collect_one(ledger, '001', 'next', generate, bool) == 0
        assert collect_one(ledger, '001', 'replay', generate, bool) == 0
        generate.assert_called_once_with(ledger, ANY, '001', 'local')


@pytest.mark.parametrize('row', [None, {}, {'id': '001', 'text': ''},
                                 {'id': '001', 'text': '  '}, {'id': '001', 'text': []},
                                 {'id': '001', 'text': '2', 'error': 'failed'}])
def test_ungradable_is_unknown(monkeypatch, row):
    monkeypatch.setattr(transport, '_items', Mock(return_value={'001': {}}))
    if isinstance(row, dict):
        row = {**row, 'finish_reason': 'stop'}
    assert transport.make_grade({})(row) is None


@pytest.mark.parametrize('reason,expected', [
    ('length', None), (None, None), ('stop ', None), ('stop', 0), ('EoS', 0), ('completed', 0),
])
def test_finish_reason_controls_grading(transport_job, reason, expected):
    job, clock, http, tags = transport_job
    payload = dict(tier='local', model=transport.collection.MODELS['local'], text='A',
                   finish_reason=reason, error=None, extra={})
    reply = MagicMock(status_code=200, headers={}, **payload)
    reply.json.return_value = dict(model=payload['model'], done=True, done_reason=reason)
    reply.to_dict.return_value = payload
    http.side_effect = [tags, reply]
    with Ledger(*job, clock=clock) as ledger:
        generate = transport.make_generate(ledger, ledger.plan, None, None)
        grade = Mock(wraps=transport.make_grade(ledger.plan))
        assert collect_one(ledger, '001', 'first', generate, grade) == expected
        row = grade.call_args.args[0]
        assert row['finish_reason'] == reason
        if expected is None:
            assert row['pred'] is None and row['correct'] is None
            assert {r[0] for r in ledger.db.execute('SELECT status FROM slots')} == {'unknown_review'}
            assert not ledger.snapshot()['manual_blocked']
        else:
            assert row['pred'] == 'A' and row['correct'] is True
        assert collect_one(ledger, '001', 'replay', generate, grade) == expected
        assert http.call_count == 2


def test_stored_grade_requires_verified_finish(monkeypatch):
    item = dict(gold='A', answer_type='mcq')
    monkeypatch.setattr(transport, '_items', Mock(return_value={'001': item}))
    row = dict(id='001', text='A', pred='A', correct=True)
    assert transport.make_grade({})(row) is None
