import hashlib
import json

import pandas as pd
import pytest

from scripts import export_val_ablation_report as report


def write(root, name, payload):
    path = root / report.AUDITS / report.INPUTS[name]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload)
    return path


def read(root, name):
    return pd.read_csv(root / report.OUTPUT / f'{name}.csv', dtype=str, keep_default_na=False)


def test_pending_and_isolation(tmp_path):
    other = tmp_path / 'report/results/val-coverage/ablation_loso.csv'
    other.parent.mkdir(parents=True)
    other.write_text('unchanged')
    write(tmp_path, 'ablation_features', '')
    manifest = report.export_val_ablation(tmp_path)
    assert sum(t['pending'] for t in manifest['tables'].values()) == 34
    assert set(read(tmp_path, 'ablation_features').export_reason) == {'empty_input'}
    assert set(read(tmp_path, 'ablation_loso').export_reason) == {'missing_input'}
    assert manifest['inputs']['ablation_loso']['sha256'] is None
    assert other.read_text() == 'unchanged'
    dest = tmp_path / report.OUTPUT / 'ablation_loso.csv'
    dest.unlink()
    dest.symlink_to(other)
    with pytest.raises(ValueError):
        report.export_val_ablation(tmp_path)
    assert other.read_text() == 'unchanged'


def test_partial_exact_null_and_projection(tmp_path):
    raw = '''{"target":"correct_local","seed":42,"bins":10,"n_splits":5,
    "panels":{"assigned_val":{"n":475},"excluded_val":{"n":18}},"question":"PRIVATE",
    "metrics":{"raw":{"ece":0.0000000000000000123400,"brier":null,"auc":0.57,
    "n":475,"n_val":493,"coverage":0.9634888438133874,"assigned_coverage":1.0}}}'''
    path = write(tmp_path, 'calibration', raw)
    manifest = report.export_val_ablation(tmp_path)
    frame = read(tmp_path, 'calibration')
    assert frame.method.tolist() == list(report.METHODS)
    assert frame.export_reason.tolist() == ['', 'missing_configuration', 'missing_configuration']
    assert frame.ece[0] == '0.0000000000000000123400' and frame.brier[0] == ''
    assert frame.input_sha256[0] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert manifest['tables']['calibration']['pending'] == 2
    assert all('PRIVATE' not in p.read_text() for p in (tmp_path / report.OUTPUT).iterdir())
    for bad in [raw.replace('"ece"', '"gold"'), raw.replace('475', '474'),
                raw.replace('"seed"', '"split":"test","seed"')]:
        path.write_text(bad)
        with pytest.raises(ValueError):
            report.export_val_ablation(tmp_path)
        assert frame.equals(read(tmp_path, 'calibration'))


@pytest.mark.parametrize('csv', ['fraction,mean_auc_local,ci_low,ci_high,id\n',
                                 'fraction,mean_auc_local,ci_low,ci_high\n0.1,0.5,0,1\n0.1,0.6,0,1\n'])
def test_drift_rejected_before_writing(tmp_path, csv):
    write(tmp_path, 'ablation_train_size', csv)
    with pytest.raises(ValueError):
        report.export_val_ablation(tmp_path)
    assert not (tmp_path / report.OUTPUT).exists()


def test_curve_without_audit_is_not_val_evidence(tmp_path):
    write(tmp_path, 'ablation_train_size', 'fraction,mean_auc_local,ci_low,ci_high\n0.1,0.5,0,1\n')
    report.export_val_ablation(tmp_path)
    curve = read(tmp_path, 'ablation_train_size')
    assert set(curve.export_reason) == {'missing_or_empty_audit'}
    assert set(curve.mean_auc_local) == {''}


def test_real_artifacts(tmp_path):
    for name, relative in report.INPUTS.items():
        source = report.ROOT / report.AUDITS / relative
        if not source.exists():
            pytest.skip('Local AP9404–AP9407 aggregates unavailable')
        write(tmp_path, name, source.read_text())
    manifest = report.export_val_ablation(tmp_path)
    assert manifest == report.export_val_ablation(tmp_path)
    output = tmp_path / report.OUTPUT
    assert json.loads((output / 'manifest.json').read_bytes()) == manifest
    for name, info in manifest['tables'].items():
        assert info['pending'] == 0 and info['rows'] == len(read(tmp_path, name))
        assert info['sha256'] == hashlib.sha256((output / info['path']).read_bytes()).hexdigest()
        for key in info['inputs']:
            meta = manifest['inputs'][key]
            assert meta['sha256'] == hashlib.sha256((tmp_path / meta['path']).read_bytes()).hexdigest()
    for name in ('ablation_train_size', 'train_size_by_seed'):
        original = pd.read_csv(tmp_path / report.AUDITS / report.INPUTS[name], dtype=str)
        pd.testing.assert_frame_equal(original, read(tmp_path, name)[original.columns])
    assert set(read(tmp_path, 'ablation_train_size').apgr) == {''}
    assert set(read(tmp_path, 'ablation_features').variant) == set(report.VARIANTS)
    loso = read(tmp_path, 'ablation_loso').set_index('source')
    summary = json.loads((tmp_path / report.AUDITS / report.INPUTS['ablation_loso']).read_bytes())
    for row in summary['sources']:
        for metric in report.METRICS:
            assert loso.loc[row['source'], metric + '.value'] == str(row[metric]['value'])
    missing = summary['sources'].pop()['source']
    first = summary['sources'][0]
    first['loso_auc'].update(value=None, ci95=None, reason='single_class_validation')
    write(tmp_path, 'ablation_loso', json.dumps(summary))
    report.export_val_ablation(tmp_path)
    partial = read(tmp_path, 'ablation_loso').set_index('source')
    assert partial.loc[missing, 'export_reason'] == 'missing_configuration'
    assert partial.loc[first['source'], 'loso_auc.value'] == ''
    assert partial.loc[first['source'], 'loso_auc.reason'] == 'single_class_validation'
    write(tmp_path, 'ablation_train_size', 'fraction,mean_auc_local,ci_low,ci_high\n')
    with pytest.raises(ValueError, match='hash'):
        report.export_val_ablation(tmp_path)
