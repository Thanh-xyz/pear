import csv
import json
from hashlib import sha256

import pandas as pd
import pytest

from scripts import val_baseline_bounds as audit


def _row(identifier, local, flash, pro, *, label=None, skipped=()):
    return dict(id=identifier, split='val', status='assigned', label=label, skipped=list(skipped),
                correct_local=local, correct_flash=flash, correct_pro=pro)


def test_complete_observations_include_label_three_as_three_observed_failures():
    frame = pd.DataFrame([_row('1', False, False, True, label=2),
                          _row('2', False, False, False, label=3)])
    for row, expected in zip(audit.baseline_bounds(frame), [0, 0, .5], strict=True):
        assert row['observed_n'] == 2 and row['unobserved'] == 0
        assert row['observed_wrong'] == 2 - row['observed_correct']
        assert row['observed_accuracy'] == row['panel_accuracy'] == expected
        assert row['lower_bound'] == row['upper_bound'] == expected
        assert row['panel_accuracy_reason'] is None


def test_all_missing_is_unidentified_not_zero_accuracy():
    frame = pd.DataFrame([_row('1', None, pd.NA, None)])
    for row in audit.baseline_bounds(frame):
        assert row['observed_n'] == row['observed_correct'] == row['observed_wrong'] == 0
        assert row['unobserved'] == 1
        assert row['observed_accuracy'] is row['panel_accuracy'] is None
        assert (row['lower_bound'], row['upper_bound']) == (0, 1)
        assert row['panel_accuracy_reason']


def test_skipped_is_not_imputed_from_lower_tier_success():
    frame = pd.DataFrame([_row('1', True, None, pd.NA, label=0, skipped=['flash', 'pro']),
                          _row('2', False, True, None, label=1, skipped=['pro'])])
    _, flash, pro = audit.baseline_bounds(frame)
    assert flash['observed_accuracy'] == 1 and flash['panel_accuracy'] is None
    assert (flash['lower_bound'], flash['upper_bound']) == (.5, 1)
    assert pro['observed_n'] == 0 and pro['unobserved'] == 2
    frame.loc[0, 'correct_flash'] = False
    with pytest.raises(ValueError, match='Skipped'):
        audit.baseline_bounds(frame)


@pytest.mark.parametrize('field, bad_value', [('split', 'test'), ('status', 'unknown_review'),
                                              ('correct_local', 'False')])
def test_reject_invalid_panel_values(field, bad_value):
    row = _row('1', False, False, False)
    row[field] = bad_value
    with pytest.raises(ValueError):
        audit.baseline_bounds(pd.DataFrame([row]))


def test_reject_empty_denominator_and_duplicate_ids():
    with pytest.raises(ValueError, match='Empty'):
        audit.baseline_bounds(pd.DataFrame())
    row = _row('1', False, False, False)
    with pytest.raises(ValueError, match='duplicate'):
        audit.baseline_bounds(pd.DataFrame([row, row]))


@pytest.mark.skipif(not audit.panel.EXPORT.exists(), reason='Local pinned cascade export unavailable')
def test_write_real_snapshot(tmp_path):
    audit.write_audit(tmp_path)
    path = tmp_path / 'baseline_bounds.csv'
    with path.open(encoding='utf-8') as stream:
        rows = list(csv.DictReader(stream))
    expected = [('B0', 'local', 219, 256, 0), ('B1', 'flash', 234, 22, 219),
                ('B2', 'pro', 12, 10, 453)]
    for row, (name, tier, correct, wrong, missing) in zip(rows, expected, strict=True):
        assert (row['baseline'], row['tier'], row['panel_n']) == (name, tier, '475')
        assert [int(row[k]) for k in ('observed_correct', 'observed_wrong', 'unobserved',
                                      'observed_n')] == [correct, wrong, missing, correct + wrong]
        assert float(row['observed_accuracy']) == pytest.approx(correct / (correct + wrong))
        assert float(row['lower_bound']) == pytest.approx(correct / 475)
        assert float(row['upper_bound']) == pytest.approx((correct + missing) / 475)
        if missing:
            assert row['panel_accuracy'] == 'null' and row['panel_accuracy_reason'] != 'null'
        else:
            assert row['lower_bound'] == row['upper_bound'] == row['panel_accuracy']
        assert all(row[key] == 'null' for key in ('apgr', 'cpt', 'cost_usd', 'max_savings'))

    meta = json.loads((tmp_path / 'manifest.json').read_text(encoding='utf-8'))
    assert (meta['assigned_val'], meta['excluded_val'], meta['test_rows_analyzed']) == (475, 18, 0)
    assert meta['excluded_by_status'] == {'unknown_review': 17, 'incomplete': 1}
    assert meta['baseline_bounds.csv_sha256'] == sha256(path.read_bytes()).hexdigest()
    assert audit.panel.EXPORT_SHA256 in meta['sources_sha256'].values()
    assert audit.panel.PLAN_SHA256 in meta['sources_sha256'].values()
    for key in ('apgr', 'cpt', 'cost_usd', 'max_savings'):
        assert meta['unavailable'][key]['value'] is None and meta['unavailable'][key]['reason']
