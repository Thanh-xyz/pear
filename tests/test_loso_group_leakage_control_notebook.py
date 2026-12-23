"""AP277: shared helper parity, memberships, cached fold selection, clean kernel."""
from copy import deepcopy
import json
from pathlib import Path
import socket

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/loso_group_leakage_control_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    import nbformat
    from nbclient import NotebookClient
    nb = nbformat.read(NOTEBOOK, as_version=4)
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


@pytest.fixture
def namespace(monkeypatch):
    from examples import loso_group_leakage_control_offline as helper
    calls = []
    original = helper.run_example

    def spy(*args, **kwargs):
        assert not args and not kwargs, 'Notebook must not pass output_dir or change fixture'
        calls.append(True)
        return original()

    def denied(*args, **kwargs):
        raise AssertionError('network forbidden')

    monkeypatch.setattr(helper, 'run_example', spy)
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
        assert [c['execution_count'] for c in code] == list(range(1, len(code) + 1))
        outputs = [o for c in code for o in c['outputs']]
        assert not any(o['output_type'] == 'error' for o in outputs)
        assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
        text = json.dumps(outputs)
        for marker in ('fixture_sha256', 'report_sha256', 'not_reviewed', 'leaky_control', 'invalid_for_reporting'):
            assert marker in text


def test_helper_parity_and_paired_membership(namespace):
    from examples.loso_group_leakage_control_offline import run_example
    ns = namespace
    assert ns['_calls'] == [True]
    assert ns['report'] == run_example()
    assert len(ns['summary']) == 8
    for source, policies in ns['report']['folds'].items():
        standard, control = policies['standard'], policies['leaky_control']
        assert standard['evaluation_sha256'] == control['evaluation_sha256']
        assert not (set(r['group_id'] for r in standard['fit_rows']) &
                    set(r['group_id'] for r in standard['eval_rows']))
        view = ns['select_fold'](source)
        for policy, fold in policies.items():
            assert fold['invalid_for_reporting'] is True
            members = view['membership'].query('policy == @policy')
            for role, key in [('fit', 'fit_rows'), ('eval', 'eval_rows')]:
                assert members.query('role == @role').id.tolist() == [r['id'] for r in fold[key]]
            assert view['purged'].query('policy == @policy').id.tolist() == fold['purged_ids']
        assert len(view['purged']) == 6
        assert set(view['purged'].group_id) == set(control['overlap_groups'])
        assert len(view['witnesses']) == 6
        assert set(view['witnesses'].policy) == {'leaky_control'}
        for witness in view['witnesses'].itertuples():
            for key, rows_key in [('fit_ids', 'fit_rows'), ('eval_ids', 'eval_rows')]:
                assert getattr(witness, key) == [r['id'] for r in control[rows_key] if r['group_id'] == witness.group_id]
    assert set(ns['membership'].review_status) == {'not_reviewed'}


def test_selection_is_cached_and_detached(namespace, monkeypatch):
    ns = namespace
    before = deepcopy(ns['report'])
    tables = {k: ns[k].copy(deep=True) for k in ('summary', 'membership', 'purged', 'witnesses')}

    def denied(*args, **kwargs):
        raise AssertionError('filter must not refit')

    monkeypatch.setitem(ns, 'run_example', denied)
    for source in ns['report']['folds']:
        view = ns['select_fold'](source)
        view['membership'].loc[:, 'id'] = 'view-only'
        assert view['summary'].n_eval.tolist() == [9, 9]
    with pytest.raises(ValueError):
        ns['select_fold']('missing')
    assert ns['_calls'] == [True]
    assert ns['report'] == before
    for key, table in tables.items():
        pd.testing.assert_frame_equal(ns[key], table)


def test_paired_plot_semantics(namespace):
    ns = namespace
    ax = ns['ax']
    assert ax.get_ylim() == (0, 1)
    assert 'control-minus-standard' in ax.get_ylabel()
    assert '9 evaluation rows per policy' in ax.get_xlabel()
    assert 'invalid_for_reporting' in ax.get_title()
    assert ax.get_legend() is not None
    for bar, pair in zip(ax.patches, ns['report']['pairs'], strict=True):
        fold = ns['report']['folds'][pair['held_out_source']]
        delta = fold['leaky_control']['accuracy'] - fold['standard']['accuracy']
        assert bar.get_height() == pytest.approx(delta)
