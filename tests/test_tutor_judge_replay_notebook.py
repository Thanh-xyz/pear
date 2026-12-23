"""Synthetic notebook contract; all code cells run with outbound sockets denied."""
from copy import deepcopy
import json
from pathlib import Path
import socket

import pandas as pd
import pytest

from eval.chain_eval import RUBRIC_CRITERIA
from eval.tutor_judge_replay import FixtureJudgeClient, replay_tutor_judge
from eval.tutor_review_packet import build_tutor_review_packet

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/73_tutor_judge_replay_offline.ipynb'


@pytest.fixture
def executed(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError('Network forbidden in fixture replay notebook')
    monkeypatch.setattr(socket.socket, 'connect', denied)
    monkeypatch.setattr(socket.socket, 'connect_ex', denied)
    monkeypatch.setattr(socket, 'create_connection', denied)
    monkeypatch.setattr(socket, 'getaddrinfo', denied)
    monkeypatch.chdir(ROOT)
    namespace = {}
    notebook = json.loads(NOTEBOOK.read_text(encoding='utf-8'))
    for cell in notebook['cells']:
        if cell['cell_type'] == 'code':
            exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), namespace)
    return namespace


def test_fixture_coverage_identity_and_missingness(executed):
    ns = executed
    result, rows = ns['result'], ns['rows']
    assert (result['total'], result['success'], result['error']) == (8, 2, 6)
    assert ns['packet'] == ns['original']
    assert len(ns['client'].calls) == 8
    assert rows['_merge'].eq('both').all()
    assert not rows.duplicated(ns['keys']).any()
    assert rows['id'].map(type).eq(str).all()
    assert rows['review_status'].eq('not_reviewed').all()
    assert rows['reviewer_kind'].eq('fixture').all()
    assert rows['packet_hash'].eq(ns['packet']['packet_hash']).all()
    assert rows.loc[rows['status'].eq('error'), list(RUBRIC_CRITERIA)].isna().all().all()
    assert not rows[list(RUBRIC_CRITERIA)].eq(0).any().any()
    assert ns['coverage']['total_rows'].to_dict() == {'full': 4, 'hint': 4}
    assert ns['coverage']['complete_rows'].to_dict() == {'full': 1, 'hint': 1}
    assert ns['failure_counts']['rows'].to_dict() == {
        'client_exception': 2, 'invalid_rubric_response': 3, 'response_error': 1, 'success': 2}
    expected = dict(zip(ns['scenario_names'][2:], [
        'invalid_rubric_response', 'invalid_rubric_response', 'client_exception',
        'response_error', 'invalid_rubric_response', 'client_exception']))
    for scenario, error in expected.items():
        assert rows.loc[rows['scenario'].eq(scenario), 'error'].tolist() == [error]
    assert result['usage'] is None and result['cost'] is None
    assert ns['manifest']['seed'] == 164


@pytest.mark.parametrize('fault', ['content', 'payload_hash', 'packet_hash', 'replacement'])
def test_modified_packet_rejected_before_calls(executed, fault):
    ns = executed
    changed = deepcopy(ns['packet'])
    if fault == 'content':
        changed['items'][-1]['payload']['response'] = 'modified'
    elif fault == 'payload_hash':
        changed['items'][-1]['payload_hash'] = 'bad'
    elif fault == 'packet_hash':
        changed['packet_hash'] = 'bad'
    else:
        samples = deepcopy(ns['samples'])
        samples[-1]['response'] = 'modified but internally valid packet'
        changed = build_tutor_review_packet(samples, rubric_version='week05-v1')
    before = deepcopy(changed)
    client = FixtureJudgeClient(ns['schedule'])
    with pytest.raises(ValueError):
        replay_tutor_judge(changed, client=client, reference=ns['original'])
    assert client.calls == []
    assert changed == before
    assert ns['packet'] == ns['original']


def test_schedule_order_not_identity(executed):
    ns = executed
    client = FixtureJudgeClient(dict(reversed(list(ns['schedule'].items()))))
    before = deepcopy(ns['packet'])
    result = replay_tutor_judge(ns['packet'], client=client, reference=ns['original'])
    assert result == ns['result']
    assert ns['packet'] == before


def test_saved_clean_outputs():
    notebook = json.loads(NOTEBOOK.read_text(encoding='utf-8'))
    code = [cell for cell in notebook['cells'] if cell['cell_type'] == 'code']
    assert [cell['execution_count'] for cell in code] == list(range(1, len(code) + 1))
    assert all(cell['outputs'] for cell in code)
    assert not any(out['output_type'] == 'error' for cell in code for out in cell['outputs'])
