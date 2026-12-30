import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from scripts import val_calibration_by_source as audit


def fixture_frames():
    val = pd.DataFrame(dict(id=['001', '1', '02', '03', '04', '05'],
                            group_id=['a', 'a', 'b', 'c', 'd', 'e'],
                            source='s', split='val', status='assigned',
                            correct_local=[True, False, True, False, True, False]))
    pred = val[['id', 'group_id', 'correct_local']].astype(str)
    for fold, (_, idx) in enumerate(audit.local.cv.grouped_splits(val.group_id.to_numpy(), 5, 42)):
        pred.loc[idx, 'fold'] = str(fold)
    return pred.assign(raw='0', platt='1', isotonic='0.5'), val


@pytest.mark.parametrize('key,value', [('id', 'extra'), ('id', '1'), ('group_id', 'b'),
                                        ('correct_local', 'False'), ('fold', '5'),
                                        ('raw', 'nan'), ('platt', 'inf'), ('isotonic', '1.01'),
                                        ('raw', '-0.001')])
def test_bad_prediction(key, value):
    pred, val = fixture_frames()
    pred.loc[0, key] = value
    with pytest.raises(ValueError):
        audit.join_predictions(pred, val)


def test_group_fold_and_panel_guards():
    pred, val = fixture_frames()
    pred.loc[0, 'fold'] = pred.loc[2, 'fold']
    with pytest.raises(ValueError, match='fold'):
        audit.join_predictions(pred, val)
    pred, val = fixture_frames()
    pred.loc[[2, 3], 'fold'] = pred.loc[[3, 2], 'fold'].to_numpy()
    with pytest.raises(ValueError, match='fold'):
        audit.join_predictions(pred, val)
    for key, value in [('status', 'incomplete'), ('split', 'test')]:
        with pytest.raises(ValueError, match='assigned val'):
            audit.join_predictions(pred, val.assign(**{key: value}))


def test_endpoints_join_by_string_id_and_pooled_ece():
    pred, val = fixture_frames()
    val['source'] = np.where(val.correct_local, 'a', 'b')
    data = audit.join_predictions(pred.iloc[::-1], val)
    assert set(data.id) == set(val.id)
    ref = pd.DataFrame(dict(method=audit.METHODS, n=6, brier=[.5, .5, .25], ece=[.5, .5, 0]))
    scores, _ = audit.tables(data, ref, repeats=20)
    iso = scores[scores.method == 'isotonic'].set_index('source')
    assert iso.ece.to_dict() == {'a': .5, 'b': .5, 'TOTAL': 0.}
    with pytest.raises(ValueError, match='Pooled'):
        audit.tables(data, ref.assign(ece=0), repeats=20)


def test_group_repeats_paired_row_weighted_and_seeded():
    pred, val = fixture_frames()
    data = audit.join_predictions(pred, val)
    results = audit.paired_brier(data, seed=23, repeats=73)
    assert results == audit.paired_brier(data, seed=23, repeats=73)
    groups = [g for _, g in data.groupby('group_id')]
    draws = np.random.default_rng(23).integers(5, size=(73, 5))
    for result in results:
        def diff(f):
            y = f.correct_local.astype(float)
            return ((f[result['method']] - y)**2 - (f.raw - y)**2).mean()
        samples = [diff(pd.concat([groups[i] for i in d])) for d in draws]
        assert result['delta_brier'] == pytest.approx(diff(data))
        assert [result['ci_low'], result['ci_high']] == pytest.approx(np.percentile(samples, [2.5, 97.5]))
        assert result['valid_repeats'] == 73
    for row in audit.paired_brier(groups[0]):
        assert row['ci_low'] is row['ci_high'] is None
        assert row['valid_repeats'] == 0 and row['reason'] == 'fewer_than_two_groups'


def test_real_artifacts(tmp_path):
    audit.run(tmp_path, repeats=100)
    manifest = json.loads((tmp_path / 'manifest.json').read_text())
    for base, mapping in [(audit.ROOT, 'input_sha256'), (tmp_path, 'output_sha256')]:
        for name, digest in manifest[mapping].items():
            assert hashlib.sha256((base / name).read_bytes()).hexdigest() == digest
    scores = pd.read_csv(tmp_path / 'metrics_by_source.csv')
    assert len(scores) == 15
    raw = scores[scores.method == 'raw'].set_index('source')
    assert raw.n.to_dict() == dict(math_vi=131, vigsm8k=165, vimathqa=148, vnhsge=31, TOTAL=475)
    assert raw.loc['TOTAL', 'correct_local'] == 219
    assert raw.groups.equals(raw.n)
    assert manifest['excluded_val'] == 18 and manifest['pooled_check']['passed']
    pairs = pd.read_csv(tmp_path / 'paired_brier.csv')
    assert len(pairs) == 10 and pairs.valid_repeats.eq(100).all()
    for row in pairs.itertuples():
        brier = scores[scores.source == row.source].set_index('method').brier
        assert row.delta_brier == pytest.approx(brier[row.method] - brier.raw)
