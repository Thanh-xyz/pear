import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

from scripts import export_val_tier_report as report


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'data/processed/audits/2026-12-26/val-tier-ablation'
PACKAGE = ROOT / 'report/results/val-tier-20261226'


def test_real_package_and_repeat(tmp_path):
    manifest = report.export(tmp_path)
    assert report.export(tmp_path) == manifest
    assert json.loads((tmp_path / 'manifest.json').read_bytes()) == manifest
    assert manifest['val_assigned'] == 475 and manifest['val_excluded_total'] == 18
    assert manifest['cost_usd'] is manifest['cost_savings_rate'] is None
    assert len(manifest['routers']) == 5
    names = {'policies.csv', 'paired.csv', 'manifest.json'}
    for folder in (tmp_path, PACKAGE):
        assert {p.name for p in folder.iterdir()} == names
    for name in names:
        raw = (tmp_path / name).read_bytes()
        assert raw == (PACKAGE / name).read_bytes()
        original = (SOURCE / name).read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        assert manifest['inputs_sha256'][str((SOURCE / name).relative_to(ROOT))] == digest
        if name != 'manifest.json':
            assert raw == original
            assert manifest['outputs'][name]['sha256'] == digest
            assert manifest['outputs'][name]['rows'] == (10 if name == 'policies.csv' else 5)


@pytest.mark.parametrize('bad', ['manifest.json', 'policies.csv', 'paired.csv'])
def test_bad_hash(tmp_path, bad):
    for name in ('manifest.json', 'policies.csv', 'paired.csv'):
        (tmp_path / name).write_bytes((SOURCE / name).read_bytes() + (b' ' if name == bad else b''))
    with pytest.raises(ValueError, match='SHA-256'):
        report.export(tmp_path / 'out', tmp_path)
    assert not (tmp_path / 'out').exists()


@pytest.mark.parametrize('table,column,value', [
    ('paired', 'router', 'R1_tree'), ('policies', 'router', 'R1_tree'),
    ('paired', 'router', 'missing'), ('policies', 'policy', 'other'),
    ('policies', 'policy', 'local_to_flash'), ('policies', 'assigned_n', '474'),
    ('paired', 'assigned_n', '493'), ('paired', 'val_excluded_total', '17'),
    ('policies', 'cost_usd', '0'), ('paired', 'cost_savings_rate', '0'),
    ('paired', 'delta_lower_count', '21'), ('paired', 'delta_upper_bound', '-0.02736842105263158'),
    ('policies', 'lower_bound', '0'), ('paired', 'cloud_calls_avoided', '59'),
    ('policies', 'observed_correct', '221'), ('paired', 'extra', '0'),
    ('paired', None, None), ('policies', None, None),
])
def test_invalid_tables(table, column, value):
    meta = json.loads((SOURCE / 'manifest.json').read_bytes())
    tables = {name: pd.read_csv(SOURCE / name, dtype=str, keep_default_na=False)
              for name in report.SCHEMA}
    frame = tables[table + '.csv']
    if column is None:
        frame.drop(index=frame.index[-1], inplace=True)
    else:
        frame.loc[0, column] = value
    with pytest.raises(ValueError):
        report.validate(tables, meta)
