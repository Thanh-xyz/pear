"""AP578: saved prompt-control evidence is not a few-shot effectiveness result."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import socket

import pytest

from examples import llm_fewshot_rationale_control_offline as harness
from src.routers import llm_router

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/llm_fewshot_rationale_control_offline.ipynb'
SCHEMA = 'ap578-rationale-control-notebook-v1'


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError('Network/default client forbidden in AP578')
    for obj, attr in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'),
                      (socket, 'create_connection'), (socket, 'getaddrinfo'),
                      (llm_router, '_default_client_factory')):
        monkeypatch.setattr(obj, attr, denied)


def saved_provenance(notebook):
    matches = [out['data']['application/json']
               for cell in notebook['cells'] if cell['cell_type'] == 'code'
               for out in cell.get('outputs', [])
               if out.get('data', {}).get('application/json', {}).get('schema') == SCHEMA]
    assert len(matches) == 1
    return matches[0]


def keyed(rows, fields):
    result = {tuple(row[field] for field in fields): row for row in rows}
    assert len(result) == len(rows), 'duplicate ledger keys'
    return result


def assert_saved_contract(notebook):
    cells = [c for c in notebook['cells'] if c['cell_type'] == 'code']
    assert [c['execution_count'] for c in cells] == list(range(1, len(cells) + 1))
    assert all(c['outputs'] for c in cells)
    assert not any(o['output_type'] == 'error' for c in cells for o in c['outputs'])
    saved = saved_provenance(notebook)
    expected = harness.run_experiment()
    assert set(saved) == {'schema', 'evidence_kind', 'seed_reason', *expected.keys()}
    assert saved['evidence_kind'] == 'synthetic_prompt_design_and_parser_fixture_only'
    assert saved['seed_reason'] == '533 is an identifier only; no random sampling'
    for key in expected.keys() - {'field_controls', 'prompts', 'response_fixtures'}:
        assert saved[key] == expected[key], key
    assert saved['seed'] == 533 and saved['random_sampling'] is False
    assert saved['synthetic'] is True and saved['review_status'] == 'not_reviewed'
    for key, fields in (('field_controls', ('condition', 'position', 'field')),
                        ('prompts', ('condition', 'query_index')),
                        ('response_fixtures', ('condition', 'query_index'))):
        assert keyed(saved[key], fields) == keyed(expected[key], fields), key

    # Independent, explicit invariants: not inferred from helper validation or prose.
    conditions = saved['examples_by_condition']
    assert set(conditions) == {'original', 'meaningless', 'swapped'}
    baseline = conditions['original']
    assert len(baseline) == 6
    assert baseline == list(llm_router.FEW_SHOT_EXAMPLES)
    assert [r['difficulty'] for r in baseline] == [1, 2, 3, 3, 4, 5]
    ledger = keyed(saved['field_controls'], ('condition', 'position', 'field'))
    assert len(ledger) == 72
    changes = []
    for condition, examples in conditions.items():
        assert len(examples) == 6
        for position in range(6):
            before, after = baseline[position], examples[position]
            assert set(after) == {'id', 'question', 'difficulty', 'reason'}
            for field in ('id', 'question', 'difficulty'):
                assert after[field] == before[field]
            for field in ('id', 'question', 'difficulty', 'reason'):
                row = ledger[condition, position + 1, field]
                assert row == dict(condition=condition, position=position + 1,
                                   id=before['id'], field=field, before=before[field],
                                   after=after[field], changed=before[field] != after[field])
                if row['changed']:
                    changes.append(row)
    assert len(changes) == 12
    assert {r['field'] for r in changes} == {'reason'}

    prompts = keyed(saved['prompts'], ('condition', 'query_index'))
    responses = keyed(saved['response_fixtures'], ('condition', 'query_index'))
    assert set(prompts) == set(responses) == {
        (condition, index) for condition in conditions for index in (0, 1)}
    for (condition, index), row in prompts.items():
        prompt = llm_router.build_difficulty_prompt(
            harness.QUERIES[index], examples=conditions[condition])
        assert row['prompt'] == prompt
        assert row['prompt_sha256'] == sha256(prompt.encode()).hexdigest()
        response = responses[condition, index]
        assert response['synthetic'] is True
        assert response['review_status'] == 'not_reviewed'
        for field in ('input_tokens', 'output_tokens', 'thinking_tokens', 'cost_usd', 'latency_s'):
            assert response[field] is None
        assert response['difficulty'] == (3 if index == 0 else None)
        assert response['parse_error'] is (index == 1)
    for index in (0, 1):
        assert len({prompts[condition, index]['prompt_sha256'] for condition in conditions}) == 3
        fixtures = [{k: v for k, v in responses[condition, index].items()
                     if k != 'condition'} for condition in conditions]
        assert fixtures[0] == fixtures[1] == fixtures[2]
    prose = '\n'.join(''.join(c['source']) for c in notebook['cells']
                      if c['cell_type'] == 'markdown')
    assert 'length is not matched' in prose
    assert 'No val evaluation' in prose
    assert 'not real judge evidence' in prose


def test_saved_output_matches_helper():
    assert_saved_contract(json.loads(NOTEBOOK.read_text()))


def test_clean_namespace_execution_matches_saved(monkeypatch):
    import IPython.display
    monkeypatch.chdir(ROOT)
    captured = []
    monkeypatch.setattr(IPython.display, 'display', lambda obj: captured.append(obj))
    namespace = {'display': IPython.display.display}
    notebook = json.loads(NOTEBOOK.read_text())
    source_before = deepcopy(llm_router.FEW_SHOT_EXAMPLES)
    for cell in notebook['cells']:
        if cell['cell_type'] == 'code':
            exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), namespace)
    assert namespace['provenance'] == saved_provenance(notebook)
    assert any(isinstance(obj, IPython.display.JSON) and obj.data == namespace['provenance']
               for obj in captured)
    assert llm_router.FEW_SHOT_EXAMPLES == source_before


@pytest.mark.parametrize('fault', ['difficulty', 'prompt_hash', 'fixture_query',
                                  'ledger_difficulty', 'usage', 'review_status'])
def test_tampered_output_rejected(fault):
    notebook = deepcopy(json.loads(NOTEBOOK.read_text()))
    saved = saved_provenance(notebook)
    if fault == 'difficulty':
        saved['examples_by_condition']['meaningless'][0]['difficulty'] = 5
    elif fault == 'prompt_hash':
        saved['prompts'][0]['prompt_sha256'] = 'tampered'
    elif fault == 'fixture_query':
        saved['response_fixtures'][0]['query_index'] = 1
    elif fault == 'ledger_difficulty':
        next(r for r in saved['field_controls'] if r['field'] == 'difficulty')['after'] = 5
    elif fault == 'usage':
        saved['response_fixtures'][0]['input_tokens'] = 1
    else:
        saved['response_fixtures'][0]['review_status'] = 'reviewed'
    with pytest.raises(AssertionError):
        assert_saved_contract(notebook)


def test_prompt_fixture_join_is_keyed_not_positional():
    notebook = deepcopy(json.loads(NOTEBOOK.read_text()))
    saved = saved_provenance(notebook)
    saved['prompts'].reverse()
    saved['response_fixtures'] = saved['response_fixtures'][2:] + saved['response_fixtures'][:2]
    assert_saved_contract(notebook)
