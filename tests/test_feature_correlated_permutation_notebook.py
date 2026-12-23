"""AP443: execute notebook definitions; verify real train-only fit and invariants."""
from pathlib import Path
import pickle
import socket

import nbformat
import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression

NOTEBOOK = Path(__file__).resolve().parents[1] / 'notebooks/feature_correlated_permutation_offline.ipynb'


@pytest.fixture
def ns(tmp_path, monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError('AP443 must stay offline')
    monkeypatch.setattr(socket.socket, 'connect', deny)
    monkeypatch.setattr(socket, 'create_connection', deny)
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    scope = {'ARTIFACT_ROOT': tmp_path}
    for index in (1, 2):
        exec(compile(notebook.cells[index].source, str(NOTEBOOK), 'exec'), scope)
    # The witness function shares a cell with display/assertions; load definitions only.
    import ast
    tree = ast.parse(notebook.cells[6].source)
    definitions = ast.Module(body=[node for node in tree.body if isinstance(node, ast.FunctionDef)], type_ignores=[])
    exec(compile(definitions, str(NOTEBOOK), 'exec'), scope)
    return scope


def test_train_only_real_fit_and_disjoint_groups(ns, monkeypatch):
    train, evaluation = ns['make_fixture']()
    original = LogisticRegression.fit
    calls = []
    def recording(head, X, y, *args, **kwargs):
        calls.append((X.copy(), y.copy()))
        return original(head, X, y, *args, **kwargs)
    monkeypatch.setattr(LogisticRegression, 'fit', recording)
    head = ns['fit_train'](train)
    ns['permutation_scores'](head, evaluation)
    assert len(calls) == 1
    pd.testing.assert_frame_equal(calls[0][0], train.loc[:, ns['FEATURES']])
    pd.testing.assert_series_equal(calls[0][1], train.target)
    assert len(train) == 1200 and len(evaluation) == 800
    assert train.group_id.nunique() == 600 and evaluation.group_id.nunique() == 400
    for col in ('id', 'group_id'):
        assert set(train[col]).isdisjoint(evaluation[col])
    assert head.n_iter_.max() < head.max_iter
    assert train.review_status.eq('not_reviewed').all()


def test_joint_permutation_preserves_relations_and_untouched_columns(ns):
    _, evaluation = ns['make_fixture']()
    evaluation.index = np.arange(len(evaluation))[::-1] + 99
    original = evaluation.copy(deep=True)
    order = np.random.default_rng(104).permutation(len(evaluation))
    changed = ns['permute_columns'](evaluation, ns['REDUNDANT'], seed=104)
    np.testing.assert_array_equal(changed.loc[:, ns['REDUNDANT']], evaluation.loc[:, ns['REDUNDANT']].iloc[order])
    assert not changed.x_copy_0.equals(evaluation.x_copy_0)
    for name in ns['REDUNDANT']:
        np.testing.assert_array_equal(changed[name], changed.x_copy_0)
    other = [c for c in evaluation if c not in ns['REDUNDANT']]
    pd.testing.assert_frame_equal(changed[other], evaluation[other])
    pd.testing.assert_frame_equal(evaluation, original)
    single = ns['permute_columns'](evaluation, ['x_copy_0'], seed=104)
    assert not single.x_copy_0.equals(single.x_copy_1)


def test_reproducible_metrics_nonmutation_and_controls(ns):
    train, evaluation = ns['make_fixture']()
    copies = train.copy(deep=True), evaluation.copy(deep=True)
    head = ns['fit_train'](train)
    serialized = pickle.dumps(head)
    scores = ns['permutation_scores'](head, evaluation)
    train2, eval2 = ns['make_fixture']()
    pd.testing.assert_frame_equal(scores, ns['permutation_scores'](ns['fit_train'](train2), eval2))
    pd.testing.assert_frame_equal(train, copies[0])
    pd.testing.assert_frame_equal(evaluation, copies[1])
    assert pickle.dumps(head) == serialized
    assert len(scores) == 40 * 9 and scores.n_eval.eq(800).all()
    means = scores.groupby('intervention').delta_accuracy_pp.mean()
    assert means['redundant_group'] > means[list(ns['REDUNDANT'])].max() + 20
    assert means['independent_z'] > 5
    assert abs(means['noise']) < 2
    assert scores.groupby('intervention').delta_accuracy_pp.std()['redundant_group'] > 0
    baseline = ns['accuracy'](head, evaluation)
    np.testing.assert_allclose(scores.delta_accuracy_pp, 100*(baseline-scores.accuracy), atol=0, rtol=0)


def test_eval_target_negative_control_and_train_target_positive_control(ns):
    train, evaluation = ns['make_fixture']()
    head = ns['fit_train'](train)
    before = pickle.dumps(head)
    original = ns['permutation_scores'](head, evaluation)
    evaluation['target'] = evaluation.target.map({'positive':'negative', 'negative':'positive'})
    changed = ns['permutation_scores'](head, evaluation)
    assert pickle.dumps(head) == before
    np.testing.assert_allclose(original.accuracy + changed.accuracy, 1)
    np.testing.assert_allclose(original.delta_accuracy_pp, -changed.delta_accuracy_pp, atol=1e-12)
    assert pickle.dumps(ns['fit_train'](train)) == before
    train['target'] = train.target.map({'positive':'negative', 'negative':'positive'})
    assert not np.array_equal(ns['fit_train'](train).coef_, head.coef_)


def test_deterministic_witness_all_individuals_underestimate_group(ns):
    train, _ = ns['make_fixture']()
    head = ns['fit_train'](train)
    before = pickle.dumps(head)
    witness = ns['deterministic_witness'](head).set_index('intervention')
    assert witness.loc[list(ns['REDUNDANT']), 'delta_accuracy_pp'].eq(0).all()
    assert witness.loc['redundant_group', 'delta_accuracy_pp'] == 100
    assert witness.n_eval.eq(16).all()
    assert pickle.dumps(head) == before


@pytest.mark.parametrize('columns,order', [(['target'], None), (['x_copy_0','x_copy_0'], None), (['noise'], [0,0])])
def test_invalid_interventions_rejected(ns, columns, order):
    _, evaluation = ns['make_fixture']()
    with pytest.raises(ValueError):
        ns['permute_columns'](evaluation, columns, order=order)


def test_saved_clean_run_outputs_and_interpretation():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    code = [c for c in notebook.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in code)
    assert not any(o.output_type == 'error' for c in code for o in c.outputs)
    assert sum('image/png' in o.get('data', {}) for c in code for o in c.outputs) == 1
    text = '\n'.join(c.source for c in notebook.cells if c.cell_type == 'markdown')
    for phrase in ('không phải bằng chứng nhân quả', 'không phải feature ablation test thật', 'not_reviewed'):
        assert phrase in text
