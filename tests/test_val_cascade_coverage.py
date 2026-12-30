import json
from hashlib import sha256
from pathlib import Path

import pandas as pd
import pytest

from scripts import val_cascade_coverage as audit


@pytest.fixture
def frames():
    rows = pd.DataFrame([
        dict(id='01', source='A', group_id='shared', status='assigned', label=0,
             slot_status=dict(local='complete', flash='skipped_cascade', pro='skipped_cascade')),
        dict(id='1', source='B', group_id='shared', status='unknown_review', label=None),
        dict(id='02', source='B', group_id='second', status='incomplete', label=None),
    ]).assign(split='val')
    return rows.iloc[:1].copy(), rows.iloc[1:].copy()


def test_cross_source_and_no_assigned(frames):
    c, d = audit.summarize(*frames)
    assert c.groups.tolist() == [1, 2, 2]
    assert c.coverage.tolist() == [1, 0, 1 / 3]
    assert c.unknown_review.tolist() == c.incomplete.tolist() == [0, 1, 1]
    assert c.flash_skipped.tolist() == [1, 0, 1]
    assert c.flash_observed.sum() == 0
    b = d[d.source == 'B']
    assert b.label.tolist() == list(range(4)) and b.share.isna().all()
    assert b['count'].sum() == b.assigned_denominator.sum() == 0
    empty, labels = audit.summarize(*(frame.iloc[:0] for frame in frames))
    assert empty.coverage.isna().all() and labels.share.isna().all()


@pytest.mark.parametrize('column,value', [('id', '01'), ('status', None), ('status', 'other'),
                                          ('label', 3), ('split', 'test')])
def test_bad_exclusion(frames, column, value):
    assigned, excluded = frames
    excluded.loc[1, column] = value
    with pytest.raises(ValueError):
        audit.summarize(assigned, excluded)


def test_pinned_export(tmp_path):
    audit.export(tmp_path)
    manifest = json.loads((tmp_path / 'manifest.json').read_text())
    for base, key in [(audit.ROOT, 'inputs_sha256'), (tmp_path, 'outputs_sha256')]:
        for name, digest in manifest[key].items():
            assert sha256((Path(base) / name).read_bytes()).hexdigest() == digest
    c = pd.read_csv(tmp_path / 'coverage_by_source.csv').set_index('source')
    d = pd.read_csv(tmp_path / 'label_distribution.csv')
    assert c.index.tolist() == ['math_vi', 'vigsm8k', 'vimathqa', 'vnhsge', 'TOTAL']
    total = c.loc['TOTAL']
    assert total[['ids', 'assigned', 'unknown_review', 'incomplete']].tolist() == [493, 475, 17, 1]
    for tier, observed in zip(audit.panel.TIERS, [475, 256, 22]):
        assert total[f'{tier}_observed'] == observed
        assert (c[f'{tier}_observed'] + c[f'{tier}_skipped'] == c.assigned).all()
    assert d[d.source == 'TOTAL']['count'].tolist() == [219, 234, 12, 10]
    assert d.groupby('source')['count'].sum().to_dict() == c.assigned.to_dict()
    assert d.groupby('source').share.sum().round(10).eq(1).all()
