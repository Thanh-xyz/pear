"""AP252: synthetic notebook/helper parity, filters and metamorphic contracts."""
from copy import deepcopy
import json
from pathlib import Path
import socket

import pandas as pd
import pytest

from eval.router_pair_discordance import CELLS, analyze_router_pair
from examples.router_pair_discordance_offline import serializable

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/80_router_pair_discordance_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    import nbformat
    from nbclient import NotebookClient
    return NotebookClient(nbformat.read(NOTEBOOK, as_version=4), timeout=120,
                          kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_clean_run_and_saved_outputs(executed):
    for notebook in (executed, json.loads(NOTEBOOK.read_text())):
        outputs = [o for c in notebook['cells'] if c['cell_type'] == 'code'
                   for o in c['outputs']]
        assert not any(o['output_type'] == 'error' for o in outputs)
        assert any('image/png' in o.get('data', {}) for o in outputs)
        assert any('text/html' in o.get('data', {}) for o in outputs)
        text = json.dumps(outputs)
        for token in (*CELLS, 'not_reviewed', 'fixture_sha256', 'sorted_scope_ids_sha256',
                      'caller_declared_not_verified', 'null'):
            assert token in text
        assert all(c['execution_count'] is not None for c in notebook['cells']
                   if c['cell_type'] == 'code')


@pytest.fixture
def ns(monkeypatch):
    import eval.router_pair_discordance as helper
    import matplotlib.pyplot as plt
    calls = []
    original = helper.analyze_router_pair

    def spy(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    def blocked(*args, **kwargs):
        raise AssertionError('Network forbidden')

    monkeypatch.setattr(helper, 'analyze_router_pair', spy)
    monkeypatch.setattr(socket, 'create_connection', blocked)
    monkeypatch.setattr(socket, 'getaddrinfo', blocked)
    monkeypatch.setattr(plt, 'show', lambda: None)
    monkeypatch.chdir(ROOT / 'notebooks')
    namespace = {}
    for cell in json.loads(NOTEBOOK.read_text())['cells']:
        if cell['cell_type'] == 'code':
            exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), namespace)
    namespace['_calls'] = calls
    yield namespace
    plt.close('all')


def test_counts_denominators_metadata_and_figure(ns):
    r, s = ns['result'], ns['summary']
    assert ns['_calls']  # actual shared helper, no copied audit logic
    assert r['cells']['count'].tolist() == [1, 1, 1, 1, 3]
    assert s['scope_rows'] == 7 and s['complete_pairs'] == 4
    assert s['complete_pair_coverage'] == pytest.approx(4 / 7)
    assert s['delta_accuracy_complete_pair'] == 0
    assert s['delta_accuracy_full_scope'] is None
    assert len(ns['fixture_sha256']) == len(s['sorted_scope_ids_sha256']) == 64
    for side in ('a', 'b'):
        assert r[f'metadata_{side}'] == ns['fixture_result'][f'metadata_{side}']
    ax = ns['ax']
    assert ax.get_ylim()[0] == 0
    assert ax.get_ylabel() == 'Count (IDs)'
    assert ax.get_legend() is not None
    assert [p.get_height() for p in ax.patches] == [1, 1, 1, 1, 3]
    assert 'scope 7 IDs; complete 4 pairs' in ax.get_title()


@pytest.mark.parametrize('group', [None, *CELLS])
def test_filters_exact_ids_cached_nonmutating(ns, group):
    before = deepcopy(serializable(ns['result']))
    calls = len(ns['_calls'])
    selected = ns['filter_review'](ns['result'], group)
    expected = (ns['result']['pairs']['id'].tolist() if group is None
                else ns['result']['ids_by_cell'][group])
    assert selected['id'].tolist() == expected
    assert selected['review_status'].eq('not_reviewed').all()
    selected['review_status'] = 'changed-view-only'
    assert serializable(ns['result']) == before
    assert len(ns['_calls']) == calls


def test_unknown_filter_rejected(ns):
    with pytest.raises(ValueError, match='Unknown correctness group'):
        ns['filter_review'](ns['result'], 'routing-label-3')


def test_permutation_and_asymmetric_swap(ns):
    a, b = ns['a'].copy(deep=True), ns['b'].copy(deep=True)
    # Break the fixture's tied accuracies so sign reversal is not a vacuous zero check.
    b.loc[b.id.eq('003'), 'correct'] = False
    ma, mb = ns['result']['metadata_a'], ns['result']['metadata_b']
    r = analyze_router_pair(a, b, metadata_a=ma, metadata_b=mb)
    permuted = analyze_router_pair(a.sample(frac=1, random_state=252),
                                   b.sample(frac=1, random_state=253),
                                   metadata_a=ma, metadata_b=mb)
    assert serializable(r) == serializable(permuted)
    swapped = analyze_router_pair(b, a, metadata_a=mb, metadata_b=ma)
    assert swapped['ids_by_cell']['only_a_correct'] == r['ids_by_cell']['only_b_correct']
    assert swapped['ids_by_cell']['only_b_correct'] == r['ids_by_cell']['only_a_correct']
    assert r['summary']['delta_accuracy_complete_pair'] == .25
    assert swapped['summary']['delta_accuracy_complete_pair'] == -.25
    assert swapped['summary']['delta_accuracy_full_scope'] is None


@pytest.mark.parametrize('mismatch', ['scope', 'split'])
def test_mismatched_scope_or_split_refused(ns, mismatch):
    b = ns['b'].copy(deep=True)
    mb = deepcopy(ns['result']['metadata_b'])
    if mismatch == 'scope':
        b = b.iloc[:-1]
    else:
        mb['split'] = 'train'
    with pytest.raises(ValueError, match='Different'):
        analyze_router_pair(ns['a'], b, metadata_a=ns['result']['metadata_a'], metadata_b=mb)
