import argparse
import json
from types import SimpleNamespace

import pytest

from scripts import live_chain_val_panel as runner


def args(tmp_path, **overrides):
    base = dict(panel=runner.DEFAULT_PANEL / 'questions.jsonl', output=tmp_path / 'out',
                confirm_live_val=False, solve_tier='flash', max_calls=None, max_usd=None,
                price_in=None, price_out=None, price_source=None)
    base.update(overrides)
    return argparse.Namespace(**base)


def test_dry_run_pinned_val_plan():
    result = runner.execute_panel(args(__import__('pathlib').Path('/tmp')))
    assert result['mode'] == 'dry-run'
    assert result['split'] == 'val' and len(result['ids']) == 22
    assert result['configs'] == ['C0', 'C1', 'C2', 'C2-mix']
    assert result['models']['C2-mix']['analyze_verify']
    assert result['max_calls'] == result['max_generation_calls']


def test_non_val_rows_rejected():
    with pytest.raises(ValueError, match='invalid split'):
        runner.validate_rows([{'id': 'x', 'split': 'test', 'label': 2}])


def test_compact_traces_bounds_text_and_preserves_step_fields():
    text = 'x' * (runner.TRACE_TEXT_LIMIT + 50)
    trace = runner.compact_traces([{'step': 'verify', 'tier': 'flash', 'text': text,
                                    'parsed_json': {'hop_le': False}, 'error': 'verify_invalid_json'}])[0]
    assert trace == {'step': 'verify', 'tier': 'flash', 'verdict': False,
                     'parsed_json': {'hop_le': False}, 'error': 'verify_invalid_json',
                     'text': 'x' * runner.TRACE_TEXT_LIMIT}


class FakeClient:
    provider = 'groq'
    cfg = {}
    def __init__(self, calls):
        self.calls = calls
    def generate(self, prompt, *, limits, max_output_tokens, max_retries):
        reserve = 0.0006
        limits.reserve(output_tokens=max_output_tokens, cost_usd=reserve)
        limits.record(reserve, reserved_cost_usd=reserve, output_tokens=1, output_cap=max_output_tokens)
        self.calls.append(prompt)
        return 'Đáp án: 2'


def fake_runner(question, *, config, solve_tier, aux_tier, max_verify_retries, client_factory):
    text = client_factory('flash').generate(question)
    return SimpleNamespace(to_dict=lambda: {'config': config, 'final_text': text,
        'traces': [{'step': 'verify', 'tier': 'flash', 'text': 'verified',
                    'parsed_json': {'hop_le': True, 'loi': ''}, 'error': None}],
        'input_tokens': 1, 'output_tokens': 1, 'verify_loops': 0, 'cost_usd': 1e-7})


@pytest.fixture
def live_setup(monkeypatch):
    row = {'id': 'val-1', 'split': 'val', 'label': 2, 'question': '1+1?', 'gold': '2'}
    monkeypatch.setattr(runner, 'load_rows', lambda _: [row])
    monkeypatch.setattr(runner, 'load_profile', lambda: {'tiers': {
        'flash': {'provider': 'groq', 'model': 'fake-flash', 'max_output_tokens': 1},
        'pro': {'provider': 'groq', 'model': 'fake-pro', 'max_output_tokens': 1}}})
    monkeypatch.delenv('NLP_MODELS_CONFIG', raising=False)
    monkeypatch.setattr(runner, 'CONFIG', runner.ROOT / 'configs/models.yaml')
    monkeypatch.setattr(runner, 'digest', lambda _: 'fixed')
    return row


def factory_for(calls):
    return lambda _tier: FakeClient(calls)


def test_call_and_usd_ceiling_and_resume(monkeypatch, tmp_path, live_setup):
    calls = []
    live = args(tmp_path, confirm_live_val=True, max_calls=1, max_usd=0.001,
                price_in=1.0, price_out=1.0, price_source='test fixture')
    result = runner.execute_panel(live, client_factory=factory_for(calls), chain_runner=fake_runner)
    assert result['budget']['requests'] == 1
    assert len(calls) == 1
    rows = [json.loads(line) for line in (live.output / 'records.jsonl').read_text().splitlines()]
    assert sum(r['status'] == 'completed' for r in rows) == 1
    assert rows[0]['traces'] == [{'step': 'verify', 'tier': 'flash', 'verdict': True,
                                  'parsed_json': {'hop_le': True, 'loi': ''},
                                  'error': None, 'text': 'verified'}]
    assert all(r['correct'] is None or r['status'] == 'completed' for r in rows)
    again = runner.execute_panel(live, client_factory=factory_for(calls), chain_runner=fake_runner)
    assert again['budget']['requests'] == 1 and len(calls) == 1
    # The durable modeled cost is subject to the same explicit USD budget.
    assert again['budget']['cost_reserved_usd'] <= live.max_usd


def test_resume_legacy_record_without_traces(monkeypatch, tmp_path, live_setup):
    calls = []
    live = args(tmp_path, confirm_live_val=True, max_calls=1, max_usd=0.001,
                price_in=1.0, price_out=1.0, price_source='test fixture')
    runner.execute_panel(live, client_factory=factory_for(calls), chain_runner=fake_runner)
    path = live.output / 'records.jsonl'
    legacy = json.loads(path.read_text().splitlines()[0])
    legacy.pop('traces')
    path.write_text(json.dumps(legacy) + '\n')
    again = runner.execute_panel(live, client_factory=factory_for(calls), chain_runner=fake_runner)
    assert again['budget']['requests'] == 1 and len(calls) == 1
    assert 'traces' not in json.loads(path.read_text().splitlines()[0])


def test_usd_ceiling_blocks_admission(monkeypatch, tmp_path, live_setup):
    calls = []
    live = args(tmp_path, confirm_live_val=True, max_calls=10, max_usd=0.0005,
                price_in=1.0, price_out=1.0, price_source='test fixture')
    result = runner.execute_panel(live, client_factory=factory_for(calls), chain_runner=fake_runner)
    assert result['budget']['requests'] == 0
    assert result['budget']['stop_reason'] == 'cost_limit'
    assert calls == []


@pytest.mark.parametrize(('failed_config', 'expected_step'), [
    ('C0', 'solve_zero_shot'), ('C1', 'solve_cot'),
])
def test_transport_error_records_safe_trace_not_graded_wrong(monkeypatch, tmp_path, live_setup,
                                                             failed_config, expected_step):
    live = args(tmp_path, confirm_live_val=True, max_calls=1, max_usd=0.001,
                price_in=1.0, price_out=1.0, price_source='test fixture')
    def broken(question, *, config, **_kw):
        if config == failed_config:
            raise TimeoutError('do not persist this exception body')
        return SimpleNamespace(to_dict=lambda: {'final_text': 'answer', 'traces': [],
            'input_tokens': None, 'output_tokens': None, 'verify_loops': 0, 'cost_usd': None})
    runner.execute_panel(live, client_factory=lambda _: None, chain_runner=broken)
    records = [json.loads(line) for line in (live.output / 'records.jsonl').read_text().splitlines()]
    record = next(r for r in records if r['config'] == failed_config)
    assert record['status'] == 'timeout' and record['correct'] is None
    assert record['error'] == 'timeout'
    assert record['traces'] == [{'step': expected_step, 'tier': 'flash', 'config': failed_config,
                                'verdict': None, 'parsed_json': None,
                                'error': f'{expected_step}_exception_TimeoutError', 'text': ''}]


def test_deadline_leaves_records_pending_and_resume_runs_them(monkeypatch, tmp_path, live_setup):
    live = args(tmp_path, confirm_live_val=True, max_calls=10, max_usd=1.0,
                price_in=1.0, price_out=1.0, price_source='test fixture')
    calls = []
    with monkeypatch.context() as expired:
        expired.setattr(runner.DurableLimits, 'remaining_seconds', lambda self: 0.0)
        stopped = runner.execute_panel(live, client_factory=lambda _: None, chain_runner=fake_runner)
    assert stopped['records'] == 0
    assert not (live.output / 'inflight.json').exists()
    resumed = runner.execute_panel(live, client_factory=factory_for(calls), chain_runner=fake_runner)
    assert resumed['records'] == 4

