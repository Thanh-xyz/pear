import json
from hashlib import sha256

import pandas as pd
import pytest

from scripts import val_missing_slot_inventory as audit


@pytest.fixture
def data():
    # Two distinct string IDs with the same numeric value. Last ID has label 3.
    panel = [('01', 'a', '0'), ('1', 'b', '1'), ('02', 'a', '2'), ('03', 'b', '3')]
    choices = {'rule': '1222', 'tree': '2000', 'binary': '1111',
               'multi': '1100', 'embed': '0000'}
    details = []
    for name, sequence in choices.items():
        for (key, source, label), choice in zip(panel, sequence, strict=True):
            skipped = int(choice) > int(label)
            details.append(dict(id=key, source=source, group_id=key, label=label, router=name,
                                choice=choice, tier=('local', 'flash', 'pro')[int(choice)],
                                correctness_status='skipped' if skipped else 'observed',
                                correct='null' if skipped else str(choice == label)))
    routers = pd.DataFrame([
        ('rule', 4, 0, 1, 3, 1, 2, 2), ('tree', 4, 3, 0, 1, 0, 3, 1),
        ('binary', 4, 0, 4, 0, 1, 3, 1), ('multi', 4, 2, 2, 0, 1, 3, 1),
        ('embed', 4, 4, 0, 0, 1, 4, 0),
    ], columns=['router', 'assigned_n', 'pred_local', 'pred_flash', 'pred_pro',
                'observed_correct', 'observed_n', 'skipped_n'])
    baselines = pd.DataFrame([('B0', 'local', 4, 4, 0), ('B1', 'flash', 4, 3, 1),
                              ('B2', 'pro', 4, 2, 2)],
                             columns=['baseline', 'tier', 'panel_n', 'observed_n', 'unobserved'])
    return pd.DataFrame(details), routers, baselines, list(choices)


def test_distinct_slots_and_ids_by_source(data):
    table = audit.inventory(*data).set_index(['policy', 'source'])
    assert len(table) == 11 * 3
    for union in ('routers_union', 'baselines_union', 'all_union'):
        assert table.loc[union, 'ALL'].tolist() == [4, 2, 3, 0, 1, 2]
        assert table.loc[union, 'a'].tolist() == [2, 1, 2, 0, 1, 1]
        assert table.loc[union, 'b'].tolist() == [2, 1, 1, 0, 0, 1]
    assert table.at[('B0', 'ALL'), 'missing_slots'] == 0
    assert table.at[('B2', 'b'), 'missing_ids'] == 1  # label 3 is observed
    assert table.at[('rule', 'ALL'), 'missing_slots'] == 2
    assert table.at[('embed', 'ALL'), 'missing_ids'] == 0


@pytest.mark.parametrize('column,value', [('tier', 'pro'), ('choice', '3'),
                                          ('correctness_status', 'observed'), ('correct', 'False'),
                                          ('source', 'b'), ('id', '1'), ('router', 'unknown')])
def test_reject_bad_mapping_or_duplicate(data, column, value):
    data[0].loc[0, column] = value
    with pytest.raises(ValueError):
        audit.inventory(*data)


@pytest.mark.parametrize('table,row,column,value', [(1, 0, 'skipped_n', 1), (1, 1, 'router', 'rule'),
                                                    (2, 1, 'unobserved', 0), (2, 2, 'unobserved', 1),
                                                    (2, 2, 'tier', 'flash')])
def test_reject_bad_bounds(data, table, row, column, value):
    data[table].loc[row, column] = value
    with pytest.raises(ValueError):
        audit.inventory(*data)


@pytest.mark.skipif(not all(p.is_file() for p in (*audit.profile.PINS, audit.BASELINE)),
                    reason='Local val audit inputs unavailable')
def test_pinned_aggregate_only(tmp_path):
    output = tmp_path / 'audit'
    audit.run(output)
    path = output / 'inventory.csv'
    manifest = output / 'manifest.json'
    assert set(output.iterdir()) == {path, manifest}
    assert json.loads(manifest.read_text())['output_sha256'][path.name] == sha256(path.read_bytes()).hexdigest()
    table = pd.read_csv(path)
    assert list(table) == ['policy', 'source', 'panel_ids', 'missing_ids', 'missing_slots',
                           'local', 'flash', 'pro']
    assert (table.missing_slots == table[['local', 'flash', 'pro']].sum(axis=1)).all()
    combined = table.set_index(['source', 'policy']).loc['ALL']
    assert combined.loc['routers_union'].tolist() == [475, 239, 244, 0, 203, 41]
    assert combined.loc['all_union'].tolist() == [475, 453, 672, 0, 219, 453]
    with pytest.raises(FileExistsError):
        audit.run(output)
