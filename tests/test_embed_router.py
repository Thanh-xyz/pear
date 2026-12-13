import json

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.calibration import CalibratedClassifierCV

from src.features import FEATURE_COLUMNS
from src.routers.embed import (
    CALIBRATIONS,
    HEADS,
    TARGET_COLUMNS,
    TIERS,
    EmbeddingRouter,
    load_embedding_cache,
)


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


def synthetic_encoder(questions: list[str]) -> np.ndarray:
    """Deterministic offline 6-dim encoder separating easy/medium/hard synthetic questions."""
    vectors = []
    for text in questions:
        lowered = text.lower()
        if any(tok in lowered for tok in ("chứng minh", "nguyên tố", "lớn nhất")):
            base = np.array([0.05, 0.05, 2.0, 0.2, 0.1, 0.3], dtype=np.float64)
        elif any(tok in lowered for tok in ("x^2", "equation", "polynomial", "discriminant", "2x + 3y")):
            base = np.array([0.05, 2.0, 0.1, 0.3, 0.2, 0.1], dtype=np.float64)
        else:
            base = np.array([2.0, 0.05, 0.05, 0.1, 0.3, 0.2], dtype=np.float64)
        # Small deterministic per-text perturbation to avoid duplicate vectors.
        jitter = ((len(text) % 7) - 3) * 0.01
        vectors.append(base + np.array([jitter, -jitter, jitter * 0.5, 0.0, 0.0, 0.0]))
    return np.vstack(vectors)


@pytest.mark.parametrize("bad_head", ["svm", "rf", "", None, 123])
def test_invalid_head_is_rejected(bad_head):
    with pytest.raises(ValueError, match="head must be one of"):
        EmbeddingRouter(head=bad_head)


@pytest.mark.parametrize("bad_k", [0, -3, True, False, 2.5, "5", None])
def test_invalid_n_neighbors_is_rejected(bad_k):
    with pytest.raises(ValueError, match="n_neighbors must be a positive integer"):
        EmbeddingRouter(head="knn", n_neighbors=bad_k)


@pytest.mark.parametrize("bad_c", [0, -1.0, float("nan"), float("inf"), True, "1.0"])
def test_invalid_C_is_rejected(bad_c):
    with pytest.raises(ValueError, match="C must be"):
        EmbeddingRouter(C=bad_c)


@pytest.mark.parametrize("bad_flag", [1, 0, "true", None])
def test_invalid_use_manual_features_is_rejected(bad_flag):
    with pytest.raises(ValueError, match="use_manual_features must be a boolean"):
        EmbeddingRouter(use_manual_features=bad_flag)


def test_invalid_encoder_and_cache_types_are_rejected():
    with pytest.raises(ValueError, match="encoder must be None or a callable"):
        EmbeddingRouter(encoder="not-callable")
    with pytest.raises(ValueError, match="embedding_cache must be None or a mapping"):
        EmbeddingRouter(embedding_cache=["not", "a", "mapping"])


def test_fit_input_and_target_validation():
    router = EmbeddingRouter(encoder=synthetic_encoder)
    with pytest.raises(ValueError, match="pandas DataFrame"):
        router.fit([])
    with pytest.raises(ValueError, match="correct_pro"):
        router.fit(synthetic_rows().drop(columns=["correct_pro"]))
    with pytest.raises(ValueError, match="empty training set"):
        router.fit(synthetic_rows().iloc[0:0])

    rows = synthetic_rows()
    rows["correct_flash"] = rows["correct_flash"].astype(object)
    rows.loc[1, "correct_flash"] = np.nan
    with pytest.raises(ValueError, match="Missing correctness target"):
        EmbeddingRouter(encoder=synthetic_encoder).fit(rows)

    rows2 = synthetic_rows()
    rows2["correct_local"] = rows2["correct_local"].astype(object)
    rows2.loc[0, "correct_local"] = 2
    with pytest.raises(ValueError, match="boolean or 0/1"):
        EmbeddingRouter(encoder=synthetic_encoder).fit(rows2)


@pytest.mark.parametrize("bad_value", [np.nan, np.inf, -np.inf])
def test_non_finite_embeddings_are_rejected(bad_value):
    def bad_encoder(questions):
        arr = synthetic_encoder(questions)
        arr[0, 0] = bad_value
        return arr

    with pytest.raises(ValueError, match="finite values"):
        EmbeddingRouter(encoder=bad_encoder).fit(synthetic_rows())


def test_wrong_embedding_dims_and_shapes_are_rejected():
    def encoder_1d(questions):
        return np.ones(len(questions), dtype=np.float64)

    with pytest.raises(ValueError, match="must be 2D"):
        EmbeddingRouter(encoder=encoder_1d).fit(synthetic_rows())

    def wrong_row_count(questions):
        return np.ones((len(questions) + 1, 6), dtype=np.float64)

    with pytest.raises(ValueError, match="rows for"):
        EmbeddingRouter(encoder=wrong_row_count).fit(synthetic_rows())

    router = EmbeddingRouter(encoder=synthetic_encoder).fit(synthetic_rows())
    # Swap encoder to a mismatched dimension at inference time.
    router.encoder = lambda qs: np.ones((len(qs), 4), dtype=np.float64)
    with pytest.raises(ValueError, match="Expected embedding dimension 6, got 4"):
        router.predict_proba(["Calculate 5 + 5."])


def test_unfitted_and_empty_or_invalid_questions(tmp_path):
    unfitted = EmbeddingRouter(encoder=synthetic_encoder)
    with pytest.raises(RuntimeError, match="must be fitted"):
        unfitted.predict_proba(["Calculate 2 + 2."])
    with pytest.raises(RuntimeError, match="must be fitted"):
        unfitted.save(tmp_path / "unfitted.joblib")

    router = EmbeddingRouter(encoder=synthetic_encoder).fit(synthetic_rows())
    with pytest.raises(ValueError, match="sequence of nonempty strings"):
        router.predict_proba("Calculate 2 + 2.")
    with pytest.raises(ValueError, match="sequence of nonempty strings"):
        router.predict_proba(["   "])
    with pytest.raises(ValueError, match="sequence of nonempty strings"):
        router.predict_proba([""])

    empty_scores = router.predict_proba([])
    assert empty_scores.shape == (0, 3)
    assert empty_scores.dtype == float
    assert router.route([], threshold=0.5) == []


@pytest.mark.parametrize("head", HEADS)
@pytest.mark.parametrize("use_manual_features", [False, True])
def test_all_heads_and_manual_features_fit_and_predict(head, use_manual_features):
    rows = synthetic_rows()
    router = EmbeddingRouter(
        head=head,
        use_manual_features=use_manual_features,
        encoder=synthetic_encoder,
        hidden_dim=16,
        mlp_max_iter=300,
        n_neighbors=5,
        random_state=42,
    ).fit(rows)

    if use_manual_features:
        assert router.scaler_ is not None
        assert router.scaler_.n_features_in_ == len(FEATURE_COLUMNS) == 22
    else:
        assert router.scaler_ is None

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
    # Easy -> local highest; medium -> flash > local; hard -> pro > local.
    assert scores[0, 0] > scores[0, 1]
    assert scores[1, 1] > scores[1, 0]
    assert scores[2, 2] > scores[2, 0]


def test_knn_clamps_n_neighbors_to_train_size():
    rows = synthetic_rows()
    # n_neighbors (99) > n_train_samples (18) must be safely clamped to 18.
    router = EmbeddingRouter(
        head="knn",
        n_neighbors=99,
        encoder=synthetic_encoder,
    ).fit(rows)
    for tier in TIERS:
        assert router.estimators_[tier].n_neighbors == len(rows)
    scores = router.predict_proba(["Calculate 5 + 5."])
    assert scores.shape == (1, 3)
    assert np.all((scores >= 0.0) & (scores <= 1.0))


@pytest.mark.parametrize("head", HEADS)
def test_single_class_tier_targets_return_constant_probabilities(head):
    rows = synthetic_rows()
    rows["correct_local"] = 1
    rows["correct_flash"] = 0
    # Leave correct_pro with both classes to test mixed constant + fitted estimators.
    router = EmbeddingRouter(
        head=head,
        encoder=synthetic_encoder,
        hidden_dim=16,
        mlp_max_iter=300,
        n_neighbors=5,
        random_state=42,
    ).fit(rows)

    scores = router.predict_proba(["An unseen question.", "Chứng minh tam giác ABC cân."])
    assert scores.shape == (2, 3)
    assert np.all(scores[:, 0] == 1.0)
    assert np.all(scores[:, 1] == 0.0)
    assert np.all((scores[:, 2] >= 0.0) & (scores[:, 2] <= 1.0))


def test_route_cheapest_eligible_tier_and_pro_fallback():
    rows = synthetic_rows()
    router = EmbeddingRouter(
        head="logreg",
        C=5.0,
        encoder=synthetic_encoder,
        random_state=42,
    ).fit(rows)
    queries = [
        "Calculate 2 + 2.",
        "Solve the quadratic equation x^2 - 5x + 6 = 0.",
        "Chứng minh tam giác ABC cân tại A.",
    ]

    assert router.route(queries, threshold=0.5) == [0, 1, 2]
    assert router.route(queries, threshold=1.0) == [2, 2, 2]
    assert router.route(queries, threshold=0.0) == [0, 0, 0]


def test_embedding_cache_and_load_embedding_cache(tmp_path):
    rows = synthetic_rows()
    questions = rows["question"].tolist()
    matrix = synthetic_encoder(questions)

    npy_path = tmp_path / "emb.npy"
    ids_json = tmp_path / "ids.json"
    ids_txt = tmp_path / "ids.txt"
    np.save(npy_path, matrix)
    ids_json.write_text(json.dumps(questions, ensure_ascii=False), encoding="utf-8")
    ids_txt.write_text("\n".join(questions) + "\n", encoding="utf-8")

    cache_json = load_embedding_cache(npy_path, ids_json)
    cache_txt = load_embedding_cache(npy_path, ids_txt)
    assert len(cache_json) == len(questions)
    assert set(cache_json) == set(cache_txt)

    # Pure cache lookup with encoder=None works for cached questions.
    router = EmbeddingRouter(head="logreg", embedding_cache=cache_json).fit(rows)
    scores = router.predict_proba(questions[:3])
    assert scores.shape == (3, 3)

    # Uncached question with encoder=None raises RuntimeError.
    with pytest.raises(RuntimeError, match="No encoder provided"):
        router.predict_proba(["Brand new unseen question"])


@pytest.mark.parametrize("head", HEADS)
@pytest.mark.parametrize("use_manual_features", [False, True])
def test_save_and_load_roundtrip_parity(tmp_path, head, use_manual_features):
    rows = synthetic_rows()
    rows["correct_local"] = True  # Also verify constant-tier serialization.
    # Use a local lambda encoder to verify save() never tries to pickle the encoder.
    local_encoder = lambda qs: synthetic_encoder(qs)
    router = EmbeddingRouter(
        head=head,
        use_manual_features=use_manual_features,
        encoder=local_encoder,
        C=1.5,
        hidden_dim=16,
        mlp_max_iter=300,
        n_neighbors=5,
        random_state=42,
    ).fit(rows)

    artifact = tmp_path / "nested" / f"embed_{head}_{int(use_manual_features)}.joblib"
    saved_path = router.save(artifact)
    assert saved_path == artifact
    assert artifact.exists()

    loaded = EmbeddingRouter.load(artifact, encoder=local_encoder)
    assert isinstance(loaded, EmbeddingRouter)
    assert loaded.head == router.head
    assert loaded.use_manual_features == router.use_manual_features
    assert loaded.embedding_dim_ == router.embedding_dim_

    queries = [
        "Calculate 2 + 2.",
        "Solve the quadratic equation x^2 - 5x + 6 = 0.",
        "Chứng minh tam giác ABC cân tại A.",
    ]
    np.testing.assert_allclose(
        router.predict_proba(queries),
        loaded.predict_proba(queries),
        rtol=0,
        atol=0,
    )
    assert router.route(queries, threshold=0.5) == loaded.route(queries, threshold=0.5)

    # Invalid artifact payload raises TypeError.
    bad_path = tmp_path / "bad.joblib"
    joblib.dump({"not": "a router"}, bad_path)
    with pytest.raises(TypeError, match="Expected an EmbeddingRouter artifact"):
        EmbeddingRouter.load(bad_path)


@pytest.mark.parametrize("bad_cal", ["platt", "temperature", "", 123, True])
def test_invalid_calibration_is_rejected(bad_cal):
    with pytest.raises(ValueError, match="calibration must be one of"):
        EmbeddingRouter(head="mlp", calibration=bad_cal)


@pytest.mark.parametrize("bad_cv", [0, 1, -2, True, False, 2.5, "3", None])
def test_invalid_calibration_cv_is_rejected(bad_cv):
    with pytest.raises(ValueError, match="calibration_cv must be an integer >= 2"):
        EmbeddingRouter(head="mlp", calibration="sigmoid", calibration_cv=bad_cv)


@pytest.mark.parametrize("calibration", ["sigmoid", "isotonic"])
@pytest.mark.parametrize("head", HEADS)
def test_calibrated_heads_fit_and_predict(calibration, head):
    rows = synthetic_rows()
    router = EmbeddingRouter(
        head=head,
        encoder=synthetic_encoder,
        hidden_dim=16,
        mlp_max_iter=300,
        n_neighbors=15,
        calibration=calibration,
        calibration_cv=3,
        random_state=42,
    ).fit(rows)

    for tier in TIERS:
        est = router.estimators_[tier]
        assert isinstance(est, CalibratedClassifierCV)
        assert est.method == calibration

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
    assert scores[0, 0] > scores[0, 1]
    assert scores[1, 1] > scores[1, 0]
    assert scores[2, 2] > scores[2, 0]


@pytest.mark.parametrize("calibration", ["sigmoid", "isotonic"])
def test_calibration_minority_class_fallback_and_cv_clamp(calibration):
    rows = synthetic_rows()
    # Only 1 negative sample on pro -> must fall back to uncalibrated base estimator.
    rows["correct_pro"] = True
    rows.loc[0, "correct_pro"] = False
    # Exactly 2 negative samples on flash with calibration_cv=5 -> must clamp cv=2.
    rows["correct_flash"] = True
    rows.loc[[0, 1], "correct_flash"] = False

    router = EmbeddingRouter(
        head="mlp",
        encoder=synthetic_encoder,
        hidden_dim=16,
        mlp_max_iter=300,
        calibration=calibration,
        calibration_cv=5,
        random_state=42,
    ).fit(rows)

    assert isinstance(router.estimators_["local"], CalibratedClassifierCV)
    assert router.estimators_["local"].cv.n_splits == 5
    assert router.estimators_["local"].cv.shuffle is True
    assert isinstance(router.estimators_["flash"], CalibratedClassifierCV)
    assert router.estimators_["flash"].cv.n_splits == 2
    assert not isinstance(router.estimators_["pro"], CalibratedClassifierCV)

    scores = router.predict_proba(["Calculate 2 + 2.", "Chứng minh tam giác ABC cân."])
    assert scores.shape == (2, 3)
    assert np.all(np.isfinite(scores))
    assert np.all((scores >= 0.0) & (scores <= 1.0))


@pytest.mark.parametrize("calibration", ["sigmoid", "isotonic"])
def test_calibration_save_and_load_roundtrip(tmp_path, calibration):
    rows = synthetic_rows()
    local_encoder = lambda qs: synthetic_encoder(qs)
    router = EmbeddingRouter(
        head="mlp",
        encoder=local_encoder,
        hidden_dim=16,
        mlp_max_iter=300,
        calibration=calibration,
        calibration_cv=4,
        random_state=42,
    ).fit(rows)

    artifact = tmp_path / f"embed_mlp_{calibration}.joblib"
    router.save(artifact)
    loaded = EmbeddingRouter.load(artifact, encoder=local_encoder)

    assert loaded.calibration == calibration
    assert loaded.calibration_cv == 4
    assert isinstance(loaded.estimators_["local"], CalibratedClassifierCV)

    queries = [
        "Calculate 2 + 2.",
        "Solve the quadratic equation x^2 - 5x + 6 = 0.",
        "Chứng minh tam giác ABC cân tại A.",
    ]
    np.testing.assert_allclose(
        router.predict_proba(queries),
        loaded.predict_proba(queries),
        rtol=0,
        atol=0,
    )


def test_load_legacy_artifact_without_calibration_keys_defaults(tmp_path):
    rows = synthetic_rows()
    local_encoder = lambda qs: synthetic_encoder(qs)
    router = EmbeddingRouter(
        head="mlp",
        encoder=local_encoder,
        hidden_dim=16,
        mlp_max_iter=300,
        random_state=42,
    ).fit(rows)

    artifact = tmp_path / "legacy_embed.joblib"
    router.save(artifact)

    # Simulate an older artifact saved before calibration / calibration_cv existed.
    payload = joblib.load(artifact)
    payload["config"].pop("calibration", None)
    payload["config"].pop("calibration_cv", None)
    joblib.dump(payload, artifact)

    loaded = EmbeddingRouter.load(artifact, encoder=local_encoder)
    assert loaded.calibration is None
    assert loaded.calibration_cv == 3
    np.testing.assert_allclose(
        router.predict_proba(["Calculate 2 + 2."]),
        loaded.predict_proba(["Calculate 2 + 2."]),
        rtol=0,
        atol=0,
    )
