"""AP250: offline helper parity, null semantics, cached UI and clean kernel."""
from copy import deepcopy
import json
from pathlib import Path
import socket

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/78_cache_group_uncertainty_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    import nbformat
    from nbclient import NotebookClient
    nb = nbformat.read(NOTEBOOK, as_version=4)
    return NotebookClient(nb, timeout=120, kernel_name='python3',
        resources={'metadata': {'path': str(ROOT)}}).execute()


@pytest.fixture
def namespace(monkeypatch):
    import eval.cache_group_uncertainty as helper
    calls = []
    original = helper.bootstrap_cache_groups

    def spy(records, **kwargs):
        calls.append(kwargs.copy())
        return original(records, **kwargs)

    def denied(*args, **kwargs):
        raise AssertionError('network forbidden')

    monkeypatch.setattr(helper, 'bootstrap_cache_groups', spy)
    monkeypatch.setattr(socket.socket, 'connect', denied)
    monkeypatch.setattr(socket.socket, 'connect_ex', denied)
    monkeypatch.setattr(socket, 'create_connection', denied)
    monkeypatch.setattr(socket, 'getaddrinfo', denied)
    monkeypatch.chdir(ROOT / 'notebooks')
    ns = {}
    for cell in json.loads(NOTEBOOK.read_text())['cells']:
        if cell['cell_type'] == 'code':
            exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
    ns['_calls'] = calls
    return ns


def test_clean_kernel_and_saved_outputs(executed):
    saved = json.loads(NOTEBOOK.read_text())
    for cells in (executed.cells, saved['cells']):
        code = [c for c in cells if c['cell_type'] == 'code']
        assert all(c['execution_count'] is not None for c in code)
        outputs = [o for c in code for o in c['outputs']]
        assert not any(o['output_type'] == 'error' for o in outputs)
        assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
        assert any('text/html' in o.get('data', {}) for o in outputs)
        text = json.dumps(outputs)
        assert 'fixture_sha256' in text and 'not_reviewed' in text


def test_helper_parity_and_denominators(namespace):
    from eval.cache_group_uncertainty import bootstrap_cache_groups
    ns = namespace
    for scenario, rows in ns['fixtures'].items():
        expected = bootstrap_cache_groups(rows, theta=ns['THETA'],
            n_bootstrap=ns['N_BOOTSTRAP'], seed=ns['SEED'])
        assert ns['summaries'][scenario] == expected
        table = ns['select_scenario'](scenario).set_index('metric')
        for metric, stats in expected['metrics'].items():
            row = table.loc[metric]
            assert row['n_groups'] == 3 and row['n_pairs'] == 5
            for key, value in stats.items():
                assert row[key] == value
            assert row['n_undefined_replicates'] == 2000 - stats['n_valid_replicates']
        assert table.loc['correct_hit_precision', 'denominator'] == expected['counts']['evaluated_hits']
        assert table.loc['evaluator_false_hit_rate', 'denominator'] == expected['counts']['n_adversarial']
    assert ns['summaries']['uneven_wrong_entry']['counts']['wrong_entry_hits'] == 1
    assert ns['group_sizes'].query("scenario == 'uneven_wrong_entry'")['n_pairs'].tolist() == [3, 1, 1]
    assert {r['review_status'] for rows in ns['fixtures'].values() for r in rows} == {'not_reviewed'}
    assert len(ns['fixture_sha256']) == 64
    assert len({c['theta'] for c in ns['_calls']}) == 1


def test_empty_denominators_remain_null(namespace):
    ns = namespace
    for scenario, metric in [('no_hits', 'correct_hit_precision'),
                             ('no_negatives', 'evaluator_false_hit_rate')]:
        row = ns['select_scenario'](scenario).set_index('metric').loc[metric]
        assert row['denominator'] == 0
        assert row['point_estimate'] is None and row['ci95'] is None
        assert row['n_valid_replicates'] == 0
    json.dumps(ns['metric_table'].to_dict('records'), allow_nan=False)
    baseline = ns['select_scenario']().set_index('metric')
    assert 0 < baseline.loc['correct_hit_precision', 'n_valid_replicates'] < 2000
    assert 0 < baseline.loc['evaluator_false_hit_rate', 'n_valid_replicates'] < 2000


def test_seed_repro_and_cached_selection(namespace):
    from eval.cache_group_uncertainty import bootstrap_cache_groups
    ns = namespace
    before = deepcopy(ns['fixtures'])
    table = ns['metric_table'].copy(deep=True)
    n_calls = len(ns['_calls'])
    chosen = ns['select_scenario']('no_hits')
    chosen.loc[:, 'scenario'] = 'view-only'
    with pytest.raises(ValueError):
        ns['select_scenario']('missing')
    assert len(ns['_calls']) == n_calls
    pd.testing.assert_frame_equal(ns['metric_table'], table)
    assert ns['fixtures'] == before
    for name, rows in before.items():
        assert bootstrap_cache_groups(list(reversed(rows)), theta=ns['THETA'],
            seed=ns['SEED'], n_bootstrap=ns['N_BOOTSTRAP']) == ns['summaries'][name]


def test_plot_semantics(namespace):
    ns = namespace
    assert len(ns['axes']) == 3
    assert ns['axes'][0].get_ylabel() == 'Proportion [0–1], unitless'
    assert ns['axes'][0].get_legend() is not None
    for ax in ns['axes']:
        assert ax.get_ylim()[0] == 0
        assert len(ax.get_xticklabels()) == 4
        assert 'denominator' in ax.get_xlabel()
