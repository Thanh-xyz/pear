"""Native clients over a fake physical transport; never use project credentials."""
from datetime import datetime, timezone
import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
import requests

import src.collection_ledger as durable
import src.resumable_collection as runner
from scripts.run_models import generation_fingerprint
from src.config import models_cfg
from src.data_adapters import content_hash
from src.labeling import LATENCY_SCOPE, TIERS, load_dataset
from src.llm_client import GroqClient, OllamaClient


def jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows))


@pytest.fixture
def case(tmp_path, monkeypatch):
    registry = tmp_path / 'registry.json'
    original_initialize, original_ledger = durable.initialize, durable.Ledger
    monkeypatch.setattr(durable, 'initialize', lambda job, plan, slots:
        original_initialize(job, plan, slots, registry_path=registry))
    monkeypatch.setattr(durable, 'Ledger', lambda job: original_ledger(job, registry_path=registry))
    monkeypatch.setenv('GROQ_API_KEY', 'synthetic-test-only')
    data = [dict(id=f'{i:04}', question='1+1', gold='2', answer_type='number',
                 source='synthetic', split='train', group_id=f'g{i}') for i in range(3)]
    path = tmp_path / 'version' / 'dataset.jsonl'
    jsonl(path, data)
    runner.write_new(path.with_name('manifest.json'), {'version': 'synthetic-v1', 'files': [
        {'path': path.name, 'size_bytes': path.stat().st_size, 'sha256': runner.digest(path)}]})
    _, identity = load_dataset(path)
    profile = models_cfg()
    contract = {**identity, 'tier_order': list(TIERS), 'tiers': {}}
    for tier in TIERS:
        cfg = profile['tiers'][tier]
        fake = SimpleNamespace(provider=cfg['provider'], model=cfg['model'], cfg=cfg,
            temperature=profile['generation']['temperature'], max_output_tokens=runner.CAPS[tier])
        contract['tiers'][tier] = {'model': runner.MODELS[tier], 'generation_config_sha256':
            generation_fingerprint(fake, {'max_output_tokens': runner.CAPS[tier]})}
    cp = tmp_path / 'contract.json'; runner.write_new(cp, contract)
    sources = []
    for tier in TIERS:
        row = {**identity, **contract['tiers'][tier], **{k: data[0][k] for k in
            ('id', 'source', 'split', 'gold', 'answer_type')}, 'tier': tier,
            'question_content_sha256': content_hash(data[0]), 'text': 'Đáp án: 2',
            'pred': '2', 'correct': True, 'error': None, 'finish_reason': 'STOP',
            'cost_usd': 0.01, 'input_tokens': 10, 'output_tokens': 5, 'thinking_tokens': 0,
            'latency_s': 1, 'extra': {'latency_scope': LATENCY_SCOPE}}
        rp = tmp_path / (tier + '.jsonl'); jsonl(rp, [row])
        sources.append(dict(source_id=tier, tier=tier, path=str(rp), ids=['0000'], sha256=runner.digest(rp)))
    manifest = tmp_path / 'sources.json'
    runner.write_new(manifest, {**identity, 'schema_version': 'response-sources-v1', 'sources': sources})
    free = tmp_path / 'free.json'
    runner.write_new(free, dict(observed_at=datetime.now(timezone.utc).isoformat(), account_plan='free',
        source='authenticated_browser_billing', visible_plan_name='Free', visible_price='$0',
        current_plan_marker=True, url='https://console.groq.com/settings/billing/plans',
        organization='synthetic', project='test'))
    job = tmp_path / 'job'
    plan = runner.prepare_collection(path, cp, manifest, job, free, runner.digest(free))
    return SimpleNamespace(job=job, plan=plan, free=free, registry=registry, data=path,
        contract=cp, manifest=manifest, frame=pd.DataFrame(data))


def test_two_runtime_versions(tmp_path):
    source = tmp_path / 'runner.py'
    jobs = {}
    for version in ('v1', 'v2'):
        source.write_text(version)
        job = tmp_path / version
        job.mkdir()
        jobs[job] = [{'path': str(source), 'sha256': runner.digest(source)}]
        durable.snapshot_runtime(job, jobs[job])
    source.unlink()
    for job, pins in jobs.items():
        runner.verify_pins(pins, runtime_job=job)


def test_legacy_runtime_fallback(tmp_path):
    source = tmp_path / 'runner.py'
    source.write_text('v1')
    pins = [{'path': str(source), 'sha256': runner.digest(source)}]
    runner.verify_pins(pins, runtime_job=tmp_path)
    source.write_text('v2')
    with pytest.raises(ValueError, match='hash drift'):
        runner.verify_pins(pins, runtime_job=tmp_path)


def test_snapshot_drift_blocks_export(case):
    directory = case.job / 'runtime'
    assert len(list(directory.iterdir())) == 13
    path = directory / 'prompts.py'
    path.write_text('changed')
    with pytest.raises(ValueError, match='hash drift: prompts.py'):
        runner.export_collection(case.job)
    path.unlink()
    with pytest.raises(ValueError, match='hash drift: prompts.py'):
        runner.export_collection(case.job)


def test_heldout_view(case, tmp_path):
    rows = [dict(case.frame.iloc[0].to_dict(), id=f'{i:04}', group_id=f'g{i}',
                 split='train' if i < 2 else 'test' if i < 496 else 'val') for i in range(989)]
    data = tmp_path / 'parent' / 'dataset.jsonl'
    jsonl(data, rows)
    runner.write_new(data.with_name('manifest.json'), {'version': 'parent', 'files': [
        {'path': data.name, 'size_bytes': data.stat().st_size, 'sha256': runner.digest(data)}]})
    _, identity = load_dataset(data)
    contract = tmp_path / 'parent-contract.json'
    runner.write_new(contract, {**case.plan['contract'], **identity})
    manifest = tmp_path / 'parent-sources.json'
    sources = json.loads(case.manifest.read_text())['sources']
    for source in sources:
        path = tmp_path / ('parent-' + source['tier'] + '.jsonl')
        jsonl(path, [{**json.loads(Path(source['path']).read_text()), **identity}])
        source.update(path=str(path), sha256=runner.digest(path))
    runner.write_new(manifest, {**identity, 'schema_version': 'response-sources-v1', 'sources': sources})
    args = case.free, runner.digest(case.free)
    parent = tmp_path / 'parent-job'
    runner.prepare_collection(data, contract, manifest, parent, *args)
    before = runner.digest(parent / 'plan.json')
    case.job = tmp_path / 'heldout'
    plan = runner.prepare_collection(data, contract, manifest, case.job, *args, splits=('val', 'test'))
    assert plan['dataset_sha256'] == runner.digest(plan['dataset_path']) != identity['dataset_sha256']
    assert plan['parent_dataset_sha256'] == identity['dataset_sha256']
    ids = plan['ordered_ids']
    assert len(ids) == 987 and plan['missing_slots'] == 2961
    assert set(ids[:493]) == {r['id'] for r in rows if r['split'] == 'val'}
    assert set(ids[493:]) == {r['id'] for r in rows if r['split'] == 'test'}
    with durable.Ledger(case.job) as ledger:
        assert {(s['id'], s['tier']) for s in ledger.pending()} == {(i, t) for i in ids for t in TIERS}
    assert runner.export_collection(case.job)['unknown_rows'] == 987
    run(case, Transport())
    assert runner.export_collection(case.job)['assigned_rows'] == 1
    assert runner.digest(parent / 'plan.json') == before
    with durable.Ledger(parent) as ledger:
        runner.verify_pins(ledger.plan['input_pins'] + ledger.plan['runtime_pins'])
    empty = tmp_path / 'empty.json'
    runner.write_new(empty, {**identity, 'schema_version': 'response-sources-v1', 'sources': []})
    with pytest.raises(ValueError, match='must contain sources'):
        runner.prepare_collection(data, contract, empty, tmp_path / 'invalid', *args)
    with pytest.raises(durable.LedgerBlocked, match='already_registered'):
        runner.prepare_collection(data, contract, empty, tmp_path / 'duplicate', *args, splits=('val', 'test'))


def native_client(tier):
    return (OllamaClient if tier == 'local' else GroqClient)(tier)


def response(body, status=200, headers=None):
    result = requests.Response()
    result.status_code = status
    result._content = json.dumps(body).encode()
    result._content_consumed = True
    result.headers.update(headers or {})
    return result


class Transport:
    def __init__(self, reject=None, status=429, headers=None, mutate=None):
        self.calls, self.reject, self.status, self.headers, self.mutate = [], reject, status, headers, mutate

    def __call__(self, session, method, url, **kw):
        self.calls.append((method, url, kw))
        assert kw['allow_redirects'] is False and session.trust_env is False
        if self.reject and self.reject(method, url, kw):
            if self.status == 'timeout':
                raise requests.Timeout('synthetic transport timeout')
            return response({}, self.status, self.headers)
        if url.endswith('/api/tags'):
            body = {'models': [{'name': runner.MODELS['local'], 'digest': runner.LOCAL_DIGEST}]}
        elif url.endswith('/models'):
            body = {'data': [{'id': runner.MODELS[t], 'active': True, 'context_window': runner.CONTEXT_BOUND}
                             for t in ('flash', 'pro')]}
        elif url.endswith('/api/chat'):
            body = {'model': runner.MODELS['local'], 'done_reason': 'stop', 'message': {'content': 'Đáp án: 2'},
                    'prompt_eval_count': 10, 'eval_count': 5}
        else:
            body = {'model': kw['json']['model'], 'status': 'completed', 'output_text': 'Đáp án: 2',
                    'usage': {'input_tokens': 10, 'output_tokens': 6,
                              'output_tokens_details': {'reasoning_tokens': 1}}}
        if self.mutate:
            self.mutate(method, url, body)
        return response(body)


def run(c, transport, **kw):
    return runner.collect_chunk(c.job, c.free, runner.digest(c.free), transport=transport,
                                client_factory=native_client, memory=lambda: 8192, **kw)


def test_native_triple_export_and_resume_without_duplicate(case, monkeypatch):
    wire = Transport()
    first = run(case, wire)
    assert first['status'] == 'CHUNK_COLLECTED_REVIEW_PENDING'
    assert len(wire.calls) == 6
    assert first['final_counters']['http'] == 6
    assert first['final_counters']['generation_attempts'] == 3
    assert first['final_counters']['output_tokens_reserved'] == 10240
    snapshot = runner.export_collection(case.job)
    assert snapshot['assigned_rows'] == 2 and snapshot['unknown_rows'] == 1
    assert len(list((case.job / 'transport').glob('*.json'))) == 3
    # Advance the persisted per-model rate interval without sleeping a minute.
    original_init = runner.CollectionTransport.__init__
    future = runner.time.time() + 61
    monkeypatch.setattr(runner.CollectionTransport, '__init__',
        lambda self, *a, **kw: original_init(self, *a, **kw, clock=lambda: future))
    second = run(case, wire)
    assert second['final_counters']['generation_attempts'] == 6
    with durable.Ledger(case.job) as ledger:
        rows = ledger.responses()
        assert len({(r['id'], r['tier']) for r in rows}) == 6
        assert all(r['id'] != '0000' for r in rows)
    assert runner.export_collection(case.job)['assigned_rows'] == 3
    assert run(case, wire)['status'] == 'NO_PENDING_SLOTS_FIT_CHUNK'
    assert len(wire.calls) == 12


@pytest.mark.parametrize('where,expected_http,expected_generations', [('metadata', 3, 1), ('post', 4, 2)])
def test_429_is_persisted_stops_and_never_automatically_retries(case, where, expected_http, expected_generations):
    reject = lambda method, url, kw: url.endswith('/models') if where == 'metadata' else url.endswith('/responses')
    wire = Transport(reject=reject, headers={'retry-after': '120'})
    result = run(case, wire)
    assert result['status'] == 'STOPPED_RATE_LIMITED'
    assert result['final_counters']['http'] == expected_http
    assert result['final_counters']['generation_attempts'] == expected_generations
    assert result['final_counters']['not_before_epoch'] > runner.time.time() + 110
    with pytest.raises(durable.LedgerBlocked, match='cooldown'):
        run(case, wire)
    assert len(wire.calls) == expected_http
    assert runner.export_collection(case.job)['assigned_rows'] == 1


@pytest.mark.parametrize('status,headers', [(401, {}), (302, {}), (429, {}), (429, {'retry-after': 'bad'})])
def test_bad_metadata_or_unknown_reset_blocks_new_chunks(case, status, headers):
    wire = Transport(reject=lambda m, u, k: u.endswith('/models'), status=status, headers=headers)
    run(case, wire)
    with durable.Ledger(case.job) as ledger:
        assert ledger.snapshot()['manual_blocked'] is True
    with pytest.raises(durable.LedgerBlocked):
        run(case, wire)
    assert len(wire.calls) == 3


def test_post_timeout_is_uncertain_no_refund_or_replay(case):
    wire = Transport(reject=lambda m, u, k: u.endswith('/api/chat'), status='timeout')
    assert run(case, wire)['status'] == 'STOPPED_UNCERTAIN'
    with durable.Ledger(case.job) as ledger:
        s = ledger.snapshot()
        assert s['http'] == 2 and s['generation_attempts'] == 1
        assert s['output_tokens_reserved'] == 1024 and s['manual_blocked']
    with pytest.raises(durable.LedgerBlocked):
        run(case, wire)
    assert len(wire.calls) == 2


@pytest.mark.parametrize('status,headers', [(429, {'retry-after': '120'}), (429, {}), (401, {})])
def test_auxiliary_http_failure_also_persists_stop(case, status, headers):
    wire = Transport(reject=lambda m, u, k: u.endswith('/api/tags'), status=status, headers=headers)
    with pytest.raises(requests.HTTPError):
        run(case, wire)
    with durable.Ledger(case.job) as ledger:
        s = ledger.snapshot()
        assert s['http'] == 1 and s['generation_attempts'] == 0
        assert s['manual_blocked'] or s['not_before_epoch'] > runner.time.time()
    with pytest.raises(durable.LedgerBlocked):
        run(case, wire)
    assert len(wire.calls) == 1


def test_usage_error_preserves_provider_body_before_parse(case):
    def corrupt(method, url, body):
        if url.endswith('/api/chat'):
            body.pop('eval_count')
    wire = Transport(mutate=corrupt)
    with pytest.raises(ValueError, match='usage'):
        run(case, wire)
    assert len(list((case.job / 'transport').glob('*.json'))) == 1
    with durable.Ledger(case.job) as ledger:
        assert ledger.snapshot()['manual_blocked'] and not ledger.responses()


@pytest.mark.parametrize('field,value', [('project', 'other'), ('account_plan', 'paid'),
    ('current_plan_marker', False), ('observed_at', '2000-01-01T00:00:00+00:00'),
    ('observed_at', '2026-12-07T00:00:00')])
def test_free_identity_and_freshness_checked_before_network(case, field, value):
    evidence = json.loads(case.free.read_text()); evidence[field] = value
    case.free.write_text(json.dumps(evidence))
    wire = Transport()
    with pytest.raises(ValueError):
        run(case, wire)
    assert not wire.calls


def test_input_drift_and_ram_fail_before_network(case):
    wire = Transport()
    with pytest.raises(ValueError, match='RAM'):
        runner.collect_chunk(case.job, case.free, runner.digest(case.free), transport=wire, memory=lambda: 1)
    case.data.write_text(case.data.read_text() + '\n')
    with pytest.raises(ValueError, match='hash drift'):
        run(case, wire)
    assert not wire.calls


def test_transport_rejects_extra_route_or_changed_prompt_before_http(case):
    slot = runner._selected_slots(case.plan, [{'slot_key': case.plan['ordered_ids'][0] + '/local'}], case.frame, 1)[0]
    with durable.Ledger(case.job) as ledger:
        attempt = ledger.begin_attempt(slot['slot_key'], 'synthetic')
        guard = runner.CollectionTransport(ledger, slot, attempt,
            runner.RunLimits(max_requests=6, max_seconds=10, max_output_tokens=10240, max_cost_usd=.08), Transport())
        with pytest.raises(ValueError, match='allowlisted'):
            guard.send(requests.Session(), 'GET', 'https://example.com')
        with pytest.raises(ValueError, match='payload'):
            guard.send(requests.Session(), 'POST', 'http://localhost:11434/api/chat', json={'model': 'wrong'})
        assert ledger.snapshot()['http'] == 0
        ledger.finish_attempt(attempt, 'not_sent')


def test_same_dataset_cannot_reset_budget_with_new_job_directory(case, tmp_path):
    with pytest.raises(durable.LedgerBlocked):
        runner.prepare_collection(case.data, case.contract, case.manifest, tmp_path / 'reset',
                                  case.free, runner.digest(case.free))


def test_legacy_launcher_cannot_replay_a_registered_dataset(case, monkeypatch):
    import src.next_run_launcher as legacy
    from contextlib import nullcontext
    monkeypatch.setattr(durable, 'registry_gate', lambda: nullcontext())
    original = durable.active_collection
    monkeypatch.setattr(durable, 'active_collection', lambda sha: original(sha, registry_path=case.registry))
    monkeypatch.setattr(legacy, 'verify_packet', lambda *a: {'dataset_sha256': case.plan['dataset_sha256']})
    monkeypatch.setattr(legacy, '_launch_legacy_packet', lambda *a, **kw: pytest.fail('Legacy dispatch forbidden'))
    with pytest.raises(legacy.RunLimitExceeded, match='dataset_owned'):
        legacy.launch_packet('synthetic', '0' * 64, 'synthetic-admission')


@pytest.mark.parametrize('header,expected', [('120', 1120), ('Mon, 07 Dec 2026 12:00:00 GMT', None),
    ('NaN', None), ('-1', None), ('1', 1060.001), ('999999999', None)])
def test_retry_after_parsing(header, expected):
    assert runner.retry_after_epoch(header, now=1000) == expected


def test_worker_cli_requires_supervisor_ticket(case, capsys):
    from scripts.collect_labels import main
    assert main(['worker', '--job', str(case.job), '--free-evidence', str(case.free),
                 '--free-sha256', runner.digest(case.free)]) == 2
    assert 'STOPPED' in capsys.readouterr().out
    with durable.Ledger(case.job) as ledger:
        assert ledger.snapshot()['http'] == 0


@pytest.mark.parametrize('cause', ['deadline', 'ram'])
def test_supervisor_terminates_reaps_and_saves_counters(case, monkeypatch, cause):
    class Process:
        returncode = None
        def poll(self): return self.returncode
        def wait(self, **kw): self.returncode = -15; return self.returncode
        def terminate(self): self.returncode = -15
        def kill(self): self.returncode = -9
    p = Process()
    ticks = iter([0, 2 if cause == 'deadline' else 0, 3])
    result = runner.supervise_chunk(case.job, case.free, runner.digest(case.free), deadline_seconds=1,
        popen=lambda *a, **kw: p, clock=lambda: next(ticks), memory=lambda: 1 if cause == 'ram' else 8192,
        sleeper=lambda s: None)
    assert result['worker_reaped'] and result['stop_reason'] == 'supervisor_' + cause
    saved = json.loads(next((case.job / 'sessions').glob('*/supervisor.json')).read_text())
    assert saved['counters']['http'] == 0 and saved['automatic_restart'] is False
