from hashlib import sha256

import pandas as pd
import pytest

from scripts import prepare_val_error_review as review


def frames(n=60):
    panel = pd.DataFrame([dict(id=f'{i:04}', source=str(i % 2), group_id=str(i // 2),
                               split='val', status='assigned', question=r'X^2 + \pi', gold='01',
                               label=3 if i == n else 1) for i in range(n + 1)])
    records = []
    for kind, (router, _) in review.TARGETS.items():
        for row in panel[review.KEYS].to_dict('records'):
            wrong = row['label'] == 3
            records.append(dict(row, router=router, choice=2 if kind == 'over_pro' else 0,
                                error_type='all_wrong' if wrong else kind,
                                correctness_status='observed' if wrong or kind == 'under' else 'skipped'))
    return pd.DataFrame(records), panel


def prepare(details, panel):
    rows = review.join_panel(details, panel, ['R1_rule', 'R3_embed'])
    return review.sample(rows)


def test_reproducible_disjoint_and_group_fallback():
    details, panel = frames()
    packets, stats = prepare(details, panel)
    assert (packets, stats) == prepare(details.iloc[::-1], panel.iloc[::-1])
    assert len(packets['under']) == 30 and len(packets['over_pro']) == 20
    rows = packets['over_pro'] + packets['under']
    assert len({r['id'] for r in rows}) == 50
    assert len({r['group_id'] for r in rows[:30]}) == 30
    assert stats['under']['reused_groups'] == 20
    assert stats['over_pro']['selected_by_source'] == {'0': 10, '1': 10}
    for r in rows:
        assert r['label'] == 1 and r['id'].startswith('00')
        assert r['review_status'] == 'not_reviewed' and 'gold' not in r
        assert r['question_sha256'] == sha256(r'X^2 + \pi'.encode()).hexdigest()


def test_shortage_and_over_other():
    details, panel = frames(5)
    details.loc[0, ['label', 'choice', 'error_type']] = [0, 1, 'over_other']
    panel.loc[0, 'label'] = 0
    details.loc[6, ['label', 'error_type']] = [0, 'exact']
    packets, stats = prepare(details, panel)
    assert stats['over_pro']['eligible'] == 4
    assert stats['under']['shortfall'] == 30
    assert len(packets['over_pro']) == 4


@pytest.mark.parametrize('fault', ['duplicate', 'missing', 'panel', 'source', 'label3'])
def test_fail_closed(fault):
    details, panel = frames(3)
    if fault == 'duplicate':
        details = pd.concat([details, details.head(1)])
    elif fault == 'missing':
        details = details.iloc[1:]
    elif fault == 'panel':
        panel = pd.concat([panel, panel.head(1)])
    elif fault == 'source':
        details.loc[0, 'source'] = 'other'
    else:
        details.loc[3, 'error_type'] = 'over_pro'
    with pytest.raises(ValueError):
        prepare(details, panel)


def test_hash_mismatch(tmp_path):
    path = tmp_path / 'by_id.csv'
    path.write_bytes(b'changed')
    with pytest.raises(ValueError, match='SHA-256'):
        review.checked(path, sha256(b'original').hexdigest())
