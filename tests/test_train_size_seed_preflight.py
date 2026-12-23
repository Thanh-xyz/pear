"""AP496: synthetic train-size sampling seed contract, without model APIs."""
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest

import eval.ablation as ablation


@pytest.fixture
def data():
    train = pd.DataFrame([
        {"id": f"t{i}-{j}", "group_id": f"g{i:02}",
         "question": f"train {i} {j}"}
        for i in range(20) for j in range(1 + i % 3)
    ])
    held = pd.DataFrame({"id": ["e"], "group_id": ["held"],
                         "question": ["evaluation"]})
    return train, held


@pytest.mark.parametrize("seed", [
    -1, np.int64(-1), True, False, np.bool_(True), np.bool_(False),
    None, "42", "", 0.0, 42.0, np.float64(42), float("nan"),
    float("inf"), 1j, [42], (42,), {"seed": 42},
    np.array(42), np.array([42]), np.random.default_rng(42),
    np.random.SeedSequence(42), np.random.RandomState(42),
])
def test_invalid_seed_has_no_rng_factory_fit_or_evaluator(data, monkeypatch, seed):
    rng = Mock(side_effect=AssertionError("RNG before seed validation"))
    fit = Mock(side_effect=AssertionError("fit before seed validation"))
    factory = Mock(return_value=Mock(fit=fit))
    evaluator = Mock(side_effect=AssertionError("evaluation before seed validation"))
    monkeypatch.setattr(ablation.np.random, "default_rng", rng)
    with pytest.raises(ValueError, match="seed"):
        ablation.run_train_size_ablation(
            *data, factory, seed=seed, evaluator=evaluator,
        )
    for spy in (rng, factory, fit, evaluator):
        spy.assert_not_called()


@pytest.mark.parametrize("seed", [
    0, 42, 2**32, 2**80, np.int32(0), np.int64(42),
    np.uint32(2**32 - 1), np.uint64(2**64 - 1),
])
def test_valid_seed_exact_normalization_and_legacy_prefix_membership(data, monkeypatch, seed):
    train, held = data
    before_train, before_held = train.copy(deep=True), held.copy(deep=True)
    original_rng = np.random.default_rng
    ordered = sorted(train.group_id.unique(), key=lambda value: (
        type(value).__module__, type(value).__qualname__, repr(value)))
    shuffled = [ordered[i] for i in original_rng(seed).permutation(len(ordered))]
    rng_inputs = []

    def checked_rng(value):
        assert type(value) is int
        assert value == int(seed)
        rng_inputs.append(value)
        return original_rng(value)

    monkeypatch.setattr(ablation.np.random, "default_rng", checked_rng)
    results = []
    for rows in (train, train, train.iloc[::-1],
                 train.sample(frac=1, random_state=19).reset_index(drop=True)):
        fitted = []

        class Router:
            def fit(self, subset):
                fitted.append(subset.copy(deep=True))

        result = ablation.run_train_size_ablation(
            rows, held, Router, seed=seed, evaluator=lambda *_: {"score": None},
        )
        assert result.n_train_groups.tolist() == [2, 5, 10, 20]
        memberships = [set(subset.group_id) for subset in fitted]
        assert memberships[0] < memberships[1] < memberships[2] < memberships[3]
        for count, subset in zip((2, 5, 10, 20), fitted):
            expected = rows.loc[rows.group_id.isin(shuffled[:count])]
            pd.testing.assert_frame_equal(subset, expected)
        results.append(result)
    assert rng_inputs == [int(seed)] * 4
    for result in results[1:]:
        pd.testing.assert_frame_equal(result, results[0])
    pd.testing.assert_frame_equal(train, before_train)
    pd.testing.assert_frame_equal(held, before_held)
