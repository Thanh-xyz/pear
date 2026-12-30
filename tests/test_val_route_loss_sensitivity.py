import hashlib
import json
from fractions import Fraction as F

import pandas as pd
import pytest

from scripts import val_route_loss_sensitivity as loss


def test_coincident_parallel_and_dominated():
    wins, pairs, _, checks = loss.envelope({'a': (3, 1), 'b': (3, 1), 'c': (4, 2),
                                           'd': (1, 2), 'e': (5, 4)}, 10)
    assert wins == {'a': (0, F(1, 3)), 'b': (0, F(1, 3)), 'c': None,
                    'd': (F(1, 3), 1), 'e': None}
    assert pairs[0]['relation'] == 'coincident'
    assert pairs[1]['relation'] == 'parallel'
    assert checks[F(1, 3)]['winners'] == 'a|b|d'
    assert checks[F(1, 6)]['winners'] == 'a|b'
    assert checks[F(1, 2)]['min_loss'] == F(3, 20)


def test_boundary_only_and_single_point_ties():
    wins, _, _, checks = loss.envelope({'a': (2, 0), 'b': (0, 2), 'c': (1, 1),
                                       'd': (3, 0), 'e': (0, 3)}, 3)
    assert wins['d'] == (0, 0) and wins['e'] == (1, 1)
    assert wins['c'] == (F(1, 2), F(1, 2))
    assert [checks[w]['winners'] for w in (0, F(1, 2), 1)] == ['a|d', 'a|b|c', 'b|e']


def test_strict_winner_all_weights():
    wins, _, _, _ = loss.envelope({'a': (1, 1), 'b': (2, 3), 'c': (5, 4)}, 10)
    assert wins == {'a': (0, 1), 'b': None, 'c': None}
    with pytest.raises(ValueError, match='denominator'):
        loss.envelope({'a': (0, 0)}, 0)


@pytest.mark.parametrize('col,value,message', [
    ('router', 'R1_tree', 'router/source'), ('solvable_denominator', '0', 'denominator'),
    ('under_n', '-1', 'Invalid count'), ('over_n', '3', 'partition'),
    ('over_other_n', '17', 'partition'), ('exact_rate', '0', 'rate'),
])
def test_invalid_panel(col, value, message):
    ref = json.loads((loss.PROFILE / 'manifest.json').read_bytes())
    rates = pd.read_csv(loss.PROFILE / 'error_rates.csv', dtype=str)
    rates.loc[0, col] = value
    with pytest.raises(ValueError, match=message):
        loss.validate(rates, ref)


def test_source_reconciliation_and_schema():
    ref = json.loads((loss.PROFILE / 'manifest.json').read_bytes())
    rates = pd.read_csv(loss.PROFILE / 'error_rates.csv', dtype=str)
    with pytest.raises(ValueError, match='schema'):
        loss.validate(rates.drop(columns='exact_n'), ref)
    rates.loc[rates.source == 'math_vi', 'excluded_n'] = '16'
    with pytest.raises(ValueError, match='sum to TOTAL'):
        loss.validate(rates, ref)


@pytest.mark.parametrize('name', ['manifest.json', 'error_rates.csv'])
def test_changed_inputs_fail_before_writing(tmp_path, name):
    for file in ('manifest.json', 'error_rates.csv'):
        (tmp_path / file).write_bytes((loss.PROFILE / file).read_bytes() + (b' ' if file == name else b''))
    with pytest.raises(ValueError, match='SHA-256'):
        loss.run(tmp_path / 'output', tmp_path)
    assert not (tmp_path / 'output').exists()


def test_export_and_direct_minima(tmp_path):
    out = tmp_path / 'output'
    loss.run(out)
    manifest = json.loads((out / 'manifest.json').read_bytes())
    for name, expected in manifest['output_sha256'].items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == expected
    intervals = pd.read_csv(out / 'intervals.csv', dtype=str, keep_default_na=False)
    assert len(intervals) == 25
    total = intervals[intervals.source == 'TOTAL'].set_index('router')
    assert total.loc['R3_embed', ['w_min', 'w_max']].tolist() == ['1/2', '139/222']
    assert (total.solvable_denominator == '465').all()
    pairs = pd.read_csv(out / 'intersections.csv', dtype=str)
    assert len(pairs) == 50
    same = pairs[pairs.relation == 'coincident']
    assert same[['source', 'tie_min', 'tie_max']].values.tolist() == [['math_vi', '1/11', '2/3']]
    segments = pd.read_csv(out / 'segments.csv', dtype=str)
    checks = pd.read_csv(out / 'checks.csv', dtype=str)
    for source in loss.SOURCES:
        rows = intervals[intervals.source == source]
        weights = set(checks.loc[checks.source == source, 'w'])
        assert {'0', '1/2', '1'} <= weights
        for s in segments[segments.source == source].itertuples():
            w = (F(s.w_left) + F(s.w_right)) / 2
            assert str(w) == s.w_checked and str(w) in weights
            values = {r.router: (w * int(r.under_n) + (1-w) * int(r.over_n)) / int(r.solvable_denominator)
                      for r in rows.itertuples()}
            assert min(values.values()) == F(s.min_loss)
            assert set(s.winners.split('|')) == {r for r, v in values.items() if v == F(s.min_loss)}
