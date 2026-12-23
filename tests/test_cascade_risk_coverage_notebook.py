"""AP255: clean-kernel output and cached UI versus helper and hand oracle."""
from copy import deepcopy
import json
from pathlib import Path
import socket

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/81_cascade_risk_coverage_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    import nbformat
    from nbclient import NotebookClient
    nb = nbformat.read(NOTEBOOK, as_version=4)
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_clean_kernel_and_saved_outputs(executed):
    for nb in (executed, json.loads(NOTEBOOK.read_text())):
        cells = nb['cells']
        outputs = [o for c in cells if c['cell_type'] == 'code' for o in c['outputs']]
        assert not any(o['output_type'] == 'error' for o in outputs)
        assert any('image/png' in o.get('data', {}) for o in outputs)
        assert any('text/html' in o.get('data', {}) for o in outputs)
        assert all(c['execution_count'] is not None for c in cells if c['cell_type'] == 'code')
        text = json.dumps(outputs)
        for token in ('input_sha256', 'synthetic', 'not_reviewed', 'not_wall_clock'):
            assert token in text


@pytest.fixture
def namespace(monkeypatch):
    import examples.cascade_risk_coverage_offline as helper
    original = helper.run_example
    calls = []

    def spy():
        calls.append(1)
        return original()

    def blocked(*args, **kwargs):
        raise AssertionError('network forbidden')

    monkeypatch.setattr(helper, 'run_example', spy)
    monkeypatch.setattr(socket, 'create_connection', blocked)
    monkeypatch.setattr(socket, 'getaddrinfo', blocked)
    monkeypatch.chdir(ROOT / 'notebooks')
    ns = {}
    import matplotlib
    matplotlib.use('Agg')
    for cell in json.loads(NOTEBOOK.read_text())['cells']:
        if cell['cell_type'] == 'code':
            exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
    ns['_calls'] = calls
    ns['_expected'] = original()
    yield ns
    import matplotlib.pyplot as plt
    plt.close('all')


def test_table_helper_and_hand_counted_oracle(namespace):
    ns = namespace
    assert ns['cached'] == ns['_expected']
    expected = pd.json_normalize(ns['_expected']['policy_summaries'], sep='.')
    pd.testing.assert_frame_equal(ns['policy_table'].drop(columns='policy'), expected)
    pd.testing.assert_frame_equal(ns['row_table'][list(ns['_expected']['rows'][0])],
                                  pd.DataFrame(ns['_expected']['rows'], dtype=object))
    p = ns['policy_table']
    for field, values in {
        'acceptance_coverage.numerator': [5, 5, 4],
        'acceptance_coverage.denominator': [7, 7, 7],
        'observed_selective_risk.numerator': [1, 1, 0],
        'observed_selective_risk.denominator': [3, 3, 2],
        'cheap_correctness_coverage.denominator': [5, 5, 4],
        'correctness_coverage.numerator': [5, 5, 5],
        'correctness_unknown': [2, 2, 2],
        'cheap_correctness_unknown': [2, 2, 2],
        'missing_observation_count': [1, 1, 1],
        'calls_count': [24, 36, 42], 'latency_s': [42, 63, 81],
        'pro_consensus': [1, 1, 2], 'pro_fallback': [1, 1, 1],
    }.items():
        assert p[field].tolist() == values
    assert p['cost_usd'].tolist() == pytest.approx([.474, .711, 1.041])
    assert len(ns['cached']['input_sha256']) == 64
    assert set(ns['row_table']['review_status']) == {'not_reviewed'}
    assert all(isinstance(i, str) for i in ns['row_table']['id'])
    assert ns['risk_ax'].get_xlabel() and ns['risk_ax'].get_ylabel()
    assert not ns['risk_ax'].lines
    assert ns['latency_ax'].get_ylim()[0] == 0


@pytest.mark.parametrize('policies,groups,n', [
    (None, None, 21), ([], None, 0), (None, [], 0),
    (['absent'], None, 0), (None, ['known'], 15),
    (None, ['explicit_unknown'], 3), (None, ['missing'], 3),
    (['k=3, min_votes=3'], ['known'], 5),
])
def test_cache_filters_nonmutating(namespace, policies, groups, n, capsys):
    ns = namespace
    before = deepcopy(ns['cached'])
    p, r = ns['policy_table'].copy(deep=True), ns['row_table'].copy(deep=True)
    ledger, rows = ns['show_cached'](policies, groups)
    assert len(rows) == n
    if n == 0:
        assert 'Empty selection' in capsys.readouterr().out
    rows['review_status'] = 'view-only'
    ledger['cost_usd'] = -1
    assert ns['cached'] == before
    pd.testing.assert_frame_equal(p, ns['policy_table'])
    pd.testing.assert_frame_equal(r, ns['row_table'])
    assert len(ns['_calls']) == 1


def test_widget_callback_uses_cache(namespace):
    ns = namespace
    if 'policy_picker' not in ns:
        pytest.skip('Optional ipywidgets absent; callable interface tested')
    ns['policy_picker'].value = ()
    ns['group_picker'].value = ('missing',)
    ns['policy_picker'].value = ('k=3, min_votes=3',)
    assert len(ns['_calls']) == 1
    assert len(ns['row_table']) == 21
