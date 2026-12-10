import numpy as np
import pandas as pd
import pytest

from src.routers.tfidf import TARGET_COLUMNS, TIERS, TfidfRouter


def synthetic_rows():
    easy_questions = [
        "Calculate 2 + 2.",
        "Compute 3 + 5.",
        "Find 10 - 4.",
        "Evaluate 6 * 7.",
        "What is 9 + 1?",
        "Add 12 and 8.",
    ]
    medium_questions = [
        "Solve the quadratic equation x^2 - 5x + 6 = 0.",
        "Factor the polynomial x^2 - 9 completely.",
        "Solve 2x + 3y = 12 and x - y = 1 for x and y.",
        "Find the roots of x^2 + 4x + 3 = 0.",
        "Simplify the rational expression (x^2 - 1)/(x - 1).",
        "Compute the discriminant of 3x^2 - 2x - 1 = 0.",
    ]
    hard_questions = [
        "Chứng minh tam giác ABC cân tại A và tính góc nội tiếp.",
        "Chứng minh bất đẳng thức Cauchy-Schwarz cho n số thực dương.",
        "Tìm tất cả các số nguyên tố p sao cho p^2 + 2 là số nguyên tố.",
        "Chứng minh tứ giác ABCD nội tiếp đường tròn tâm O.",
        "Tìm giá trị lớn nhất của biểu thức với điều kiện x + y + z = 1.",
        "Chứng minh tồn tại vô hạn số nguyên tố dạng 4k + 3.",
    ]
    questions = easy_questions + medium_questions + hard_questions
    return pd.DataFrame({
        "question": questions,
        "correct_local": [True] * 6 + [False] * 6 + [False] * 6,
        "correct_flash": [False] * 6 + [True] * 6 + [False] * 6,
        "correct_pro": [False] * 6 + [True] * 6 + [True] * 6,
        # Non-question columns must never be used as features.
        "id": [f"synthetic-{i}" for i in range(len(questions))],
        "source": ["src-a"] * 6 + ["src-b"] * 6 + ["src-c"] * 6,
        "gold": ["hidden"] * len(questions),
        "label": ["leak"] * len(questions),
    })


@pytest.mark.parametrize("bad_c", [0, -1.0, float("nan"), float("inf"), True, "1.0"])
def test_invalid_C_is_rejected(bad_c):
    with pytest.raises(ValueError, match="C must be"):
        TfidfRouter(C=bad_c)


@pytest.mark.parametrize("bad_cw", ["auto", "none", 1, True, {0: 1, 1: 2}])
def test_invalid_class_weight_is_rejected(bad_cw):
    with pytest.raises(ValueError, match="class_weight"):
        TfidfRouter(class_weight=bad_cw)


@pytest.mark.parametrize("bad_mf", [0, -5, True, 10.5, "100"])
def test_invalid_max_features_is_rejected(bad_mf):
    with pytest.raises(ValueError, match="max_features"):
        TfidfRouter(max_features=bad_mf)


@pytest.mark.parametrize("bad_rs", [True, False, 1.5, "42", None])
def test_invalid_random_state_is_rejected(bad_rs):
    with pytest.raises(ValueError, match="random_state"):
        TfidfRouter(random_state=bad_rs)


def test_fit_input_validation_matches_tree_router():
    with pytest.raises(ValueError, match="pandas DataFrame"):
        TfidfRouter().fit([])

    with pytest.raises(ValueError, match="correct_pro"):
        TfidfRouter().fit(synthetic_rows().drop(columns=["correct_pro"]))

    with pytest.raises(ValueError, match="empty training set"):
        TfidfRouter().fit(synthetic_rows().iloc[0:0])


@pytest.mark.parametrize("column", TARGET_COLUMNS)
def test_missing_correctness_target_is_rejected(column):
    rows = synthetic_rows()
    rows[column] = rows[column].astype(object)
    rows.loc[2, column] = np.nan
    with pytest.raises(ValueError, match="Missing correctness target"):
        TfidfRouter().fit(rows)


@pytest.mark.parametrize("bad_target", [2, -1, "unknown", "true"])
def test_non_binary_correctness_target_is_rejected(bad_target):
    rows = synthetic_rows()
    rows["correct_pro"] = rows["correct_pro"].astype(object)
    rows.loc[0, "correct_pro"] = bad_target
    with pytest.raises(ValueError, match="boolean or 0/1"):
        TfidfRouter().fit(rows)


def test_prediction_and_save_require_fit_and_valid_questions(tmp_path):
    unfitted = TfidfRouter()
    with pytest.raises(RuntimeError, match="must be fitted"):
        unfitted.predict_proba(["Calculate 2 + 2."])
    with pytest.raises(RuntimeError, match="must be fitted"):
        unfitted.save(tmp_path / "unfitted.joblib")

    router = TfidfRouter().fit(synthetic_rows())
    with pytest.raises(ValueError, match="sequence of nonempty strings"):
        router.predict_proba("not a sequence")
    with pytest.raises(ValueError, match="sequence of nonempty strings"):
        router.predict_proba(["   "])
    assert router.predict_proba([]).shape == (0, 3)


def test_fit_predict_proba_shape_bounds_and_order():
    rows = synthetic_rows()
    router = TfidfRouter(C=2.0, class_weight="balanced", max_features=500, random_state=42).fit(rows)
    queries = [
        "Calculate 5 + 5.",
        "Solve the quadratic equation x^2 - 7x + 10 = 0.",
        "Chứng minh tam giác DEF cân tại D.",
    ]
    scores = router.predict_proba(queries)

    assert scores.shape == (3, 3)
    assert scores.dtype == float
    assert np.all(np.isfinite(scores))
    assert np.all((scores >= 0.0) & (scores <= 1.0))
    assert tuple(router.estimators_) == TIERS
    assert tuple(TIERS) == ("local", "flash", "pro")
    # Easy question should favor local; medium should favor flash; hard should favor pro.
    assert scores[0, 0] > scores[0, 1]
    assert scores[1, 1] > scores[1, 0]
    assert scores[2, 2] > scores[2, 0]


def test_determinism_with_random_state_42():
    rows = synthetic_rows()
    queries = [
        "Compute 4 + 9.",
        "Solve x^2 - 3x + 2 = 0.",
        "Chứng minh bất đẳng thức cho ba số thực dương.",
    ]
    r1 = TfidfRouter(C=1.0, class_weight="balanced", random_state=42).fit(rows)
    r2 = TfidfRouter(C=1.0, class_weight="balanced", random_state=42).fit(rows)

    np.testing.assert_allclose(r1.predict_proba(queries), r2.predict_proba(queries), rtol=0, atol=0)


def test_single_class_tier_targets_return_constant_probabilities():
    rows = synthetic_rows()
    rows["correct_local"] = 1
    rows["correct_flash"] = 0
    # Leave correct_pro with both classes to test mixed constant + fitted estimators.
    router = TfidfRouter(random_state=42).fit(rows)

    scores = router.predict_proba(["An unseen question.", "Chứng minh tam giác ABC cân."])
    assert scores.shape == (2, 3)
    assert np.all(scores[:, 0] == 1.0)
    assert np.all(scores[:, 1] == 0.0)
    assert np.all((scores[:, 2] >= 0.0) & (scores[:, 2] <= 1.0))


def test_route_cheapest_eligible_tier_and_pro_fallback():
    rows = synthetic_rows()
    router = TfidfRouter(C=5.0, random_state=42).fit(rows)
    queries = [
        "Calculate 2 + 2.",
        "Solve the quadratic equation x^2 - 5x + 6 = 0.",
        "Chứng minh tam giác ABC cân tại A.",
    ]

    # At moderate threshold, easy -> local (0), medium -> flash (1), hard -> pro (2).
    assert router.route(queries, threshold=0.5) == [0, 1, 2]
    # At threshold 1.0 (unachievable by logistic regression), all fall back to Pro (2).
    assert router.route(queries, threshold=1.0) == [2, 2, 2]
    # At threshold 0.0, cheapest tier Local (0) is always eligible.
    assert router.route(queries, threshold=0.0) == [0, 0, 0]


def test_save_and_load_roundtrip_parity(tmp_path):
    rows = synthetic_rows()
    rows["correct_local"] = True  # Also verifies constant-tier serialization.
    router = TfidfRouter(C=1.5, class_weight="balanced", max_features=300, random_state=42).fit(rows)

    artifact = tmp_path / "nested" / "tfidf_router.joblib"
    saved_path = router.save(artifact)
    assert saved_path == artifact
    assert artifact.exists()

    loaded = TfidfRouter.load(artifact)
    assert isinstance(loaded, TfidfRouter)
    assert loaded.C == router.C
    assert loaded.class_weight == router.class_weight
    assert loaded.max_features == router.max_features
    assert loaded.random_state == router.random_state

    queries = [
        "Calculate 2 + 2.",
        "Solve the quadratic equation x^2 - 5x + 6 = 0.",
        "Chứng minh tam giác ABC cân tại A.",
    ]
    np.testing.assert_allclose(router.predict_proba(queries), loaded.predict_proba(queries), rtol=0, atol=0)
    assert router.route(queries, threshold=0.5) == loaded.route(queries, threshold=0.5)
