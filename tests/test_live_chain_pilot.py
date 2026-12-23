import json
from types import SimpleNamespace

import pytest

from scripts import live_chain_pilot as pilot
from src.run_limits import RunLimitExceeded


@pytest.fixture
def args(tmp_path):
    rows = [dict(id=str(i), question=f'train question {i}', label=3,
                 correct_flash=False) for i in range(20)]
    diagnostic = tmp_path / 'diagnostic.jsonl'
    diagnostic.write_text(''.join(json.dumps(r) + '\n' for r in rows))
    gold = tmp_path / 'train.jsonl'
    gold.write_text(''.join(json.dumps(dict(r, split='train', gold='2', answer_type='number')) + '\n' for r in rows))
    return pilot.parser().parse_args(['--diagnostic', str(diagnostic), '--train-gold', str(gold),
        '--output', str(tmp_path / 'output'), '--price-in', '0.17', '--price-out', '0.36', '--price-source', 'mock'])


class Fake:
    cfg = {}
    count = 0

    def generate(self, prompt, *, limits, **kwargs):
        limits.reserve(cost_usd=.001)
        Fake.count += 1
        if 'dang_bai' in prompt:
            text = json.dumps(dict(dang_bai='mock', kien_thuc=['mock'], ke_hoach=['mock']))
        elif 'hop_le' in prompt:
            text = '{"hop_le": true, "loi": ""}'
        else:
            text = 'Đáp án: 2'
        limits.record(.001, reserved_cost_usd=.001)
        return SimpleNamespace(text=text, input_tokens=10, output_tokens=5,
                               thinking_tokens=0, cost_usd=.001, latency_s=.01, error=None, extra={})


def test_dry_run_never_constructs_client(args):
    result = pilot.execute_pilot(args, client_factory=lambda _: pytest.fail('network'))
    assert result['mode'] == 'dry-run' and len(result['ids']) == 20
    assert not args.output.exists()


def test_hard_count_and_split(args):
    rows = [json.loads(l) for l in args.diagnostic.read_text().splitlines()]
    args.diagnostic.write_text(json.dumps(dict(rows[0], split='test')))
    with pytest.raises(ValueError):
        pilot.load_hard(args.diagnostic)


def test_live_fake_budget_resume(args):
    args.confirm_live_train = True
    Fake.count = 0
    result = pilot.execute_pilot(args, client_factory=lambda _: Fake())
    assert result['budget']['requests'] <= args.max_calls
    calls = Fake.count
    pilot.execute_pilot(args, client_factory=lambda _: Fake())
    assert Fake.count == calls
    records = [json.loads(l) for l in (args.output / 'records.jsonl').read_text().splitlines()]
    assert len({(r['id'], r['config']) for r in records}) == len(records)
    assert any(r.get('correct') is True for r in records)


def test_cost_cap(args):
    args.confirm_live_train = True
    args.max_usd = .002
    result = pilot.execute_pilot(args, client_factory=lambda _: Fake())
    assert result['budget']['cost_reserved_usd'] <= .002


def test_unknown_price_fails_closed(args):
    args.confirm_live_train = True
    args.price_in = None
    with pytest.raises(ValueError):
        pilot.execute_pilot(args, client_factory=lambda _: pytest.fail('network'))


def test_redact(monkeypatch):
    monkeypatch.setenv('MOCK_API_KEY', 'fake-secret-123')
    assert pilot.redact({'text': ['fake-secret-123']}) == {'text': ['[redacted]']}
    assert pilot.redact({'outer': [{'fake-secret-123': {'fake-secret-123': 'value'}}]}) == {
        'outer': [{'[redacted]': {'[redacted]': 'value'}}]}


def budget(path):
    return pilot.DurableLimits(path, max_requests=10, max_seconds=60,
                               max_output_tokens=100, max_cost_usd=.1)


def test_overrun_restart_blocks_admission(tmp_path):
    path = tmp_path / 'budget.json'
    limits = budget(path)
    limits.reserve(cost_usd=.001)
    limits.record(.2, reserved_cost_usd=.001)
    resumed = budget(path)
    assert resumed.stop_reason == 'provider_exceeded_cost_reservation'
    assert resumed.requests == 1
    assert resumed.known_cost_usd == .2
    with pytest.raises(RunLimitExceeded,
                       match='provider_exceeded_cost_reservation'):
        resumed.reserve(cost_usd=.001)
    assert budget(path).requests == 1


@pytest.mark.parametrize('changes', [
    {'requests': -1}, {'requests': True}, {'requests': 11},
    {'cost_reserved_usd': float('nan')}, {'known_cost_usd': float('inf')},
    {'output_tokens_reserved': 101}, {'unknown_usage_attempts': 2},
    {'max_cost_usd': 1}, {'stop_reason': False},
    {'known_cost_usd': .2, 'stop_reason': None},
    {'requests': 0, 'cost_reserved_usd': .001},
])
def test_resume_rejects_invalid_accounting(tmp_path, changes):
    path = tmp_path / 'budget.json'
    limits = budget(path)
    limits.reserve(cost_usd=.001)
    old = json.loads(path.read_text())
    old.update(changes)
    path.write_text(json.dumps(old))
    with pytest.raises(ValueError):
        budget(path)


def test_resume_preserves_admission_stop(tmp_path):
    path = tmp_path / 'budget.json'
    limits = budget(path)
    with pytest.raises(RunLimitExceeded):
        limits.reserve(cost_usd=.2)
    assert budget(path).stop_reason == 'cost_limit'


def test_records_redact_nested_keys(args, monkeypatch):
    monkeypatch.setenv('MOCK_API_KEY', 'fake-secret-123')
    args.confirm_live_train = True

    class SecretFake(Fake):
        def generate(self, prompt, **kwargs):
            response = super().generate(prompt, **kwargs)
            if 'hop_le' in prompt:
                response.text = json.dumps({'hop_le': True, 'loi': '',
                    'nested': [{'fake-secret-123': {'fake-secret-123': 'value'}}]})
            return response

    pilot.execute_pilot(args, client_factory=lambda _: SecretFake())
    text = (args.output / 'records.jsonl').read_text()
    assert 'fake-secret-123' not in text
    records = [json.loads(line) for line in text.splitlines()]
    verify = [trace for row in records for trace in row.get('traces', [])
              if trace['step'] == 'verify']
    assert verify
    assert verify[0]['parsed_json']['nested'] == [
        {'[redacted]': {'[redacted]': 'value'}}]


def test_summary_unknown_and_rescue():
    rows = [dict(config='C2', label=3, correct=True, cost_usd=None,
                 wall_latency_s=2, verify_loops=1)]
    summary = pilot.summarize(rows)[2]
    assert summary['label3_rescued'] == 1
    assert summary['accuracy'] == 1
    assert summary['cost_per_question_usd'] is None


def test_manifest_mismatch(args):
    args.confirm_live_train = True
    pilot.execute_pilot(args, client_factory=lambda _: Fake())
    args.max_calls += 1
    with pytest.raises(ValueError, match='mismatch'):
        pilot.execute_pilot(args, client_factory=lambda _: Fake())


def test_missing_budget_resume_denied_without_checkpoint_changes(args):
    args.confirm_live_train = True
    Fake.count = 0
    pilot.execute_pilot(args, client_factory=lambda _: Fake())
    assert Fake.count == args.max_calls == 10
    (args.output / 'budget.json').unlink()
    before = {p.name: p.read_bytes() for p in args.output.iterdir() if p.is_file()}

    def forbidden_factory(_):
        pytest.fail('Incomplete checkpoint must fail before client construction')

    with pytest.raises(ValueError, match='Incomplete checkpoint'):
        pilot.execute_pilot(args, client_factory=forbidden_factory)
    assert Fake.count == 10
    assert not (args.output / 'budget.json').exists()
    after = {p.name: p.read_bytes() for p in args.output.iterdir() if p.is_file()}
    assert after == before
    assert after['records.jsonl'] == before['records.jsonl']


@pytest.mark.parametrize('orphan', [
    'manifest.json', 'budget.json', 'records.jsonl', 'inflight.json', 'summary.json',
])
def test_orphan_checkpoint_fails_closed(args, orphan):
    args.confirm_live_train = True
    args.output.mkdir()
    path = args.output / orphan
    path.write_text('{}\n')
    with pytest.raises(ValueError, match='Incomplete checkpoint'):
        pilot.execute_pilot(args, client_factory=lambda _: pytest.fail('network'))
    assert path.read_text() == '{}\n'
    assert {p.name for p in args.output.iterdir()} == {orphan, '.lock'}
