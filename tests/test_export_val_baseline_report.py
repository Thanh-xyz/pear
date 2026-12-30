import hashlib
import json

import pandas as pd
import pytest

from scripts import export_val_baseline_report as report


@pytest.fixture
def audit(tmp_path):
    root = tmp_path / 'audit'
    for folder, names in [(report.COVERAGE, ['coverage_by_source.csv', 'label_distribution.csv']),
                          (report.BOUNDS, ['baseline_bounds.csv'])]:
        (root / folder).mkdir(parents=True)
        for name in names + ['manifest.json']:
            source = report.ROOT / report.AUDIT / folder / name
            (root / folder / name).write_bytes(source.read_bytes())
    return root


def test_bad_hash(audit, tmp_path):
    path = audit / report.COVERAGE / 'coverage_by_source.csv'
    path.write_bytes(path.read_bytes() + b'\n')
    with pytest.raises(ValueError, match='SHA-256'):
        report.export(tmp_path / 'out', audit)
    assert not (tmp_path / 'out').exists()


def test_missing_table(audit, tmp_path):
    (audit / report.COVERAGE / 'label_distribution.csv').unlink()
    with pytest.raises(FileNotFoundError):
        report.export(tmp_path / 'out', audit)
    assert not (tmp_path / 'out').exists()


@pytest.mark.parametrize('index,column', [(0, 'ids'), (1, 'assigned_denominator'), (2, 'panel_n')])
def test_bad_denominator(audit, index, column):
    tables = [pd.read_csv(audit / report.COVERAGE / 'coverage_by_source.csv'),
              pd.read_csv(audit / report.COVERAGE / 'label_distribution.csv'),
              pd.read_csv(audit / report.BOUNDS / 'baseline_bounds.csv')]
    tables[index].loc[0, column] += 1
    with pytest.raises(ValueError, match='denominator'):
        report.validate(*tables)


def test_nulls(audit, tmp_path):
    out = tmp_path / 'out'
    manifest = report.export(out, audit)
    frame = pd.read_csv(out / 'baseline_bounds.csv')
    assert frame.panel_accuracy.isna().tolist() == [False, True, True]
    assert frame.panel_accuracy_reason.tolist()[1:] == ['unobserved_counterfactuals'] * 2
    assert frame.observed_accuracy.notna().all()
    for col, info in manifest['unavailable'].items():
        assert frame[col].isna().all() and info['value'] is None and info['reason']


def test_real_export(tmp_path):
    out = tmp_path / 'results'
    manifest = report.export(out)
    assert json.loads((out / 'manifest.json').read_bytes()) == report.export(out)
    assert len(manifest['inputs_sha256']) == 5
    assert manifest['val_n'] == 493 and manifest['assigned_val'] == 475
    assert {k: v['rows'] for k, v in manifest['outputs'].items()} == {
        'coverage_by_source.csv': 5, 'label_distribution.csv': 20, 'baseline_bounds.csv': 3}
    for name, meta in manifest['outputs'].items():
        path = out / name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == meta['sha256']
        frame = pd.read_csv(path, float_precision='round_trip')
        assert list(frame) == list(meta['schema'])
        assert frame.split.eq('val').all() and frame.excluded_val.eq(18).all()
        folder = report.BOUNDS if name == 'baseline_bounds.csv' else report.COVERAGE
        original = pd.read_csv(report.ROOT / report.AUDIT / folder / name,
                               float_precision='round_trip')
        pd.testing.assert_frame_equal(frame.drop(columns=['split', 'excluded_val']), original,
                                      check_exact=True)
