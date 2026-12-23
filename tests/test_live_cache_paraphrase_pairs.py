import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import live_cache_paraphrase_pairs as m


@pytest.fixture
def train(tmp_path):
    path = tmp_path / 'train.jsonl'
    rows = [dict(id=f'{s}-{n}', source=s, group_id=f'{s}-{n}', question=f'Có {n} quả và 2 quả?')
            for s in ('a', 'b', 'c', 'd') for n in range(30)]
    path.write_text('\n'.join(json.dumps(r) for r in rows))
    return path


def args(tmp_path, *extra):
    return m.parser().parse_args(['--output', str(tmp_path / 'out'), *extra])


def live_args(tmp_path, *extra):
    return args(tmp_path, '--confirm-live-train', '--provider', 'groq', '--endpoint',
                'https://api.groq.com/openai/v1', '--model', 'openai/gpt-oss-20b',
                '--price-in', '0.17', '--price-out', '0.36', '--price-source', 'mock-reviewed', *extra)


class Fake:
    def __init__(self, bad=False, error=False):
        self.calls = 0
        self.bad, self.error = bad, error

    def generate(self, prompt, *, limits, **kw):
        assert kw['max_retries'] == 0
        limits.reserve(output_tokens=10, cost_usd=0.01)
        self.calls += 1
        q = json.loads(prompt)['question']
        changed = m.NUMBER.sub('999', q, count=1)
        limits.record(None if self.error else 0.005, reserved_cost_usd=0.01)
        return SimpleNamespace(error='secret error' if self.error else None,
                               text=json.dumps({'paraphrase': 'Này: ' + q + (' 123' if self.bad else ''),
                                                'number_changed': changed}))


def test_dry_balanced_reproducible_and_no_provider(train, tmp_path):
    def forbidden(_):
        pytest.fail('dry-run must not construct provider')
    result = m.run(args(tmp_path), train_path=train, client_factory=forbidden)
    assert result['by_source'] == dict.fromkeys('abcd', 25)
    rows, h = m.select_train(train)
    assert len({r['group_id'] for r in rows}) == 100
    assert m.select_train(train) == (rows, h)
    assert result['cost_usd'] is None


@pytest.mark.parametrize('original,text,kind,passed', [
    ('Có 2 và 2?', 'Hỏi có 2 và 2?', 'paraphrase', True),
    ('Có 2 và 2?', 'Có 2?', 'paraphrase', False),
    ('Có 2?', 'Có 2?', 'paraphrase', False),
    ('Có -2,5 và 3?', 'Có -2,6 và 3?', 'number_changed', True),
    ('Có 2 và 3?', 'Có 4 và 5?', 'number_changed', False),
    ('Có 2?', 'Có 2.0?', 'number_changed', False),
    ('Có 2?', 'Không có 3?', 'number_changed', False),
    ('Không số?', 'Không số?', 'number_changed', False),
    ('Có 1e3?', 'Có 2e3?', 'number_changed', True),
])
def test_numbers(original, text, kind, passed):
    assert m.check_pair(original, text, kind)['passed'] is passed


def test_caps_resume_and_rejections(train, tmp_path):
    fake = Fake(bad=True)
    a = live_args(tmp_path, '--max-calls', '3')
    result = m.run(a, train_path=train, client_factory=lambda _: fake)
    assert fake.calls == 3
    assert result['limits']['requests'] == 3
    out = Path(a.output)
    assert len((out / 'pairs.jsonl').read_text().splitlines()) == 3
    assert len((out / 'rejected.jsonl').read_text().splitlines()) == 3
    before = (out / 'pairs.jsonl').read_bytes()
    m.run(a, train_path=train, client_factory=lambda _: fake)
    assert fake.calls == 3 and before == (out / 'pairs.jsonl').read_bytes()


def test_usd_cap(train, tmp_path):
    fake = Fake()
    result = m.run(live_args(tmp_path, '--max-usd', '0.015'), train_path=train, client_factory=lambda _: fake)
    assert fake.calls == 1
    assert result['limits']['cost_reserved_usd'] == 0.01


def test_fail_closed_unknown_price(train, tmp_path):
    with pytest.raises(ValueError, match='verified'):
        m.run(args(tmp_path, '--confirm-live-train'), train_path=train,
              client_factory=lambda _: pytest.fail('no provider before price check'))


def test_resume_input_and_contract_drift(train, tmp_path):
    a = live_args(tmp_path, '--max-calls', '1')
    m.run(a, train_path=train, client_factory=lambda _: Fake())
    a.max_calls = 2
    with pytest.raises(ValueError, match='contract'):
        m.run(a, train_path=train)
    train.write_text(train.read_text() + '\n')
    with pytest.raises(ValueError, match='selection'):
        m.run(a, train_path=train)


def test_train_guard(train):
    rows = [json.loads(line) for line in train.read_text().splitlines()]
    rows[0]['split'] = 'val'
    train.write_text('\n'.join(json.dumps(r) for r in rows))
    with pytest.raises(ValueError, match='train'):
        m.select_train(train)


def test_no_raw_errors_or_keys(train, tmp_path, monkeypatch):
    monkeypatch.setenv('GROQ_API_KEY', 'secret error')
    a = live_args(tmp_path, '--max-calls', '1')
    result = m.run(a, train_path=train, client_factory=lambda _: Fake(error=True))
    assert result['limits']['cost_usd'] is None
    assert m.redact('secret error') == '[redacted]'
    for path in Path(a.output).glob('*'):
        assert 'secret error' not in path.read_text()


def test_shared_groups_still_balanced(train):
    rows = [json.loads(line) for line in train.read_text().splitlines()]
    for row in rows:
        if row['source'] in ('a', 'b') and int(row['id'].split('-')[1]) < 5:
            row['group_id'] = 'shared-' + row['id'].split('-')[1]
    train.write_text('\n'.join(json.dumps(r) for r in rows))
    chosen, _ = m.select_train(train)
    assert len({r['group_id'] for r in chosen}) == 100


def test_interrupted_attempt_not_retried(train, tmp_path):
    a = live_args(tmp_path)
    m.run(args(tmp_path), train_path=train)
    first = m.select_train(train)[0][0]
    out = Path(a.output)
    m.atomic_json(out / 'state.json', {})
    m.append_json(out / 'attempts.jsonl', {'id': first['id'], 'status': 'started'})
    fake = Fake()
    m.run(a, train_path=train, client_factory=lambda _: fake)
    ids = [json.loads(line)['id'] for line in (out / 'pairs.jsonl').read_text().splitlines()]
    assert first['id'] not in ids


def test_reviewer_cost_overrun_reproduction(tmp_path):
    a = args(tmp_path)
    saved = []
    limits = m.DurableLimits(a, {}, saved.append)
    limits.reserve(output_tokens=1, cost_usd=0.01)
    limits.record(0.06, reserved_cost_usd=0.01)
    state = limits.snapshot()
    assert state['stop_reason'] == 'provider_exceeded_cost_reservation'
    assert saved[-1]['stop_reason'] == state['stop_reason']
    assert saved[-1]['known_cost_usd'] == state['known_cost_usd']
    resumed = m.DurableLimits(a, state, saved.append)
    assert resumed.stop_reason == 'provider_exceeded_cost_reservation'
    with pytest.raises(m.RunLimitExceeded, match='provider_exceeded_cost_reservation'):
        resumed.reserve(output_tokens=1, cost_usd=0.01)
    assert resumed.requests == 1
    assert resumed.known_cost_usd == 0.06
    assert resumed.cost_reserved_usd == 0.01


@pytest.mark.parametrize('reason,cost,usage', [
    ('provider_exceeded_cost_reservation', 0.06, {}),
    ('invalid_usage', -1.0, {}),
    ('provider_exceeded_output_cap', 0.005, {'output_tokens': 2, 'output_cap': 1}),
])
@pytest.mark.parametrize('returns_error', [False, True])
def test_provider_violation_stops_run_and_resume(train, tmp_path, reason, cost, usage, returns_error):
    class ViolatingFake:
        calls = 0

        def generate(self, prompt, *, limits, **kw):
            limits.reserve(output_tokens=1, cost_usd=0.01)
            self.calls += 1
            limits.record(cost, reserved_cost_usd=0.01, **usage)
            question = json.loads(prompt)['question']
            return SimpleNamespace(
                error='provider_error' if returns_error else None,
                text=json.dumps({'paraphrase': 'Này: ' + question,
                                 'number_changed': m.NUMBER.sub('999', question, count=1)}))

    fake = ViolatingFake()
    constructions = []

    def factory(_):
        constructions.append('created')
        return fake

    a = live_args(tmp_path)
    first = m.run(a, train_path=train, client_factory=factory)
    assert first['limits']['stop_reason'] == reason
    assert fake.calls == 1
    assert constructions == ['created']
    state_path = Path(a.output) / 'state.json'
    assert json.loads(state_path.read_text())['stop_reason'] == reason
    journal = Path(a.output) / 'attempts.jsonl'
    journal_before = journal.read_bytes()

    def forbidden_factory(_):
        pytest.fail('resumed safety stop must block before provider construction')

    resumed = m.run(a, train_path=train, client_factory=forbidden_factory)
    assert resumed['limits']['stop_reason'] == reason
    assert resumed['limits']['requests'] == 1
    assert fake.calls == 1
    assert journal.read_bytes() == journal_before


@pytest.mark.parametrize('known_cost', [0.05, 0.06])
def test_unflagged_known_budget_stops_before_provider(train, tmp_path, known_cost):
    a = live_args(tmp_path)
    m.run(args(tmp_path), train_path=train)
    # Old snapshots may lack a stop_reason even though observed spend has hit
    # the budget. Low reservations must not allow more HTTP calls in that case.
    state = {'requests': 1, 'cost_reserved_usd': 0.01, 'known_cost_usd': known_cost}
    m.atomic_json(Path(a.output) / 'state.json', state)
    limits = m.DurableLimits(a, state, lambda _: None)
    with pytest.raises(m.RunLimitExceeded, match='cost_limit'):
        limits.reserve(output_tokens=1, cost_usd=0.01)
    assert limits.requests == 1

    def forbidden_factory(_):
        pytest.fail('known spend at/over budget must block provider construction')

    result = m.run(a, train_path=train, client_factory=forbidden_factory)
    assert result['limits']['stop_reason'] == 'cost_limit'
    assert result['limits']['requests'] == 1
    assert json.loads((Path(a.output) / 'state.json').read_text())['stop_reason'] == 'cost_limit'


def test_process_deadline_not_permanently_latched(tmp_path):
    limits = m.DurableLimits(args(tmp_path), {'stop_reason': 'deadline'}, lambda _: None)
    limits.reserve(output_tokens=1, cost_usd=0.01)
    assert limits.requests == 1
    assert limits.stop_reason is None


def test_safety_reason_survives_later_record(tmp_path):
    saved = []
    limits = m.DurableLimits(args(tmp_path), {'stop_reason': 'invalid_usage'}, saved.append)
    limits.record(0.02, reserved_cost_usd=0.01)
    assert limits.stop_reason == 'invalid_usage'
    assert saved[-1]['stop_reason'] == 'invalid_usage'
