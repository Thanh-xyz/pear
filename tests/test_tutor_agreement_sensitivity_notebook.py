"""AP276: shared helper parity, null semantics, figure and clean-kernel outputs."""
import hashlib
import json
from pathlib import Path
import socket

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/tutor_agreement_sensitivity_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    import nbformat
    from nbclient import NotebookClient
    return NotebookClient(nbformat.read(NOTEBOOK, as_version=4), timeout=120,
                          kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


@pytest.fixture
def namespace(monkeypatch):
    import examples.tutor_agreement_sensitivity_offline as helper
    original = helper.run_example
    calls = []

    def spy():
        calls.append(True)
        return original()

    def denied(*args, **kwargs):
        raise AssertionError('network forbidden')

    monkeypatch.setattr(helper, 'run_example', spy)
    for name in ('connect', 'connect_ex'):
        monkeypatch.setattr(socket.socket, name, denied)
    monkeypatch.setattr(socket, 'create_connection', denied)
    monkeypatch.setattr(socket, 'getaddrinfo', denied)
    monkeypatch.chdir(ROOT / 'notebooks')
    ns = {}
    for cell in json.loads(NOTEBOOK.read_text())['cells']:
        if cell['cell_type'] == 'code':
            exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
    ns['_calls'] = calls
    yield ns
    ns['plt'].close('all')


def test_clean_run_and_saved_outputs(executed):
    saved = json.loads(NOTEBOOK.read_text())
    for cells in (executed.cells, saved['cells']):
        code = [c for c in cells if c['cell_type'] == 'code']
        assert all(c['execution_count'] is not None for c in code)
        outputs = [o for c in code for o in c['outputs']]
        assert not any(o['output_type'] == 'error' for o in outputs)
        assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
        assert any('text/html' in o.get('data', {}) for o in outputs)
        assert 'fixture_sha256' in json.dumps(outputs)
        assert 'not_reviewed' in json.dumps(outputs)


def test_shared_helper_parity_and_cached_filters(namespace):
    from examples.tutor_agreement_sensitivity_offline import run_example
    ns = namespace
    assert ns['result'] == run_example()
    canonical = json.dumps(ns['result'], sort_keys=True, ensure_ascii=False, allow_nan=False)
    assert ns['fixture_sha256'] == hashlib.sha256(canonical.encode()).hexdigest()
    assert ns['provenance']['human_review_count'] == ns['provenance']['live_calls'] == 0
    assert ns['provenance']['selection_review_status'] == 'not_reviewed'
    for name, arm in ns['result']['arms'].items():
        actual = ns['select_view'](name).set_index('criterion', drop=False)
        for expected in arm['descriptive_table']:
            if expected['mode'] != 'all':
                continue
            row = actual.loc[expected['criterion']]
            for key, value in expected.items():
                assert row[key] == value
            agreement = arm['contract']['agreement']
            stats = None if agreement is None else (agreement['overall'] if expected['criterion'] == 'all' else agreement['by_criterion'][expected['criterion']])
            for key in ('pearson', 'spearman'):
                assert row[key] == (None if stats is None else stats[key])
    before = ns['metric_table'].copy(deep=True)
    ns['select_view']('partial').loc[:, 'arm'] = 'local-only'
    with pytest.raises(ValueError):
        ns['select_view']('new-arm')
    with pytest.raises(ValueError):
        ns['select_view'](mode='unknown')
    pd.testing.assert_frame_equal(before, ns['metric_table'])
    assert len(ns['_calls']) == 2  # notebook once + explicit parity call above


def test_undefined_and_unsupported_remain_null(namespace):
    ns = namespace
    ceiling = ns['select_view']('ceiling')
    assert all(v is None for v in ceiling['pearson'])
    assert all(v is None for v in ceiling['spearman'])
    assert all(v == 1 for v in ceiling['exact_agreement'])
    partial = ns['select_view']('partial')
    assert set(partial['contract_status']) == {'unsupported_incomplete_ratings'}
    assert all(v is None for v in partial['pearson'])
    assert partial.set_index('criterion').loc['all', 'n_pairs'] == 27
    assert ns['select_view']('partial', 'hint').set_index('criterion').loc['natural_vi', 'n_pairs'] == 2
    json.dumps(ns['metric_table'].to_dict('records'), allow_nan=False)


def test_figure_score_units_identity_and_denominators(namespace):
    ns = namespace
    assert len(ns['axes']) == 4
    for ax, (name, pairs) in zip(ns['axes'], ns['plot_pairs'].items()):
        expected = 27 if name == 'partial' else 32
        assert len(pairs) == expected
        assert f'n={expected}/32' in ax.get_title()
        assert list(ax.lines[0].get_xdata()) == [1, 5]
        assert list(ax.lines[0].get_ydata()) == [1, 5]
        assert list(ax.get_xticks()) == list(range(1, 6))
        assert list(ax.get_yticks()) == list(range(1, 6))
        assert 'points, 1–5' in ax.get_xlabel()
        assert 'points, 1–5' in ax.get_ylabel()
        assert ax.get_legend() is not None
    assert set(ns['plot_pairs']['ceiling']) == {(5, 5)}
    assert all(b - a == 1 for a, b in ns['plot_pairs']['level_shift'])
