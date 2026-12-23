"""AP263: cached UI parity with AP235; no new normalization decisions."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import socket

import pytest

from examples import self_consistency_normalization_offline as harness
from notebooks.consensus_normalization_offline import PAIR_KINDS, build_views, filter_pairs, plot_pair_counts

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/89_consensus_normalization_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    import nbformat
    from nbclient import NotebookClient
    return NotebookClient(nbformat.read(NOTEBOOK, as_version=4), timeout=120,
                          kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_clean_kernel_outputs(executed):
    outputs = [o for c in executed.cells if c.cell_type == 'code' for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    assert any('text/html' in o.get('data', {}) for o in outputs)
    assert all(c.execution_count is not None for c in executed.cells if c.cell_type == 'code')
    text = json.dumps(outputs)
    for expected in ('input_sha256', 'not_reviewed', 'excluded_pairs', 'oracle_equivalence_class'):
        assert expected in text


@pytest.fixture
def namespace(monkeypatch):
    original_run, original_consensus = harness.run_example, harness.majority_consensus
    calls = {'run': 0, 'consensus': 0}

    def run_spy():
        calls['run'] += 1
        return original_run()

    def consensus_spy(*args, **kwargs):
        calls['consensus'] += 1
        return original_consensus(*args, **kwargs)

    def denied(*args, **kwargs):
        raise AssertionError('network forbidden')

    monkeypatch.setattr(harness, 'run_example', run_spy)
    monkeypatch.setattr(harness, 'majority_consensus', consensus_spy)
    for target, attr in ((socket, 'create_connection'), (socket, 'getaddrinfo'),
                         (socket.socket, 'connect')):
        monkeypatch.setattr(target, attr, denied)
    monkeypatch.chdir(ROOT / 'notebooks')
    ns = {}
    for cell in json.loads(NOTEBOOK.read_text())['cells']:
        if cell['cell_type'] == 'code':
            exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
    ns['_calls'] = calls
    return ns


def test_summary_votes_clusters_and_hash(namespace):
    ns = namespace
    result = ns['cached']
    assert result == harness.run_example()
    assert result['summary'] == dict(scenario_count=7, vote_count=21,
                                   false_merge_pairs=2, false_split_pairs=4)
    assert len(ns['votes']) == 21 and len(ns['pairs']) == 21
    encoded = json.dumps(harness.fixed_fixture(), sort_keys=True, allow_nan=False, separators=(',', ':'))
    assert ns['input_sha256'] == hashlib.sha256(encoded.encode()).hexdigest()
    assert ns['input_sha256'] == '5d8569f002e37a6bbe2cb8dfc8b55f761a2a1ee14d1b26be1da0f058449f2803'
    assert result['cost_usd'] is result['latency_s'] is None
    assert ns['scenarios']['eligible_pairs'].sum() == 18
    assert ns['scenarios']['excluded_pairs'].sum() == 3
    assert ns['scenarios']['no_finding'].sum() == 12
    for frame in ns['views'].values():
        assert set(frame['review_status']) == {'not_reviewed'}
    for scenario in result['scenarios']:
        sid = scenario['scenario_id']
        votes = ns['votes'].query('scenario_id == @sid').set_index('vote_id')
        assert votes['consensus'].tolist() == [scenario['consensus']] * 3
        for expected in scenario['votes']:
            for field, value in expected.items():
                if field != 'vote_id':
                    assert votes.loc[expected['vote_id'], field] == value
        clusters = ns['clusters'].query('scenario_id == @sid')
        assert clusters[['normalized_answer', 'members', 'size']].to_dict('records') == scenario['clusters']
        for cluster in clusters.to_dict('records'):
            assert set(votes.index[votes['cluster'].eq(cluster['cluster'])]) == set(cluster['members'])
    assert ns['clusters']['normalized_answer'].notna().all()
    assert ns['votes'].loc[ns['votes']['normalized_answer'].isna(), 'cluster'].isna().all()


def test_every_pair_membership_matches_harness(namespace):
    ns = namespace
    for scenario in ns['cached']['scenarios']:
        sid = scenario['scenario_id']
        frame = ns['pairs'].query('scenario_id == @sid')
        assert len(frame) == 3
        assert not frame.duplicated(['left_vote_id', 'right_vote_id']).any()
        for kind, key in (('false_merge', 'false_merge_pairs'),
                          ('false_split', 'false_split_pairs'), ('excluded_pairs', 'excluded_pairs')):
            selected = frame.loc[frame['finding_kind'].eq(kind)]
            actual = selected[['left_vote_id', 'right_vote_id']].values.tolist()
            assert actual == scenario[key]
        by_id = {v['vote_id']: v for v in scenario['votes']}
        for row in frame.to_dict('records'):
            assert row['consensus'] == scenario['consensus']
            for side in ('left', 'right'):
                vote = by_id[row[f'{side}_vote_id']]
                for field in ('raw_response', 'normalized_answer', 'oracle_equivalence_class'):
                    assert row[f'{side}_{field}'] == vote[field]
                if vote['normalized_answer'] is None:
                    assert row[f'{side}_cluster'] is None


@pytest.mark.parametrize('filters,n', [
    ({}, 21), ({'finding_kind': 'false_merge'}, 2),
    ({'finding_kind': 'false_split'}, 4), ({'finding_kind': 'excluded_pairs'}, 3),
    ({'finding_kind': 'no_finding'}, 12), ({'scenario_id': 'numeric_notation'}, 3),
    ({'scenario_id': 'no_majority', 'finding_kind': 'false_merge'}, 0),
    ({'scenario_id': ''}, 0), ({'scenario_id': 'absent'}, 0),
    ({'finding_kind': ''}, 0), ({'finding_kind': 'absent'}, 0),
])
def test_filters_no_recompute_or_mutation(namespace, filters, n):
    ns = namespace
    before = deepcopy(ns['cached'])
    calls = dict(ns['_calls'])
    original = ns['pairs'].copy(deep=True)
    selected = filter_pairs(ns['pairs'], **filters)
    assert len(selected) == n
    selected['review_status'] = 'changed-view-only'
    assert ns['pairs'].equals(original) and ns['cached'] == before
    assert ns['_calls'] == calls == {'run': 1, 'consensus': 28}


def test_ui_uses_cached_memberships_not_new_rules():
    cached = harness.run_example()
    # A deliberate diagnostic override must be preserved by the presentation layer.
    cached['scenarios'][0]['false_merge_pairs'] = [['presentation-1', 'presentation-2']]
    cached['scenarios'][0]['false_merge_count'] = 1
    frame = build_views(cached)['pairs']
    assert len(filter_pairs(frame, scenario_id='presentation', finding_kind='false_merge')) == 1


def test_figure_units_legend_baseline_and_denominators():
    import matplotlib.pyplot as plt
    scenarios = build_views(harness.run_example())['scenarios']
    fig, ax = plot_pair_counts(scenarios)
    assert ax.get_ylim()[0] == 0
    assert 'pairs' in ax.get_ylabel()
    assert 'scenario' in ax.get_xlabel()
    assert ax.get_legend_handles_labels()[1] == list(PAIR_KINDS)
    assert [text.get_text() for text in ax.texts] == [
        f'N={r.total_pairs}\nE={r.eligible_pairs}' for r in scenarios.itertuples()]
    for index in range(7):
        assert sum(container[index].get_height() for container in ax.containers) == 3
    plt.close(fig)
