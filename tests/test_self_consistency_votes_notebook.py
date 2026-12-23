"""AP157: offline execution, API parity, hand counts and immutable selectors."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import socket

import nbformat
import pytest

from eval.self_consistency_diagnostics import analyze_self_consistency_trace, self_consistency_tier_table

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/70_self_consistency_votes_offline.ipynb'


@pytest.fixture(scope='module')
def executed(tmp_path_factory):
    ns = {'__name__': '__main__', 'ARTIFACT_ROOT': tmp_path_factory.mktemp('ap157')}

    def denied(*args, **kwargs):
        raise AssertionError('Network forbidden in AP157')

    with pytest.MonkeyPatch.context() as patch:
        for obj, attr in [(socket.socket, 'connect'), (socket.socket, 'connect_ex'),
                          (socket, 'create_connection'), (socket, 'getaddrinfo')]:
            patch.setattr(obj, attr, denied)
        for cell in nbformat.read(NOTEBOOK, 4).cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    return ns


def test_api_parity_and_hand_counts(executed):
    ns = executed
    assert len(ns['records']) == 5 and len(ns['tiers']) == 10
    for record, summary in zip(ns['records'], ns['summaries']):
        params = {key: record[key] for key in ('k', 'min_votes')}
        diag = analyze_self_consistency_trace(record['result'], **params)
        assert {key: summary[key] for key in diag} == diag
        actual = ns['filter_tiers'](ns['tiers'], run=record['run_id'])
        expected = self_consistency_tier_table(record['result'], **params).to_dict('records')
        assert [{key: row[key] for key in ref} for row, ref in zip(actual, expected)] == expected
    rows = ns['by_run']
    assert rows['local']['known_cost_usd'] == pytest.approx(.003)
    assert rows['flash']['known_latency_s'] == 4.5
    assert rows['fallback']['calls_count'] == 9
    assert rows['empty_missing']['known_cost_usd'] == pytest.approx(.23)
    assert rows['empty_missing']['unknown_latency_count'] == 4
    assert rows['empty_missing']['rows'][0]['known_cost_usd'] is None
    assert rows['empty_missing']['rows'][-1]['cumulative_cost_usd'] is None
    assert ns['tiers'].review_status.eq('not_reviewed').all()


def test_filters_are_deep_copies(executed):
    ns = executed
    before = deepcopy(ns['tiers'].to_dict('records'))
    fixture_hash = ns['digest'](ns['fixture'])
    result = ns['filter_tiers'](ns['tiers'], run='flash', tier='local')
    assert len(result) == 1
    result[0]['vote_groups']['MUTATED'] = 100
    result[0]['calls_count'] = 100
    assert ns['filter_tiers'](ns['tiers'], tier='absent') == []
    assert ns['tiers'].to_dict('records') == before
    assert ns['digest'](ns['fixture']) == fixture_hash == ns['fixture_hash']


@pytest.mark.parametrize('corruption', ['counter', 'path', 'answer', 'truncated'])
def test_reject_broken_trace(executed, corruption):
    result = deepcopy(executed['records'][0]['result'])
    if corruption == 'counter':
        result['calls_count'] = 99
    elif corruption == 'path':
        result['trace'][0]['tier'] = 'pro'
    elif corruption == 'answer':
        result['answer'] = 'broken'
    else:
        result['trace'].pop()
    for helper in (analyze_self_consistency_trace, self_consistency_tier_table):
        with pytest.raises(ValueError):
            helper(result)


def test_artifacts_chart_and_strict_json(executed):
    ns = executed
    out = ns['OUT']
    manifest = json.loads((out / 'manifest.json').read_text())
    assert len(manifest) == 8
    for name, digest in manifest.items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == digest
        if name.endswith('.json'):
            json.loads((out / name).read_text(), parse_constant=lambda v: pytest.fail(v))
    assert json.loads((out / 'fixture.json').read_text()) == ns['fixture']
    assert (out / 'calls_cost.png').read_bytes().startswith(b'\x89PNG')
    for ax in ns['axes']:
        assert ax.get_ylim()[0] == 0 and ax.get_xlabel() and ax.get_ylabel()
        assert ax.get_legend() is not None
    assert sum(p.get_height() for p in ns['axes'][0].patches) == 31
    assert len(ns['axes'][1].patches) == 9  # wholly unknown local batch has no zero bar


def test_saved_clean_run():
    nb = nbformat.read(NOTEBOOK, 4)
    nbformat.validate(nb)
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
    outputs = [o for c in cells for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    evidence = [o.data['application/json'] for o in outputs if 'application/json' in o.get('data', {})]
    assert evidence[-1]['metadata']['n_runs'] == 5
    assert evidence[-1]['metadata']['n_tier_rows'] == 10
    for path, digest in evidence[-1]['metadata']['helpers'].items():
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest
