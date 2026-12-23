"""AP271 offline presentation contract; AP227 remains the only fit implementation."""
import ast
import base64
from pathlib import Path
import socket

import nbformat
import numpy as np
import pandas as pd
import pytest

from examples import learning_curve_seed_sensitivity_offline as helper

NOTEBOOK = Path(__file__).resolve().parents[1] / 'notebooks/97_learning_curve_subset_seed_offline.ipynb'


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError('network/real data/file write forbidden')
    for target, name in [(socket, 'create_connection'), (socket, 'getaddrinfo'),
                         (socket.socket, 'connect'), (socket.socket, 'connect_ex')]:
        monkeypatch.setattr(target, name, deny)
    for name in ('read_csv', 'read_parquet', 'read_json', 'read_pickle'):
        monkeypatch.setattr(pd, name, deny)
    monkeypatch.setattr(Path, 'write_text', deny)
    monkeypatch.setattr(Path, 'write_bytes', deny)


def execute(monkeypatch):
    calls, fits = [], []
    original, original_fit = helper.run_example, helper.FixedRouter.fit

    def run(*args, **kwargs):
        calls.append((args, kwargs))
        assert not args and not kwargs
        return original()

    def fit(self, frame):
        fits.append(len(frame))
        return original_fit(self, frame)

    monkeypatch.setattr(helper, 'run_example', run)
    monkeypatch.setattr(helper.FixedRouter, 'fit', fit)
    # Presentation must not export results to any filesystem path.
    import builtins
    original_open = builtins.open
    def guarded_open(file, mode='r', *args, **kwargs):
        if isinstance(file, (str, Path)):
            path = str(file)
            assert not any(c in mode for c in 'wax+'), path
            assert '/data/' not in path and not path.startswith('data/'), path
        return original_open(file, mode, *args, **kwargs)
    import matplotlib.pyplot  # warm imports before restricting file writes
    monkeypatch.setattr(builtins, 'open', guarded_open)
    ns = {'__name__': '__main__'}
    for cell in nbformat.read(NOTEBOOK, as_version=4).cells:
        if cell.cell_type == 'code':
            exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    assert calls == [((), {})]
    assert len(fits) == 20
    return ns, fits


def test_delegation_and_no_reimplemented_logic():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    code = '\n'.join(c.source for c in nb.cells if c.cell_type == 'code')
    assert code.count('run_example(') == 1
    for forbidden in ('.fit(', '.sample(', 'LogisticRegression(', 'run_train_size_ablation(',
                      'roc_auc_score(', 'read_csv(', 'read_parquet(', 'output_dir', 'to_csv('):
        assert forbidden not in code
    assert 'not_reviewed' in code
    assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and
                   n.func.id in ('open', 'eval', 'exec') for n in ast.walk(ast.parse(code)))


def test_parity_membership_filters_and_figure(monkeypatch):
    expected = helper.run_example()
    ns, fits = execute(monkeypatch)
    assert ns['report'] == expected
    for key in ('metrics', 'summary', 'manifests', 'predictions'):
        pd.testing.assert_frame_equal(ns[key], pd.DataFrame(expected[key]))
    assert ns['counts'].n_train_rows.tolist() == [16, 40, 80, 160] * 5
    assert ns['counts'].n_train_groups.tolist() == [2, 5, 10, 20] * 5
    assert ns['counts'].classifier_random_state.eq(42).all()
    assert ns['summary'].n_defined.eq(5).all()
    assert ns['membership'].review_status.eq('not_reviewed').all()
    for manifest in expected['manifests']:
        view = ns['manifest_view'](manifest['sampling_seed'], manifest['fraction'])
        assert view[['id', 'group_id']].to_dict('records') == manifest['members']
        assert view.id.map(type).eq(str).all()
        assert view.group_id.map(type).eq(str).all()
        assert view.membership.eq('train').all()
        assert view.evaluation_input_sha256.eq(expected['evaluation_input_sha256']).all()
    assert ns['manifest_view'](-1, -1).empty
    assert list(ns['manifest_view'](-1).columns) == list(ns['membership'].columns)
    assert len(fits) == 20  # all filtering above uses cached results
    assert ns['image_buffer'].getvalue().startswith(b'\x89PNG\r\n\x1a\n')
    for ax in ns['axes']:
        assert len(ax.lines) == 6 and len(ax.collections) == 1
        assert '%' in ax.get_xlabel() and ('dimensionless' in ax.get_ylabel() or 'illustrative cost' in ax.get_ylabel())
        assert 'eval n=48' in ax.get_title() and ax.get_ylim()[0] == 0
        assert len(ax.get_legend().texts) == 7
    assert ns['metadata']['fixture_sha256'] == expected['fixture_sha256']


def test_undefined_is_not_zero_filled(monkeypatch):
    train, evaluation = helper.build_fixture()
    evaluation['correct_pro'] = True
    evaluation['cost_pro'] = None
    monkeypatch.setattr(helper, 'build_fixture', lambda seed: (train, evaluation))
    ns, _ = execute(monkeypatch)
    assert ns['metrics'][['pro_auc', 'apgr']].isna().all().all()
    subset = ns['summary'].loc[ns['summary'].metric.isin(['pro_auc', 'apgr'])]
    assert subset.n_defined.eq(0).all()
    assert subset[['median', 'min', 'max']].isna().all().all()


def test_saved_clean_kernel_outputs():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
    outputs = [o for c in cells for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    pngs = [o.data['image/png'] for o in outputs if 'image/png' in o.get('data', {})]
    assert len(pngs) == 1
    assert base64.b64decode(pngs[0]).startswith(b'\x89PNG\r\n\x1a\n')
    observed = [o.data['application/json'] for o in outputs if 'application/json' in o.get('data', {})][-1]
    expected = helper.run_example()
    assert observed['metrics'] == expected['metrics']
    assert observed['summary'] == expected['summary']
    assert observed['metadata']['fixture_sha256'] == expected['fixture_sha256']
    assert observed['metadata']['review_status'] == 'not_reviewed'
    assert observed['n_manifests'] == 20 and observed['n_predictions'] == 960
