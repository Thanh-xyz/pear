import numpy as np
import pandas as pd
import pytest

from src.features import FEATURE_COLUMNS
from src.routers.tree import DecisionTreeRouter, TARGET_COLUMNS, TIERS


def synthetic_rows():
    questions = ["Calculate 2 + 2."] * 4 + ["Chứng minh tam giác ABC cân."] * 4
    return pd.DataFrame({
        "question": questions,
        "correct_local": [True] * 4 + [False] * 4,
        "correct_flash": [False] * 4 + [True] * 4,
        "correct_pro": [False] * 4 + [True] * 4,
        # These columns must not become model features.
        "id": [f"synthetic-{i}" for i in range(8)],
        "source": ["source-a"] * 4 + ["source-b"] * 4,
        "gold": ["hidden-answer"] * 8,
        "label": ["leak"] * 8,
    })


def test_three_independent_trees_learn_synthetic_tier_patterns():
    rows = synthetic_rows()
    router = DecisionTreeRouter().fit(rows)
    scores = router.predict_proba([rows.question.iloc[0], rows.question.iloc[-1]])

    assert scores.shape == (2, 3)
    assert scores[0].tolist() == [1.0, 0.0, 0.0]
    assert scores[1].tolist() == [0.0, 1.0, 1.0]
    assert router.route([rows.question.iloc[0], rows.question.iloc[-1]], 0.5) == [0, 1]
    assert tuple(router.feature_names_in_) == FEATURE_COLUMNS
    assert tuple(router.estimators_) == TIERS
    assert all(model.max_depth == 4 for model in router.estimators_.values())
    assert all(model.class_weight is None for model in router.estimators_.values())
    # Independent tier estimates can be non-monotonic and need not sum to one.
    assert scores[0, 0] > scores[0, 1] and scores[0, 1] == scores[0, 2]
    assert not np.isclose(scores[1].sum(), 1.0)


def test_one_class_target_fold_returns_its_constant_score():
    rows = synthetic_rows()
    rows["correct_local"] = True
    rows["correct_flash"] = False
    rows["correct_pro"] = True
    router = DecisionTreeRouter().fit(rows)

    scores = router.predict_proba(["An unseen synthetic question."])
    assert scores.tolist() == [[1.0, 0.0, 1.0]]
    assert np.all(scores >= 0) and np.all(scores <= 1)


@pytest.mark.parametrize("column", TARGET_COLUMNS)
def test_missing_correctness_target_is_rejected(column):
    rows = synthetic_rows()
    rows[column] = rows[column].astype(object)
    rows.loc[2, column] = np.nan
    with pytest.raises(ValueError, match="Missing correctness target"):
        DecisionTreeRouter().fit(rows)


@pytest.mark.parametrize("bad_target", [2, -1, "unknown", "true"])
def test_non_binary_correctness_target_is_rejected(bad_target):
    rows = synthetic_rows()
    rows["correct_pro"] = rows["correct_pro"].astype(object)
    rows.loc[0, "correct_pro"] = bad_target
    with pytest.raises(ValueError, match="boolean or 0/1"):
        DecisionTreeRouter().fit(rows)


@pytest.mark.parametrize("max_depth", [0, 5, True, 2.5])
def test_depth_must_be_an_integer_between_one_and_four(max_depth):
    with pytest.raises(ValueError, match="max_depth"):
        DecisionTreeRouter(max_depth=max_depth)


def test_fit_requires_dataframe_and_required_targets():
    with pytest.raises(ValueError, match="pandas DataFrame"):
        DecisionTreeRouter().fit([])

    with pytest.raises(ValueError, match="correct_pro"):
        DecisionTreeRouter().fit(synthetic_rows().drop(columns=["correct_pro"]))


def test_prediction_requires_fit_and_valid_question_sequence():
    with pytest.raises(RuntimeError, match="must be fitted"):
        DecisionTreeRouter().predict_proba(["A question."])

    router = DecisionTreeRouter().fit(synthetic_rows())
    with pytest.raises(ValueError, match="sequence of nonempty strings"):
        router.predict_proba("not a sequence")
    with pytest.raises(ValueError, match="sequence of nonempty strings"):
        router.predict_proba([""])
    assert router.predict_proba([]).shape == (0, 3)


def test_per_tier_probability_columns_use_local_flash_pro_order():
    rows = synthetic_rows()
    router = DecisionTreeRouter().fit(rows)
    scores = router.predict_proba([rows.question.iloc[0]])
    assert scores.shape == (1, 3)
    assert tuple(TIERS) == ("local", "flash", "pro")
    assert len(TARGET_COLUMNS) == 3
