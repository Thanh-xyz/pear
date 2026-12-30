import pytest

from scripts import val_skipped_error_sensitivity as audit


@pytest.mark.parametrize('pct', audit.Q_PERCENT)
def test_no_skipped(pct):
    result = audit.scenario(300, 475, 0, pct)
    assert result['max_skipped_errors'] == 0
    assert result['lower_correct'] == result['upper_correct'] == 300
    assert result['lower_bound'] == result['upper_bound'] == 300 / 475


@pytest.mark.parametrize('pct,errors', [(5, 4), (10, 8), (25, 20), (50, 41)])
def test_floor_not_rounding_or_ceiling(pct, errors):
    row = audit.scenario(210, 392, 83, pct)
    assert row['max_skipped_errors'] == errors
    assert row['lower_correct'] == 293 - errors
    assert row['upper_correct'] == 293


@pytest.mark.parametrize('pct', [-1, 101, 0.5, True])
def test_invalid_percent(pct):
    with pytest.raises(ValueError):
        audit.scenario(210, 392, 83, pct)


@pytest.mark.parametrize('counts', [
    (0, 474, 0), (10, 475, 1), (11, 10, 465), (-1, 10, 465), (0, 476, -1), (2.5, 10, 465),
])
def test_invalid_counts(counts):
    with pytest.raises(ValueError):
        audit.scenario(*counts, 10)


def test_ap9602_endpoints_and_monotonicity():
    bounds, ref = audit.load_inputs()
    table = audit.sensitivity(bounds)
    assert len(table) == 30
    assert ref['excluded_status'] == {'unknown_review': 17, 'incomplete': 1}
    for original in bounds.itertuples(index=False):
        group = table[table.router == original.router].set_index('q_pct')
        assert list(group.index) == [0, 5, 10, 25, 50, 100]
        assert group.lower_correct.is_monotonic_decreasing
        assert group.lower_bound.is_monotonic_decreasing
        assert group.upper_bound.eq(original.upper_bound).all()
        assert group.loc[0, 'lower_bound'] == original.upper_bound
        assert group.loc[100, 'lower_bound'] == original.lower_bound
        assert group.loc[100, 'lower_correct'] == original.observed_correct
        assert (group.lower_correct / 475).equals(group.lower_bound)
        assert (group.upper_correct / 475).equals(group.upper_bound)
