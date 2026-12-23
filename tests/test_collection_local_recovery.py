import copy
from datetime import datetime, timezone
from hashlib import sha256
import json
import sqlite3

import pytest

from src.collection_ledger import Ledger, LedgerBlocked, initialize
from src.collection_local_recovery import apply, propose, validate_cancel, read_journal
from src.collection_extended import extended_factory, operational_proof, verify_operational


def journal(created):
    epoch = datetime.fromisoformat(created).timestamp()
    messages = [(1, 'slot launch_slot_: id  0 | task 7 | processing task, is_child = 0'),
                (90.1, '[GIN] now | 500 | 1m30s | 127.0.0.1 | POST "/api/chat"'),
                (90.2, 'srv stop: cancel task, id_task = 7'),
                (90.3, 'slot release: id  0 | task 7 | stop processing: n_tokens = 1005, truncated = 0'),
                (90.3, 'srv update_slots: all slots are idle')]
    return [{'_PID': '123', '_BOOT_ID': 'a'*32, '_SYSTEMD_USER_UNIT': 'ollama.service',
             '__CURSOR': f'cursor{i}', '__REALTIME_TIMESTAMP': str(int((epoch+t)*1e6)),
             '__MONOTONIC_TIMESTAMP': str(int(t*1e6)), 'MESSAGE': m}
            for i,(t,m) in enumerate(messages)]


@pytest.fixture
def case(tmp_path):
    job, registry = tmp_path/'job', tmp_path/'registry.json'
    plan = {'job_key':'cancel-case','dataset_sha256':'a'*64,'runtime_pins':[], 'input_pins':[],
            'policy':{'max_http':50,'max_aux_http':5,'max_generation_attempts':10,
                      'max_output_tokens':10000,'max_modeled_cost_usd':5}}
    initialize(job, plan, [{'id':'q1','tier':'local','slot_key':'q1/local'},
                           {'id':'q2','tier':'local','slot_key':'q2/local'}], registry_path=registry)
    with Ledger(job,registry_path=registry) as ledger:
        attempt=ledger.begin_attempt('q1/local','old-chunk')
        http=ledger.reserve_http(attempt,'generation',output_tokens=1024)
        ledger.finish_attempt(attempt,'uncertain',reason='client_or_transport_error')
        created=ledger.db.execute('select created_at from http').fetchone()[0]
        before=ledger.snapshot()
    rows=journal(created)
    return {'job':job,'registry_path':registry,'attempt':attempt,'proof':tmp_path/'proposal.json',
            'reader':lambda start,end:copy.deepcopy(rows), 'rows':rows,'before':before,'http':http}


def proposal(c):
    return propose(c['job'],c['attempt'],c['proof'],registry_path=c['registry_path'],journal_reader=c['reader'])


def commit(c,p):
    return apply(c['job'],c['proof'],p['sha256'],registry_path=c['registry_path'],journal_reader=c['reader'])


def state(c):
    with sqlite3.connect(c['job']/'ledger.sqlite') as db:
        return {table:db.execute('select * from '+table).fetchall() for table in ('attempts','http','slots','meta','stopped_chunks')}


def test_apply_preserves_history_counters_original_files_and_is_idempotent(case):
    c=case;before=state(c);original={p:(c['job']/p).read_bytes() for p in ('plan.json','slots.json')}
    p=proposal(c);assert state(c)==before
    r=commit(c,p);assert r['status']=='CANCEL_RECONCILED_PENDING_NO_DISPATCH'
    after=state(c)
    assert all(before[k]==after[k] for k in before if k!='slots')
    assert all((c['job']/p).read_bytes()==v for p,v in original.items())
    with Ledger(c['job'],registry_path=c['registry_path']) as l:
        assert l.snapshot()['slot_counts']=={'pending':2}
        assert not l.snapshot()['manual_blocked']
        for key,value in c['before'].items():
            if key not in ('manual_blocked','slot_counts'):assert l.snapshot()[key]==value
        assert l.responses()==[]
        with pytest.raises(LedgerBlocked,match='stopped'):l.begin_attempt('q1/local','old-chunk')
    assert commit(c,p)['status']=='ALREADY_APPLIED'
    assert state(c)==after


@pytest.mark.parametrize('mutation', ['cloud','wrong_state','wrong_reason','prior','http200','http429','native','no_post','response'])
def test_unsafe_attempts_refuse_without_mutation(case,mutation):
    c=case
    with sqlite3.connect(c['job']/'ledger.sqlite') as db:
        if mutation=='cloud':db.execute("update attempts set tier='flash'")
        elif mutation=='wrong_state':db.execute("update attempts set state='blocked'")
        elif mutation=='wrong_reason':db.execute("update attempts set reason='http_401'")
        elif mutation=='http200':db.execute('update http set status_code=200')
        elif mutation=='http429':db.execute('update http set status_code=429')
        elif mutation=='no_post':db.execute("update http set kind='metadata'")
        elif mutation=='response':db.execute("update attempts set response='{}'")
        elif mutation=='prior':db.execute("insert into attempts select 'prior',slot_key,tier,'other',state,response,response_sha256,reason,created_at from attempts")
        elif mutation=='native':
            (c['job']/'transport').mkdir();(c['job']/'transport'/f"{c['http']}.json").write_text('{}')
    before=state(c)
    with pytest.raises(LedgerBlocked):proposal(c)
    assert state(c)==before


@pytest.mark.parametrize('mutation',['missing_cancel','success','second_post','task_mismatch','no_idle','different_pid','clock','wrong_unit','missing_launch','unfinished_release'])
def test_journal_must_show_single_correlated_terminal_cancellation(case,mutation):
    rows=case['rows']
    if mutation=='missing_cancel':del rows[2]
    elif mutation=='success':rows[1]['MESSAGE']=rows[1]['MESSAGE'].replace('500','200')
    elif mutation=='second_post':rows.insert(2,copy.deepcopy(rows[1]))
    elif mutation=='task_mismatch':rows[2]['MESSAGE']=rows[2]['MESSAGE'].replace('7','8')
    elif mutation=='no_idle':rows.pop()
    elif mutation=='different_pid':rows[2]['_PID']='124'
    elif mutation=='clock':rows[1]['__REALTIME_TIMESTAMP']=str(int(rows[1]['__REALTIME_TIMESTAMP'])+100_000_000)
    elif mutation=='wrong_unit':rows[1]['_SYSTEMD_USER_UNIT']='other.service'
    elif mutation=='missing_launch':del rows[0]
    elif mutation=='unfinished_release':del rows[3]
    before=state(case)
    with pytest.raises(LedgerBlocked):proposal(case)
    assert state(case)==before


def test_apply_rereads_system_journal_and_refuses_tampering(case):
    p=proposal(case);case['rows'][2]['MESSAGE']='changed';before=state(case)
    with pytest.raises(LedgerBlocked):commit(case,p)
    assert state(case)==before


def test_stale_ledger_evidence_refused(case):
    p=proposal(case)
    with sqlite3.connect(case['job']/'ledger.sqlite') as db:db.execute("update meta set value='true' where key='not_before'")
    before=state(case)
    with pytest.raises((LedgerBlocked,ValueError)):commit(case,p)
    assert state(case)==before


def test_trigger_fault_rolls_back_slot_and_event(case):
    p=proposal(case)
    with sqlite3.connect(case['job']/'ledger.sqlite') as db:
        db.execute("CREATE TRIGGER bad_event AFTER UPDATE ON slots BEGIN UPDATE http SET output_tokens=0; END")
    before=state(case)
    with pytest.raises(LedgerBlocked,match='history_or_counter'):commit(case,p)
    assert state(case)==before


def test_proof_hash_and_extension_pins_are_required(case):
    p=proposal(case);before=state(case)
    with pytest.raises(LedgerBlocked,match='proof_hash'):commit(case,{'sha256':'0'*64})
    data=json.loads(case['proof'].read_text());data['evidence']['extension_pins'][0]['sha256']='0'*64
    case['proof'].write_text(json.dumps(data))
    with pytest.raises(ValueError):commit(case,{'sha256':sha256(case['proof'].read_bytes()).hexdigest()})
    assert state(case)==before


def test_timeout_extension_changes_only_local_operational_argument():
    calls=[]
    class Client:
        model='same'
        def generate(self,*a,**k):calls.append((a,k));return 'response'
    c=extended_factory('local',lambda tier:Client())
    assert c.generate('prompt',system='same',request_timeout_s=90,max_output_tokens=1024)=='response'
    assert calls==[(('prompt',),{'system':'same','request_timeout_s':180,'max_output_tokens':1024})]
    with pytest.raises(ValueError):c.generate('prompt',request_timeout_s=999)
    extended_factory('flash',lambda tier:Client()).generate('p',request_timeout_s=60)
    assert calls[-1][1]['request_timeout_s']==60


def test_cached_client_is_never_mutated_or_double_wrapped():
    calls=[]
    class Client:
        def generate(self,*args,**kwargs):calls.append(kwargs['request_timeout_s'])
    client=Client();original=client.generate
    for _ in range(3):extended_factory('local',lambda tier:client).generate('p',request_timeout_s=90)
    assert calls==[180,180,180] and client.generate==original


@pytest.mark.parametrize('has_http',[False,True])
def test_zero_http_local_exception_recovery_cannot_reopen_post(case,has_http):
    c=case
    with sqlite3.connect(c['job']/'ledger.sqlite') as db:
        db.execute("update attempts set state='blocked',reason='worker_exception'")
        db.execute("update slots set status='blocked',reason='worker_exception' where slot_key='q1/local'")
        if not has_http:db.execute('delete from http')
    before=state(c)
    if has_http:
        with pytest.raises(LedgerBlocked):propose(c['job'],c['attempt'],c['proof'],registry_path=c['registry_path'],zero_http=True)
        assert state(c)==before
    else:
        p=propose(c['job'],c['attempt'],c['proof'],registry_path=c['registry_path'],zero_http=True)
        assert commit(c,p)['status']=='CANCEL_RECONCILED_PENDING_NO_DISPATCH'
        assert state(c)['attempts']==before['attempts'] and state(c)['http']==before['http']


def test_operational_proof_binds_job_plan_module_and_timeout(case):
    c=case;path=c['proof'];h=operational_proof(c['job'],path);verify_operational(c['job'],path,h)
    data=json.loads(path.read_text());data['local_timeout_s']=999;path.write_text(json.dumps(data))
    with pytest.raises(ValueError):verify_operational(c['job'],path,sha256(path.read_bytes()).hexdigest())


def test_journalctl_dates_render_as_utc_for_local_systemd(monkeypatch):
    import types
    import src.collection_local_recovery as module
    calls=[]
    def run(argv,**kw):calls.append(argv);return types.SimpleNamespace(stdout='')
    monkeypatch.setattr(module.subprocess,'run',run)
    assert read_journal('2026-12-08T13:00:00.123456+07:00','2026-12-08T13:01:00+07:00')==[]
    assert calls[0][calls[0].index('--since')+1]=='2026-12-08 06:00:00.123456 UTC'
    assert calls[0][calls[0].index('--until')+1]=='2026-12-08 06:01:00.000000 UTC'


def test_crash_after_generation_intent_local_cancel_recovers_and_rejects_200():
    created_at='2026-12-09T05:47:51.504700+00:00'
    t0=datetime.fromisoformat(created_at).timestamp()
    rows=[
        {'__CURSOR':'c1','__REALTIME_TIMESTAMP':str(int((t0+0.1)*1e6)),'__MONOTONIC_TIMESTAMP':'1','_BOOT_ID':'a'*32,'_PID':'2872','_SYSTEMD_USER_UNIT':'ollama.service','MESSAGE':'slot launch_slot_: id 0 | task 11975 | processing task, is_child = 0'},
        {'__CURSOR':'c2','__REALTIME_TIMESTAMP':str(int((t0+10.77)*1e6)),'__MONOTONIC_TIMESTAMP':'2','_BOOT_ID':'a'*32,'_PID':'2872','_SYSTEMD_USER_UNIT':'ollama.service','MESSAGE':'[GIN] 2026/12/09 - 12:48:02 | 500 | 10.77s | 127.0.0.1 | POST "/api/chat"'},
        {'__CURSOR':'c3','__REALTIME_TIMESTAMP':str(int((t0+10.81)*1e6)),'__MONOTONIC_TIMESTAMP':'3','_BOOT_ID':'a'*32,'_PID':'2872','_SYSTEMD_USER_UNIT':'ollama.service','MESSAGE':'srv stop: cancel task, id_task = 11975'},
        {'__CURSOR':'c4','__REALTIME_TIMESTAMP':str(int((t0+10.87)*1e6)),'__MONOTONIC_TIMESTAMP':'4','_BOOT_ID':'a'*32,'_PID':'2872','_SYSTEMD_USER_UNIT':'ollama.service','MESSAGE':'slot release: id 0 | task 11975 | stop processing: n_tokens = 341, truncated = 0'},
        {'__CURSOR':'c5','__REALTIME_TIMESTAMP':str(int((t0+10.87)*1e6)),'__MONOTONIC_TIMESTAMP':'5','_BOOT_ID':'a'*32,'_PID':'2872','_SYSTEMD_USER_UNIT':'ollama.service','MESSAGE':'srv update_slots: all slots are idle'},
    ]
    res=validate_cancel(rows,created_at,reason='crash_after_generation_intent')
    assert res['server_status']==500 and res['cancelled_task']=='11975'
    bad=[dict(r) for r in rows]
    bad[1]['MESSAGE']=bad[1]['MESSAGE'].replace('| 500 |','| 200 |')
    with pytest.raises(LedgerBlocked):validate_cancel(bad,created_at,reason='crash_after_generation_intent')


def test_local_http_500_cancel_recovers_and_rejects_200(case):
    c=case
    with sqlite3.connect(c['job']/'ledger.sqlite') as db:
        db.execute("update attempts set reason='http_500'")
        db.execute("update slots set reason='http_500' where slot_key='q1/local'")
        db.execute("update http set status_code=500")
    before=state(c)
    p=proposal(c)
    assert commit(c,p)['status']=='CANCEL_RECONCILED_PENDING_NO_DISPATCH'
    assert state(c)['attempts']==before['attempts'] and state(c)['http']==before['http']
    with sqlite3.connect(c['job']/'ledger.sqlite') as db:
        db.execute("update slots set status='uncertain',reason='http_500' where slot_key='q1/local'")
        db.execute("update http set status_code=200")
    with pytest.raises(LedgerBlocked):
        propose(c['job'],c['attempt'],c['proof'].with_name('proposal2.json'),registry_path=c['registry_path'],journal_reader=c['reader'])


def test_defer_repeated_local_http_500_requires_two_attempts_and_unblocks(case):
    c=case
    with sqlite3.connect(c['job']/'ledger.sqlite') as db:
        db.execute("update attempts set reason='http_500'")
        db.execute("update slots set reason='http_500' where slot_key='q1/local'")
        db.execute("update http set status_code=500")
    # Single http_500 attempt MUST refuse deferral
    with pytest.raises(LedgerBlocked,match='repeated_local_http_500'):
        propose(c['job'],c['attempt'],c['proof'].with_name('defer_single.json'),
                registry_path=c['registry_path'],journal_reader=c['reader'],defer_repeated_http_500=True)
    # Add a second prior local uncertain http_500 attempt for the same slot
    with sqlite3.connect(c['job']/'ledger.sqlite') as db:
        db.execute("insert into attempts select 'prior_500',slot_key,tier,'older-chunk','uncertain',NULL,NULL,'http_500',created_at from attempts where attempt_id=?",(c['attempt'],))
    before=state(c)
    p=propose(c['job'],c['attempt'],c['proof'].with_name('defer_ok.json'),
              registry_path=c['registry_path'],journal_reader=c['reader'],defer_repeated_http_500=True)
    r=apply(c['job'],c['proof'].with_name('defer_ok.json'),p['sha256'],
            registry_path=c['registry_path'],journal_reader=c['reader'])
    assert r['status']=='DEFERRED_REPEATED_LOCAL_HTTP_500_NO_DISPATCH'
    after=state(c)
    assert all(before[k]==after[k] for k in before if k!='slots')
    with Ledger(c['job'],registry_path=c['registry_path']) as l:
        snap=l.snapshot()
        assert snap['manual_blocked'] is False
        assert snap['slot_counts']=={'deferred_local_http_500':1,'pending':1}
        assert [s['slot_key'] for s in l.pending()]==['q2/local']
    # Idempotent re-apply
    assert apply(c['job'],c['proof'].with_name('defer_ok.json'),p['sha256'],
                 registry_path=c['registry_path'],journal_reader=c['reader'])['status']=='ALREADY_APPLIED'


def _attempt_created_at(c):
    with sqlite3.connect(c['job']/'ledger.sqlite') as db:
        return db.execute('select created_at from attempts where attempt_id=?', (c['attempt'],)).fetchone()[0]


def _timeout_journal_rows(c, duration_label, elapsed):
    rows = copy.deepcopy(c['rows'])
    created_epoch = datetime.fromisoformat(_attempt_created_at(c)).timestamp()
    offsets = (1.0, elapsed, elapsed + 0.1, elapsed + 0.2, elapsed + 0.2)
    for row, offset in zip(rows, offsets):
        row['__REALTIME_TIMESTAMP'] = str(int((created_epoch + offset) * 1e6))
    rows[1]['MESSAGE'] = rows[1]['MESSAGE'].replace('1m30s', duration_label)
    return rows


def test_extended_local_timeout_cancel_applies_without_changing_attempts_http_or_counters(case):
    c = case
    rows = _timeout_journal_rows(c, '3m0s', 180.1)
    c['reader'] = lambda start, end: copy.deepcopy(rows)
    before = state(c)

    p = proposal(c)
    assert state(c) == before
    result = commit(c, p)

    assert result['status'] == 'CANCEL_RECONCILED_PENDING_NO_DISPATCH'
    after = state(c)
    assert all(before[k] == after[k] for k in ('attempts', 'http', 'meta', 'stopped_chunks'))
    with Ledger(c['job'], registry_path=c['registry_path']) as ledger:
        assert ledger.snapshot()['slot_counts'] == {'pending': 2}
        for key, value in c['before'].items():
            if key not in ('manual_blocked', 'slot_counts'):
                assert ledger.snapshot()[key] == value


@pytest.mark.parametrize(('duration_label', 'elapsed'), [('3m0s', 90.1), ('1m30s', 180.1)])
def test_local_timeout_cancel_rejects_mismatched_duration_and_elapsed(case, duration_label, elapsed):
    rows = _timeout_journal_rows(case, duration_label, elapsed)
    with pytest.raises(LedgerBlocked):
        validate_cancel(rows, _attempt_created_at(case))


def test_propose_uses_190_second_end_offset_for_client_transport_error(case):
    c = case
    calls = []

    def reader(start, end):
        calls.append((start, end))
        return copy.deepcopy(c['rows'])

    result = propose(c['job'], c['attempt'], c['proof'], registry_path=c['registry_path'],
                     journal_reader=reader)

    assert result['status'] == 'PROPOSED_NOT_APPLIED'
    assert len(calls) == 2
    attempt_epoch = datetime.fromisoformat(_attempt_created_at(c)).timestamp()
    for _, end in calls:
        assert datetime.fromisoformat(end).timestamp() - attempt_epoch == pytest.approx(190)


def test_runtime_snapshot_isolation_and_fail_closed_pins(tmp_path):
    job, registry = tmp_path / 'job', tmp_path / 'registry.json'
    frozen = tmp_path / 'input.json'
    frozen.write_text('immutable input')
    live_runtime = tmp_path / 'runtime_mod.py'
    live_runtime.write_bytes(b'v1-runtime')
    plan = {
        'job_key': 'local-rt-snapshot',
        'dataset_sha256': 'a' * 64,
        'input_pins': [{'path': str(frozen), 'sha256': sha256(frozen.read_bytes()).hexdigest()}],
        'runtime_pins': [{'path': str(live_runtime), 'sha256': sha256(b'v1-runtime').hexdigest()}],
        'policy': {
            'max_http': 50,
            'max_aux_http': 5,
            'max_generation_attempts': 10,
            'max_output_tokens': 10000,
            'max_modeled_cost_usd': 5,
        },
    }
    initialize(
        job,
        plan,
        [{'id': 'q1', 'tier': 'local', 'slot_key': 'q1/local'},
         {'id': 'q2', 'tier': 'local', 'slot_key': 'q2/local'}],
        registry_path=registry,
    )
    snap_runtime = job / 'runtime' / 'runtime_mod.py'
    assert snap_runtime.is_file()

    with Ledger(job, registry_path=registry) as ledger:
        a1 = ledger.begin_attempt('q1/local', 'chunk-1')
        ledger.reserve_http(a1, 'generation', output_tokens=1024)
        ledger.finish_attempt(a1, 'uncertain', reason='client_or_transport_error')
        created = ledger.db.execute('select created_at from http').fetchone()[0]

    rows = journal(created)
    reader = lambda start, end: copy.deepcopy(rows)

    # Live repo file changes, but job runtime snapshot still matches pin -> _evidence succeeds.
    live_runtime.write_bytes(b'v2-live-changed')
    p1_path = tmp_path / 'prop1.json'
    p1 = propose(job, a1, p1_path, registry_path=registry, journal_reader=reader)
    r1 = apply(job, p1_path, p1['sha256'], registry_path=registry, journal_reader=reader)
    assert r1['status'] == 'CANCEL_RECONCILED_PENDING_NO_DISPATCH'

    # Now create a blocked worker_exception attempt and verify _unsent_evidence also succeeds.
    with Ledger(job, registry_path=registry) as ledger:
        a2 = ledger.begin_attempt('q2/local', 'chunk-2')
        ledger.finish_attempt(a2, 'blocked', reason='worker_exception')

    p2_path = tmp_path / 'prop2.json'
    p2 = propose(job, a2, p2_path, registry_path=registry, zero_http=True)
    r2 = apply(job, p2_path, p2['sha256'], registry_path=registry)
    assert r2['status'] == 'CANCEL_RECONCILED_PENDING_NO_DISPATCH'

    # Tampering with job runtime snapshot fails closed across _evidence, _unsent_evidence, and _defer_evidence.
    snap_runtime.write_bytes(b'tampered-snapshot')
    with pytest.raises(ValueError, match='hash drift'):
        propose(job, a1, tmp_path / 'fail1.json', registry_path=registry, journal_reader=reader)
    with pytest.raises(ValueError, match='hash drift'):
        propose(job, a2, tmp_path / 'fail2.json', registry_path=registry, zero_http=True)
    with pytest.raises(ValueError, match='hash drift'):
        propose(job, a1, tmp_path / 'fail3.json', registry_path=registry, journal_reader=reader,
                defer_repeated_http_500=True)

    # Restoring snapshot but tampering with input_pins also fails closed.
    snap_runtime.write_bytes(b'v1-runtime')
    frozen.write_text('tampered input')
    with pytest.raises(ValueError, match='hash drift'):
        propose(job, a2, tmp_path / 'fail4.json', registry_path=registry, zero_http=True)
