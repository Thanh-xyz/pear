import json

import pandas as pd
import pytest

from scripts import val_underroute_overlap as overlap


@pytest.fixture
def details():
    rows = []
    for id_, source, label, low in [
        ('001', 'math_vi', '1', {0, 1, 2, 3, 4}),
        ('1', 'math_vi', '2', {0}),
        ('002', 'math_vi', '1', {1, 2}),
        ('003', 'vigsm8k', '0', set()),
        ('004', 'vigsm8k', '3', set()),
    ]:
        for i, router in enumerate(overlap.ROUTERS):
            choice = '0' if i in low or label == '3' else label
            error = 'all_wrong' if label == '3' else ('under' if i in low else 'exact')
            rows.append(dict(id=id_, source=source, group_id='g' + id_, label=label,
                             router=router, choice=choice, error_type=error))
    return pd.DataFrame(rows)


def test_duplicate_and_missing_router(details):
    with pytest.raises(ValueError, match='Duplicate'):
        overlap.aggregate(pd.concat([details, details.iloc[:1]]))
    for invalid in (details.iloc[1:], details[details.router != overlap.ROUTERS[-1]]):
        with pytest.raises(ValueError, match='five routers'):
            overlap.aggregate(invalid)


@pytest.mark.parametrize('field,other', [('group_id', 'g'), ('source', 'vnhsge'), ('label', '2')])
def test_metadata_mismatch(details, field, other):
    details.loc[0, field] = other
    with pytest.raises(ValueError, match='metadata'):
        overlap.aggregate(details)


def test_under_flag_must_match_choice(details):
    details.loc[0, 'choice'] = '1'
    with pytest.raises(ValueError, match='error_type'):
        overlap.aggregate(details)


def test_id_overlap_and_exclusions(details):
    result = overlap.aggregate(details.sample(frac=1, random_state=42))
    assert set(result['by_id.csv'].id) == {'001', '1', '002', '003'}
    hist = result['histogram.csv']
    assert hist[hist.source == 'TOTAL'].id_n.tolist() == [1, 1, 1, 0, 0, 1]
    assert hist[hist.source == 'vigsm8k'].id_n.tolist() == [1, 0, 0, 0, 0, 0]
    margins = result['margins.csv'].query("source == 'TOTAL'")
    assert margins.exclusive_n.tolist() == [1, 0, 0, 0, 0]
    assert margins.all_five_n.eq(1).all()
    pairs = result['pairs.csv']
    assert pairs.groupby('source').size().tolist() == [10] * 5
    row = pairs.iloc[0]
    assert (row.assigned_n, row.all_wrong_n, row.solvable_denominator) == (5, 1, 4)
    assert (row.intersection_n, row.union_n, row.only_a_n, row.only_b_n, row.jaccard) == (1, 3, 1, 1, 1/3)
    assert pairs[pairs.source == 'vigsm8k'].jaccard.isna().all()
    assert pairs[pairs.source == 'vigsm8k'].union_n.eq(0).all()


def test_label_three_only(details):
    tables = overlap.aggregate(details[details.label == '3'])
    assert tables['by_id.csv'].empty
    assert tables['histogram.csv'].id_n.sum() == 0
    assert tables['pairs.csv'].jaccard.isna().all()


def test_reject_unverified_csv(tmp_path):
    (tmp_path / 'manifest.json').write_bytes((overlap.PROFILE / 'manifest.json').read_bytes())
    (tmp_path / 'by_id.csv').write_bytes(b'changed')
    with pytest.raises(ValueError, match='by_id.csv SHA-256'):
        overlap.load_profile(tmp_path)


def test_frozen_panel(tmp_path):
    out = tmp_path / 'out'
    margins = overlap.run(out)
    meta = json.loads((out / 'manifest.json').read_text())
    assert (meta['input_rows'], meta['val_solvable'], meta['val_all_wrong']) == (2375, 465, 10)
    for name, sha in meta['output_sha256'].items():
        assert overlap.digest((out / name).read_bytes()) == sha
    ids = pd.read_csv(out / 'by_id.csv', dtype={'id': str})
    assert len(ids) == ids.id.nunique() == 465
    total = margins[margins.source == 'TOTAL'].set_index('router')
    assert total.loc[['R1_tree', 'R3_embed'], 'under_n'].tolist() == [129, 115]
    pairs = pd.read_csv(out / 'pairs.csv')
    assert not pairs.duplicated(['source', 'router_a', 'router_b']).any()
    for row in pairs.itertuples():
        block = ids if row.source == 'TOTAL' else ids[ids.source == row.source]
        a, b = block[row.router_a], block[row.router_b]
        assert row.intersection_n == (a & b).sum()
        assert row.union_n == (a | b).sum()
        assert row.only_a_n == a.sum() - row.intersection_n
        assert row.only_b_n == b.sum() - row.intersection_n
