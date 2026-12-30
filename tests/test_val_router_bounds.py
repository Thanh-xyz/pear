import json
from hashlib import sha256
from itertools import combinations, product

import pandas as pd
import pytest

from scripts import val_router_bounds as audit
from scripts import val_router_diagnostics as diag


def panel(*labels):
    rows = []
    for i, label in enumerate(labels):
        skipped = list(diag.TIERS[label + 1:])
        rows.append(dict(id=str(i), split='val', status='assigned', label=label, skipped=skipped,
                         reason='', provenance={}, response_sha256={},
                         slot_status={t: 'skipped_cascade' if t in skipped else 'complete' for t in diag.TIERS},
                         **{f'correct_{t}': None if t in skipped else j == label
                            for j, t in enumerate(diag.TIERS)}))
    return pd.DataFrame(rows)


@pytest.mark.parametrize('a,b,limits,shared', [
    (1, 1, (0, 0), 1), (1, 2, (-1, 1), 0), (0, 2, (0, 1), 0), (2, 0, (-1, 0), 0),
])
def test_skipped_outcomes(a, b, limits, shared):
    routers, pairs = audit.bounds(panel(0), {'A': [a], 'B': [b]})
    row = pairs.iloc[0]
    assert (row.delta_lower_bound, row.delta_upper_bound) == limits
    assert row.same_tier_skipped_n == shared
    for r in routers.itertuples():
        assert (r.lower_bound, r.upper_bound) == (1 - r.skipped_n, 1)


def test_fully_observed_exact_including_all_wrong():
    routers, pairs = audit.bounds(panel(1, 2, 3), {'A': [1, 2, 0], 'B': [0, 2, 1]})
    assert routers.lower_bound.tolist() == routers.upper_bound.tolist() == [2/3, 1/3]
    assert pairs.iloc[0].delta_lower_bound == pairs.iloc[0].delta_upper_bound == 1/3


def test_reverse_and_enumerate_all_joint_completions():
    frame = panel(0, 0, 1, 1, 2, 3)
    a, b = [1, 1, 2, 0, 2, 0], [1, 2, 1, 2, 0, 2]
    _, pairs = audit.bounds(frame, {'A': a, 'B': b})
    _, reverse = audit.bounds(frame, {'B': b, 'A': a})
    row, rev = pairs.iloc[0], reverse.iloc[0]
    assert (row.delta_lower_bound, row.delta_upper_bound) == (-rev.delta_upper_bound, -rev.delta_lower_bound)
    outcomes = {(i, j): frame.at[i, f'correct_{tier}'] for i in frame.index
                for j, tier in enumerate(diag.TIERS)}
    unknown = [key for key, value in outcomes.items() if value is None]
    deltas = []
    for bits in product((0, 1), repeat=len(unknown)):
        outcomes.update(zip(unknown, bits))
        deltas.append(sum(int(outcomes[i, a[i]]) - int(outcomes[i, b[i]]) for i in frame.index))
    assert (row.delta_lower_count, row.delta_upper_count) == (min(deltas), max(deltas))
    assert (row.delta_lower_bound, row.delta_upper_bound) == (min(deltas)/6, max(deltas)/6)


def test_invalid_panel_and_choices():
    for invalid in (panel(0, 1).assign(id='same'), panel(0).assign(split='test'),
                    panel(0).assign(status='incomplete'), panel(0).assign(correct_flash=False)):
        with pytest.raises(ValueError):
            audit.bounds(invalid, {'A': [1] * len(invalid)})
    for invalid in ([], [True], [3]):
        with pytest.raises(ValueError):
            audit.bounds(panel(0), {'A': invalid})


@pytest.mark.parametrize('column', audit.COUNTS)
def test_count_drift_rejected(column):
    expected = pd.DataFrame([dict(router=name, **dict.fromkeys(audit.COUNTS, 1)) for name in diag.ROUTERS])
    actual = expected.copy()
    actual.loc[2, column] += 1
    with pytest.raises(ValueError, match='counts differ'):
        audit.check_counts(actual, expected)


@pytest.mark.skipif(not all(p.exists() for p in (diag.EXPORT, diag.PLAN, diag.DATASET, diag.TRAIN,
                                                diag.BGE, diag.OUTPUT)), reason='Pinned offline assets absent')
def test_real_snapshot(tmp_path):
    out = tmp_path / 'bounds'
    audit.run(out)
    manifest = json.loads((out / 'manifest.json').read_text())
    assert (manifest['train_assigned'], manifest['val_assigned'], manifest['val_excluded'],
            manifest['test_evaluated']) == (724, 475, 18, 0)
    assert manifest['selection_or_lock'] is False and manifest['diagnostic_threshold'] == .5
    assert set(manifest['output_sha256']) == {'router_bounds.csv', 'pairwise_bounds.csv'}
    assert audit.REFERENCE_SHA in manifest['input_sha256'].values()
    for root, kind in ((out, 'output_sha256'), (diag.ROOT, 'input_sha256')):
        for path, digest in manifest[kind].items():
            assert sha256((root / path).read_bytes()).hexdigest() == digest
    routers = pd.read_csv(out / 'router_bounds.csv').set_index('router')
    reference = pd.read_csv(diag.OUTPUT / 'routers.csv').set_index('router')
    pd.testing.assert_frame_equal(routers[audit.COUNTS], reference[audit.COUNTS])
    for row in routers.itertuples():
        assert row.lower_bound == pytest.approx(row.observed_correct / 475)
        assert row.upper_bound == pytest.approx((row.observed_correct + row.skipped_n) / 475)
    pairs = pd.read_csv(out / 'pairwise_bounds.csv')
    assert list(zip(pairs.router_a, pairs.router_b)) == list(combinations(diag.ROUTERS, 2))
    assert len(pairs) == manifest['unordered_pairs'] == 10
    assert pairs.same_tier_skipped_n.max() > 0
    for row in pairs.itertuples():
        a, b = routers.loc[row.router_a], routers.loc[row.router_b]
        assert 0 <= row.same_tier_skipped_n <= row.same_tier_n <= row.assigned_n == 475
        adjustment = row.same_tier_skipped_n / 475
        assert row.delta_lower_bound == pytest.approx(a.lower_bound - b.upper_bound + adjustment)
        assert row.delta_upper_bound == pytest.approx(a.upper_bound - b.lower_bound - adjustment)
