import pandas as pd
import pytest

from scripts.val_route_distance import BINS, summarize


@pytest.fixture
def profile():
    details = pd.DataFrame({
        'id': ['01', '1', '2', '3', '4', '5'], 'router': 'r', 'source': ['a']*5 + ['b'],
        'choice': list('001122'), 'label': list('211003'),
    })
    matrix, rates = [], []
    for source in ('TOTAL', 'a', 'b'):
        active = int(source != 'b')
        wrong = int(source != 'a')
        for i, values in enumerate([(0, active, active, 0), (active, active, 0, 0), (active, 0, 0, wrong)]):
            matrix.append(dict(router='r', source=source, choice=str(i),
                               **{f'label_{j}': v for j, v in enumerate(values)}))
        rates.append(dict(router='r', source=source, assigned_n=5*active+wrong, all_wrong_n=wrong,
                          solvable_denominator=5*active, under_n=2*active, exact_n=active, over_n=2*active,
                          under_rate=.4 if active else None, exact_rate=.2 if active else None,
                          over_rate=.4 if active else None))
    return details, pd.DataFrame(matrix), pd.DataFrame(rates), ['r'], ['a', 'b']


def test_distances(profile):
    result = summarize(*profile).set_index('source')
    assert result.loc['TOTAL', 'all_wrong_n'] == 1
    for key in BINS:
        assert result[key + '_n'].tolist() == [1, 1, 0]
        assert result.loc['TOTAL', key + '_rate'] == .2
        assert pd.isna(result.loc['b', key + '_rate'])


@pytest.mark.parametrize('frame,column,value', [(0, 'choice', '3'), (0, 'id', '1'),
                                                (1, 'label_2', 0), (2, 'under_rate', .3)])
def test_invalid(profile, frame, column, value):
    profile[frame].loc[0, column] = value
    with pytest.raises(ValueError):
        summarize(*profile)
