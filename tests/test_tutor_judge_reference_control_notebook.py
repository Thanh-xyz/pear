"""Regress saved AP537 outputs against the shared harness, not PASS prose."""
from copy import deepcopy
import json
from pathlib import Path
import socket

import pytest

from examples.tutor_judge_reference_control_offline import (
    build_reference_control, demo_packet, digest,
)

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/tutor_judge_reference_control_offline.ipynb'
SCHEMA = 'ap576-reference-control-notebook-v1'


def saved_provenance(notebook):
    matches = [out['data']['application/json']
               for cell in notebook['cells'] if cell['cell_type'] == 'code'
               for out in cell.get('outputs', [])
               if out.get('data', {}).get('application/json', {}).get('schema') == SCHEMA]
    assert len(matches) == 1, 'Exactly one saved provenance output required'
    return matches[0]


def assert_saved_contract(notebook):
    code = [c for c in notebook['cells'] if c['cell_type'] == 'code']
    assert [c['execution_count'] for c in code] == list(range(1, len(code) + 1))
    assert all(c['outputs'] for c in code)
    assert not any(o['output_type'] == 'error' for c in code for o in c['outputs'])
    saved = saved_provenance(notebook)
    expected = build_reference_control(demo_packet())
    assert saved['schema'] == SCHEMA
    assert saved['evidence_kind'] == 'synthetic_prompt_design_and_parser_fixture_only'
    assert saved['seed'] is None
    assert saved['seed_reason'] == 'deterministic; no random sampling'
    for key in ('source_packet_hash', 'source_snapshot_hash', 'limitation'):
        assert saved[key] == expected[key]
    for key in ('usage', 'cost', 'real_agreement', 'gold_anchoring'):
        assert saved[key] is None
    # Explicit field lists are independent of the notebook's projection code.
    fields = ('id', 'mode', 'condition', 'condition_id', 'pair_id', 'packet_hash',
              'source_payload_hash', 'prompt_hash', 'common_hash')
    witnesses = ('pair_id', 'common_hash', 'hidden_condition_id', 'present_condition_id',
                 'hidden_prompt_hash', 'present_prompt_hash', 'insertion_offset',
                 'reference_block_hash', 'prefix_hash', 'suffix_hash',
                 'only_reference_block_differs')
    fixtures = ('condition_id', 'pair_id', 'reviewer', 'reviewer_kind', 'review_status')
    for output_key, result_key, keys in (
        ('conditions', 'conditions', fields),
        ('insertion_witnesses', 'ledger', witnesses),
        ('fixture_provenance', 'fixture_responses', fixtures),
    ):
        assert saved[output_key] == [{k: row[k] for k in keys} for row in expected[result_key]]
    assert len(saved['conditions']) == 4
    assert len({r['condition_id'] for r in saved['conditions']}) == 4
    assert {r['mode'] for r in saved['conditions']} == {'full', 'hint'}
    assert len(saved['insertion_witnesses']) == 2
    for witness in saved['insertion_witnesses']:
        hidden, shown = [r for r in expected['conditions'] if r['pair_id'] == witness['pair_id']]
        block = next(r['reference_block'] for r in expected['ledger']
                     if r['pair_id'] == witness['pair_id'])
        offset = witness['insertion_offset']
        assert shown['prompt'] == hidden['prompt'][:offset] + block + hidden['prompt'][offset:]
        assert digest(block) == witness['reference_block_hash']
        assert digest(hidden['prompt'][:offset]) == witness['prefix_hash']
        assert digest(hidden['prompt'][offset:]) == witness['suffix_hash']
        assert hidden['response'] == shown['response']
        assert hidden['response'] in hidden['prompt']
    assert 'Cộng 2 với 3 được 5.' in expected['conditions'][0]['prompt']
    assert all(r['reviewer_kind'] == 'fixture' and r['review_status'] == 'not_reviewed'
               for r in saved['fixture_provenance'])
    # This object is presentation provenance, not a packet or a rating export.
    assert set(saved) == {'schema', 'evidence_kind', 'seed', 'seed_reason',
                          'source_packet_hash', 'source_snapshot_hash', 'conditions',
                          'insertion_witnesses', 'fixture_provenance', 'usage', 'cost',
                          'real_agreement', 'gold_anchoring', 'limitation'}


def test_saved_outputs_match_shared_harness():
    assert_saved_contract(json.loads(NOTEBOOK.read_text(encoding='utf-8')))


def test_clean_execution_offline_matches_saved(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError('Network forbidden in AP576 notebook')
    for obj, attr in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'),
                      (socket, 'create_connection'), (socket, 'getaddrinfo')):
        monkeypatch.setattr(obj, attr, denied)
    monkeypatch.chdir(ROOT)
    namespace = {}
    captured = []
    import IPython.display
    monkeypatch.setattr(IPython.display, 'display', lambda obj: captured.append(obj))
    notebook = json.loads(NOTEBOOK.read_text(encoding='utf-8'))
    for cell in notebook['cells']:
        if cell['cell_type'] == 'code':
            exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), namespace)
    assert namespace['provenance'] == saved_provenance(notebook)
    assert any(isinstance(obj, IPython.display.JSON) and obj.data == namespace['provenance']
               for obj in captured)
    assert namespace['packet'] == demo_packet()


@pytest.mark.parametrize('fault', [
    'condition_id', 'prompt_hash', 'common_hash', 'pair_id', 'reference_block_hash',
    'insertion_offset', 'real_agreement', 'usage', 'cost', 'gold_anchoring',
    'reviewer_kind', 'review_status',
])
def test_tampered_saved_output_rejected(fault):
    notebook = deepcopy(json.loads(NOTEBOOK.read_text(encoding='utf-8')))
    saved = saved_provenance(notebook)
    if fault in ('condition_id', 'prompt_hash', 'common_hash', 'pair_id'):
        saved['conditions'][0][fault] = 'tampered'
    elif fault in ('reference_block_hash', 'insertion_offset'):
        saved['insertion_witnesses'][0][fault] = 'tampered'
    elif fault in ('reviewer_kind', 'review_status'):
        saved['fixture_provenance'][0][fault] = 'human' if fault == 'reviewer_kind' else 'reviewed'
    else:
        saved[fault] = 1.0
    with pytest.raises(AssertionError):
        assert_saved_contract(notebook)
