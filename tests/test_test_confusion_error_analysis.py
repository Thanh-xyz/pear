"""Synthetic-only tests; never open the real held-out files or call APIs."""
import pandas as pd
import pytest

from scripts import test_confusion_error_analysis as analysis


def panel(rows):
    return pd.DataFrame(rows)


def row(identifier, label, source='fixture'):
    # Simulate cascade observation: only tiers through first correct/all-wrong exist.
    return {'id': identifier, 'source': source,
            'correct_local': False if label else True,
            'correct_flash': None if label == 0 else (label == 1),
            'correct_pro': None if label in (0, 1) else (label == 2)}


def preds(**overrides):
    return {name: overrides.get(name, [0, 1, 2, 0, 0]) for name in analysis.ROUTERS}


def test_confusion_unknown_under_over_and_id_only():
    p = panel([row('a', 0), row('b', 1), row('c', 2),
               {'id': 'all-wrong', 'source': 'fixture', 'correct_local': False,
                'correct_flash': False, 'correct_pro': False},
               {'id': 'd', 'source': 'fixture', 'correct_local': False,
                'correct_flash': None, 'correct_pro': None}])
    got = analysis.analyze(p, preds(R1_tree=[2, 0, 0, 1, 1]))
    matrix = got['confusion_matrix.csv'].query("router == 'R1_tree'").set_index('predicted_tier')
    assert tuple(matrix.loc['pro', ['label_0', 'label_3', 'unknown_skipped']]) == (1, 0, 0)
    assert matrix.loc['flash', 'label_3'] == 1
    summary = got['route_counts_bounds.csv'].set_index('router').loc['R1_tree']
    assert (summary.under_route_n, summary.over_route_n, summary.unknown_skipped_n) == (3, 1, 1)
    assert (summary.under_route_lower, summary.under_route_upper) == (3, 4)
    assert set(got['under_route_ids.csv'].columns) == {'router', 'id', 'source', 'predicted_tier', 'observed_label_tier'}


def test_rejects_bad_prediction_and_wrong_router_set():
    p = panel([row('a', 0)])
    bad = {name: [3] for name in analysis.ROUTERS}
    with pytest.raises(ValueError):
        analysis.analyze(p, bad)
    with pytest.raises(ValueError):
        analysis.analyze(p, {'R1_tree': [0]})
