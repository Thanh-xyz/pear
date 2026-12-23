"""AP577: saved weighted-space contract and offline clean-namespace replay."""
from copy import deepcopy
from fractions import Fraction
import hashlib
from itertools import product
import json
import math
from pathlib import Path
import socket

import pytest

from examples.self_consistency_wrong_answer_diversity_offline import (
    GOLD, OUTCOMES, fixture, run_example,
)
from src.routers.cascade import majority_consensus

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/self_consistency_wrong_answer_diversity_offline.ipynb'
SCHEMA = 'ap577-wrong-answer-diversity-notebook-v1'


def saved_provenance(notebook):
    outputs = [o['data']['application/json']
               for c in notebook['cells'] for o in c.get('outputs', [])
               if 'application/json' in o.get('data', {})]
    assert len(outputs) == 1, 'Exactly one JSON output required'
    assert outputs[0]['schema'] == SCHEMA
    return outputs[0]


def assert_saved_contract(notebook):
    code = [c for c in notebook['cells'] if c['cell_type'] == 'code']
    assert [c['execution_count'] for c in code] == list(range(1, len(code) + 1))
    assert all(c['outputs'] for c in code)
    assert not any(o['output_type'] == 'error' for c in code for o in c['outputs'])
    images = [o['data']['image/png'] for c in code for o in c['outputs']
              if 'image/png' in o.get('data', {})]
    assert len(images) == 1 and len(images[0]) > 1000
    saved = saved_provenance(notebook)
    expected = run_example()
    assert set(saved) == {
        'schema', 'data_kind', 'review_status', 'fixture_sha256', 'manifest',
        'assumption', 'seed', 'seed_reason', 'probability_denominator',
        'spaces', 'summaries', 'downstream_accuracy', 'cost', 'latency',
    }
    assert saved['data_kind'] == 'synthetic'
    assert saved['review_status'] == 'not_reviewed'
    assert saved['assumption'] == 'IID categorical votes; exhaustive ordered triples'
    assert saved['seed'] is None
    assert saved['seed_reason'] == 'not applicable; exhaustive enumeration, no RNG'
    assert saved['probability_denominator'] == (
        'total IID probability mass per condition, not row count')
    assert all(saved[k] is None for k in ('downstream_accuracy', 'cost', 'latency'))
    assert saved['manifest'] == expected['manifest']
    digest = hashlib.sha256(json.dumps(saved['manifest'], sort_keys=True).encode()).hexdigest()
    assert saved['fixture_sha256'] == digest == expected['fixture_sha256']
    assert saved['summaries'] == expected['summaries']
    assert set(saved['spaces']) == set(fixture())
    reference_masses = {
        'concentrated': (Fraction(81, 125), Fraction(44, 125), Fraction(0)),
        'dispersed': (Fraction(81, 125), Fraction(26, 125), Fraction(18, 125)),
    }
    for condition, probabilities in fixture().items():
        rows = saved['spaces'][condition]
        assert len(rows) == (8 if condition == 'concentrated' else 27)
        assert [tuple(r['votes']) for r in rows] == list(product(probabilities, repeat=3))
        assert sum(Fraction(r['weight']) for r in rows) == 1
        for row, actual in zip(rows, expected['spaces'][condition]):
            assert set(row) == {'votes', 'weight', 'answer', 'outcome', 'review_status'}
            assert row == {**actual, 'votes': list(actual['votes']), 'weight': str(actual['weight'])}
            assert Fraction(row['weight']) == math.prod(probabilities[v] for v in row['votes'])
            answer = majority_consensus(row['votes'], min_votes=2)
            assert row['answer'] == answer
            assert row['outcome'] == ('escalated' if answer is None else
                                      'accepted_correct' if answer == GOLD else 'accepted_wrong')
            assert row['review_status'] == 'not_reviewed'
        masses = tuple(sum((Fraction(r['weight']) for r in rows if r['outcome'] == o),
                           Fraction()) for o in OUTCOMES)
        assert masses == reference_masses[condition]
        summary = next(s for s in saved['summaries'] if s['condition'] == condition)
        assert tuple(Fraction(summary['exact'][o]) for o in OUTCOMES) == masses
        assert tuple(summary[o] for o in OUTCOMES) == pytest.approx(tuple(map(float, masses)))


def test_saved_outputs_match_weighted_helper_space():
    assert_saved_contract(json.loads(NOTEBOOK.read_text(encoding='utf-8')))


def test_clean_execution_offline_matches_saved(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError('Network forbidden in AP577 notebook')
    for obj, attr in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'),
                      (socket, 'create_connection'), (socket, 'getaddrinfo')):
        monkeypatch.setattr(obj, attr, denied)
    monkeypatch.chdir(ROOT)
    import IPython.display
    import matplotlib
    matplotlib.use('Agg', force=True)
    import matplotlib.pyplot as plt
    captured = []
    monkeypatch.setattr(IPython.display, 'display', lambda obj: captured.append(obj))
    notebook = json.loads(NOTEBOOK.read_text(encoding='utf-8'))
    namespace = {}
    try:
        for cell in notebook['cells']:
            if cell['cell_type'] == 'code':
                exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), namespace)
        assert namespace['provenance'] == saved_provenance(notebook)
        assert any(isinstance(obj, IPython.display.JSON) and
                   obj.data == namespace['provenance'] for obj in captured)
        ax, = namespace['fig'].axes
        assert ax.get_ylim() == (0, 1)
        assert 'Probability' in ax.get_ylabel()
        assert ax.get_xlabel() and ax.get_legend() is not None
        assert [t.get_text() for t in ax.get_legend().texts] == list(OUTCOMES)
        assert len(ax.patches) == 6
    finally:
        plt.close('all')


@pytest.mark.parametrize('fault', [
    'weight', 'balanced_weights', 'hash', 'answer', 'outcome', 'summary',
    'order', 'duplicate', 'review_status', 'downstream_accuracy', 'cost', 'latency',
    'assumption', 'seed', 'duplicate_json', 'execution_count',
])
def test_tampered_saved_output_rejected(fault):
    notebook = deepcopy(json.loads(NOTEBOOK.read_text(encoding='utf-8')))
    saved = saved_provenance(notebook)
    rows = saved['spaces']['dispersed']
    if fault == 'weight':
        rows[0]['weight'] = '1/125'
    elif fault == 'balanced_weights':
        rows[0]['weight'] = str(Fraction(rows[0]['weight']) + Fraction(1, 125))
        rows[1]['weight'] = str(Fraction(rows[1]['weight']) - Fraction(1, 125))
    elif fault == 'hash':
        saved['fixture_sha256'] = '0' * 64
    elif fault == 'answer':
        rows[0]['answer'] = '10'
    elif fault == 'outcome':
        rows[0]['outcome'] = 'accepted_wrong'
    elif fault == 'summary':
        saved['summaries'][0]['exact']['accepted_correct'] = '1'
    elif fault == 'order':
        rows.reverse()
    elif fault == 'duplicate':
        rows[1] = deepcopy(rows[0])
    elif fault == 'review_status':
        rows[0]['review_status'] = 'reviewed'
    elif fault == 'duplicate_json':
        notebook['cells'][-1]['outputs'].append({
            'output_type': 'display_data', 'data': {'application/json': deepcopy(saved)},
            'metadata': {}})
    elif fault == 'execution_count':
        notebook['cells'][-1]['execution_count'] = 99
    elif fault == 'assumption':
        saved['assumption'] = 'correlated'
    else:
        saved[fault] = 1
    with pytest.raises(AssertionError):
        assert_saved_contract(notebook)
