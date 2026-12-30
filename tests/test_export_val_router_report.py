import hashlib
import json

import pandas as pd
import pytest

from scripts import export_val_router_report as report


def test_real_package_and_repeat(tmp_path):
    manifest = report.export(tmp_path)
    assert report.export(tmp_path) == manifest
    assert json.loads((tmp_path / 'manifest.json').read_bytes()) == manifest
    assert len(manifest['inputs_sha256']) == 8
    assert {p.name for p in tmp_path.iterdir()} == {
        'routers.csv', 'router_bounds.csv', 'pairwise_bounds.csv', 'matrix.csv',
        'error_rates.csv', 'manifest.json'}
    for name, info in manifest['outputs'].items():
        raw = (tmp_path / name).read_bytes()
        assert raw == (report.ROOT / info['source']).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == info['sha256']
    for path in tmp_path.iterdir():
        assert path.read_bytes() == (report.OUTPUT / path.name).read_bytes()


@pytest.mark.parametrize('name', ['manifest.json', 'routers.csv'])
def test_bad_hash(tmp_path, name):
    folder = tmp_path / 'val-router-diagnostics'
    folder.mkdir()
    for item in ('manifest.json', 'routers.csv'):
        raw = (report.ROOT / report.AUDIT / folder.name / item).read_bytes()
        (folder / item).write_bytes(raw + (b' ' if item == name else b''))
    with pytest.raises(ValueError, match='SHA-256'):
        report.export(tmp_path / 'out', tmp_path)
    assert not (tmp_path / 'out').exists()


@pytest.mark.parametrize('case', ['missing', 'swap', 'denominator', 'null', 'source', 'rate', 'pair'])
def test_semantic_checks(case):
    tables = {name: pd.read_csv(report.ROOT / report.AUDIT / folder / name, float_precision='round_trip')
              for folder, (_, _, names) in report.SOURCES.items() for name in names}
    routers = tables['routers.csv'].router.tolist()
    if case == 'missing':
        tables['pairwise_bounds.csv'].drop(index=1, inplace=True)
    elif case == 'swap':
        tables['router_bounds.csv'].loc[:1, 'router'] = routers[1::-1]
    elif case == 'denominator':
        tables['error_rates.csv'].loc[1, 'solvable_denominator'] += 1
    elif case == 'null':
        tables['routers.csv'].loc[1, 'accuracy'] = 0
    elif case == 'source':
        tables['matrix.csv'].loc[3, 'label_1'] += 1
    elif case == 'rate':
        tables['error_rates.csv'].loc[2, 'under_rate'] = 0
    else:
        tables['pairwise_bounds.csv'].loc[0, 'delta_lower_count'] += 1
    with pytest.raises(ValueError):
        report.validate(tables, routers)
