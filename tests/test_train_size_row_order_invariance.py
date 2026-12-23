"""AP378: actual fit membership, not classifier row-order invariance (offline)."""
import math

import pandas as pd
import pytest

from eval.ablation import run_train_size_ablation


def frames(kind):
    ids = list(range(20))
    if kind == "string":
        ids = [str(i) for i in ids]
    elif kind == "mixed":
        ids = [i // 2 if i % 2 == 0 else str(i // 2) for i in ids]
    records = []
    for i, group in enumerate(ids):
        for j in range(1 + i % 4):
            records.append({"id": f"t{i}-{j}", "group_id": group,
                            "question": f"train question {i} {j}", "label": i % 3})
    train = pd.DataFrame(records, index=[7] * len(records))
    held = pd.DataFrame({"id": ["e"], "group_id": ["held"],
                         "question": ["held question"], "label": [2]})
    return train, held


def capture(train, held, seed):
    fitted = []

    class SpyRouter:
        def fit(self, rows):
            fitted.append(rows.copy(deep=True))

    result = run_train_size_ablation(
        train, held, SpyRouter, seed=seed, evaluator=lambda *_: {"score": None})
    return result, fitted


@pytest.mark.parametrize("kind", ["string", "integer", "mixed"])
@pytest.mark.parametrize("seed", [7, 42])
def test_fit_membership_invariant_to_train_row_order(kind, seed):
    train, held = frames(kind)
    before = train.copy(deep=True)
    expected_result, expected_fits = capture(train, held, seed)
    expected = [set(rows.group_id) for rows in expected_fits]
    assert expected[0] < expected[1] < expected[2] < expected[3]
    assert expected[-1] == set(train.group_id)
    assert expected_result.n_train_groups.tolist() == [2, 5, 10, 20]
    for reordered in (train.iloc[::-1], train.sample(frac=1, random_state=19),
                      train.sample(frac=1, random_state=53).reset_index(drop=True)):
        result, fitted = capture(reordered, held, seed)
        pd.testing.assert_frame_equal(result, expected_result)
        for fraction, rows, members, nrows, ngroups in zip(
            result.fraction, fitted, expected, result.n_train_rows, result.n_train_groups
        ):
            assert set(rows.group_id) == members
            assert ngroups == len(members) == math.ceil(fraction * 20)
            assert nrows == len(rows)
            # Whole groups and caller's row order/index reach fit unchanged.
            pd.testing.assert_frame_equal(rows, reordered.loc[reordered.group_id.isin(members)])
    pd.testing.assert_frame_equal(train, before)
    if kind == "mixed":
        assert 0 in expected[-1] and "0" in expected[-1]
        assert len(expected[-1]) == 20


def test_selection_uses_no_labels_or_evaluation_values():
    train, held = frames("mixed")
    _, original = capture(train, held, 42)
    changed_train = train.drop(columns="label")
    changed_held = held.assign(id="other eval", group_id="other held",
                               question="other held question", label=-999)
    _, changed = capture(changed_train, changed_held, 42)
    assert [set(rows.group_id) for rows in original] == [set(rows.group_id) for rows in changed]


@pytest.mark.parametrize("collision", ["id", "group_id", "question"])
def test_overlap_gates_inspect_full_input_before_factory_or_fit(collision):
    train, held = frames("string")
    # Place the collision outside the selected tiny subset.
    _, fits = capture(train, held, 42)
    outside = train.loc[~train.group_id.isin(fits[0].group_id)].iloc[-1]
    held[collision] = outside[collision]

    def forbidden():
        pytest.fail("Overlap gate must run before factory/fit")

    with pytest.raises(ValueError, match="overlap"):
        run_train_size_ablation(train, held, forbidden, fractions=[0.01])
