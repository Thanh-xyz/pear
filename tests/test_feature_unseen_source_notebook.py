"""AP266: cached notebook UI parity with the AP238 oracle, offline only."""
from copy import deepcopy
import json
from pathlib import Path
import socket

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/92_feature_unseen_source_offline.ipynb'


@pytest.fixture(scope='module')
def namespace():
    from unittest.mock import patch
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import examples.feature_unseen_source_offline as helper
    calls = []
    original = helper.run_example

    def spy(*args, **kwargs):
        calls.append(kwargs)
        return original(*args, **kwargs)

    def forbidden(*args, **kwargs):
        raise AssertionError('AP266 forbids network')

    ns = {}
    with patch.object(helper, 'run_example', spy), \
         patch.object(socket.socket, 'connect', forbidden), \
         patch.object(socket, 'create_connection', forbidden), \
         patch.object(socket, 'getaddrinfo', forbidden):
        for cell in json.loads(NOTEBOOK.read_text())['cells']:
            if cell['cell_type'] == 'code':
                exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
    ns['_calls'] = calls
    plt.close('all')
    return ns


def test_scope_provenance_and_cache(namespace):
    ns = namespace
    from examples.feature_unseen_source_offline import digest
    assert ns['fixture_sha256'] == digest(ns['run']['fixture'])
    assert ns['SEED'] == 238
    assert len(ns['_calls']) == 1
    assert len(ns['cached']) == 12
    assert len(ns['paired']) == 72
    assert ns['source_vocabulary'].source.to_list() == ['known-0', 'known-1']
    assert set(ns['paired'].review_status) == {'not_reviewed'}
    assert set(ns['cached'].review_status) == {'not_reviewed'}
    for row in ns['scope'].itertuples():
        assert row.fit_calls == 1
        assert len(row.fit_ids) == 12 and len(row.eval_ids) == 6
        assert set(row.fit_ids).isdisjoint(row.eval_ids)
    assert ns['report']['inputs_unchanged'] is True


@pytest.mark.parametrize('condition', ['unseen_renamed', 'unseen_permuted'])
def test_oracle_feature_prediction_invariance(namespace, condition):
    ns = namespace
    baseline = ns['run']['results']['unseen_baseline']
    changed = ns['run']['results'][condition]
    for name, variant in baseline.variants.items():
        other = changed.variants[name]
        np.testing.assert_array_equal(variant.train_features, other.train_features)
        np.testing.assert_array_equal(variant.eval_features, other.eval_features)
        np.testing.assert_array_equal(variant.head.predict(variant.eval_features),
                                      other.head.predict(other.eval_features))
    rows = ns['filter_cached'](ns['cached'], condition=condition)
    assert rows.same_fitted_head.all() and rows.same_train_features.all()
    assert rows.same_eval_features.all() and rows.changed_predictions.eq(0).all()
    assert rows.n_known.eq(0).all() and rows.n_unseen.eq(6).all()


def test_known_control_only_changes_source_features(namespace):
    ns = namespace
    blocks = ns['source_blocks']
    unknown = blocks[blocks.condition != 'known_control']
    assert not unknown[['source:known-0', 'source:known-1']].to_numpy().any()
    control = blocks[blocks.condition == 'known_control']
    expected = np.zeros((6, 2))
    expected[0, 1] = 1
    np.testing.assert_array_equal(control[['source:known-0', 'source:known-1']], expected)
    rows = ns['filter_cached'](ns['cached'], condition='known_control')
    assert rows.n_known.eq(1).all() and rows.n_unseen.eq(5).all()
    assert rows.set_index('variant').same_eval_features.to_dict() == {
        'embedding_only': True, 'embedding_manual': True, 'embedding_manual_source': False}
    # A changed feature need not cross the fitted decision boundary.
    assert rows.changed_predictions.between(0, 6).all()


@pytest.mark.parametrize('filters,n', [({}, 72), ({'condition': 'unseen_renamed'}, 18),
    ({'variant': 'embedding_only'}, 24), ({'id': 'eval-0'}, 12),
    ({'condition': 'known_control', 'variant': 'embedding_manual_source', 'id': 'eval-0'}, 1),
    ({'condition': 'absent'}, 0), ({'condition': ''}, 0)])
def test_filters_cached_and_nonmutating(namespace, filters, n):
    ns = namespace
    fixture = deepcopy(ns['run']['fixture'])
    conditions = {k: v.copy(deep=True) for k, v in ns['run']['conditions'].items()}
    before = ns['paired'].copy(deep=True)
    cached = ns['cached'].copy(deep=True)
    selected = ns['filter_cached'](ns['paired'], **filters)
    assert len(selected) == n
    selected['review_status'] = 'edited-view-only'
    pd.testing.assert_frame_equal(ns['paired'], before)
    pd.testing.assert_frame_equal(ns['cached'], cached)
    assert ns['run']['fixture'] == fixture
    for key, frame in conditions.items():
        pd.testing.assert_frame_equal(ns['run']['conditions'][key], frame)
    assert len(ns['_calls']) == 1


def test_saved_clean_outputs_and_chart_contract():
    nb = json.loads(NOTEBOOK.read_text())
    cells = [c for c in nb['cells'] if c['cell_type'] == 'code']
    assert all(isinstance(c['execution_count'], int) for c in cells)
    outputs = [o for c in cells for o in c['outputs']]
    assert not any(o['output_type'] == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    assert any('text/html' in o.get('data', {}) for o in outputs)
    text = json.dumps(outputs)
    assert 'fixture_sha256' in text and 'not_reviewed' in text
    source = '\n'.join(''.join(c['source']) for c in cells)
    assert 'set_ylim(0,' in source and 'ax.legend(' in source
    assert 'denominator=6' in source and 'set_xlabel' in source
