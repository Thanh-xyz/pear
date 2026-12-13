"""Embedding-based router with pluggable heads and optional manual question features."""
from __future__ import annotations

from collections.abc import Callable, Mapping
import json
import math
from numbers import Integral, Real
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold
from sklearn.neighbors import KNeighborsClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler

from src.features import extract_question_features
from src.routers.base import Router

TIERS = ("local", "flash", "pro")
TARGET_COLUMNS = tuple("correct_" + tier for tier in TIERS)
HEADS = ("logreg", "mlp", "knn")
KNN_WEIGHTS = ("uniform", "distance")
CALIBRATIONS = (None, "sigmoid", "isotonic")


def _question_list(questions):
    if isinstance(questions, (str, bytes)):
        raise ValueError("Questions must be a sequence of nonempty strings")
    try:
        values = list(questions)
    except TypeError as error:
        raise ValueError("Questions must be a sequence of nonempty strings") from error
    if any(not isinstance(value, str) or not value.strip() for value in values):
        raise ValueError("Questions must be a sequence of nonempty strings")
    return values


def _binary_targets(series, column):
    values = []
    for index, value in enumerate(series.tolist()):
        if pd.isna(value):
            raise ValueError(f"Missing correctness target in {column} at row {index}")
        if isinstance(value, (bool, np.bool_)):
            values.append(int(value))
        elif (
            isinstance(value, Real)
            and not isinstance(value, (bool, np.bool_))
            and np.isfinite(value)
            and value in (0, 1)
        ):
            values.append(int(value))
        else:
            raise ValueError(f"Correctness targets in {column} must be boolean or 0/1")
    return np.asarray(values, dtype=np.int8)


def _validate_numeric_array(array, expected_ndim, context):
    raw = np.asarray(array)
    if raw.dtype == np.bool_ or not np.issubdtype(raw.dtype, np.number):
        raise ValueError(f"{context} must be a numeric array")
    arr = raw.astype(np.float64, copy=False)
    if arr.ndim != expected_ndim:
        raise ValueError(f"{context} must be {expected_ndim}D, got shape {arr.shape}")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{context} must contain only finite values")
    return arr


def _l2_normalize(matrix):
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    safe_norms = np.where(norms > 0.0, norms, 1.0)
    return matrix / safe_norms


def load_embedding_cache(npy_path, ids_path) -> dict[str, np.ndarray]:
    """Load a precomputed embedding matrix (.npy) and matching key list into a dict.

    Supports ``ids_path`` in ``.json`` (JSON list of strings), ``.npy`` (1D string array),
    or line-delimited text formats (one key per line). Never accesses the network.
    """
    embeddings_path = Path(npy_path)
    keys_path = Path(ids_path)

    matrix = _validate_numeric_array(
        np.load(embeddings_path, allow_pickle=False),
        expected_ndim=2,
        context="Cached embeddings",
    )
    if matrix.shape[1] < 1:
        raise ValueError("Cached embeddings must have at least one dimension")

    suffix = keys_path.suffix.lower()
    if suffix == ".json":
        keys = json.loads(keys_path.read_text(encoding="utf-8"))
        if not isinstance(keys, list):
            raise ValueError("JSON ids_path must contain a list of strings")
    elif suffix == ".npy":
        keys = np.load(keys_path, allow_pickle=False).tolist()
        if not isinstance(keys, list):
            raise ValueError("NumPy ids_path must contain a 1D array of strings")
    else:
        keys = keys_path.read_text(encoding="utf-8").splitlines()

    if any(not isinstance(key, str) or not key.strip() for key in keys):
        raise ValueError("Every embedding cache key must be a nonempty string")
    if len(keys) != matrix.shape[0]:
        raise ValueError(
            f"Embedding row count ({matrix.shape[0]}) does not match key count ({len(keys)})"
        )
    if len(set(keys)) != len(keys):
        raise ValueError("Embedding cache keys must be unique")

    return {key: matrix[idx].copy() for idx, key in enumerate(keys)}


class EmbeddingRouter(Router):
    """Independent per-tier binary router over sentence embeddings (+ optional manual features).

    Supports three classification heads (``logreg``, ``mlp``, ``knn``). When
    ``use_manual_features=True``, L2-normalized embeddings are horizontally concatenated
    with ``StandardScaler``-standardized 22 text features from
    ``src.features.extract_question_features``.

    Embeddings are obtained strictly from ``embedding_cache`` and/or the injected
    ``encoder`` callable; importing or running this class never downloads model weights.
    """

    def __init__(
        self,
        head: str = "logreg",
        use_manual_features: bool = False,
        encoder: Callable[[list[str]], np.ndarray] | None = None,
        embedding_cache: Mapping[str, np.ndarray] | None = None,
        C: float = 1.0,
        class_weight: str | None = None,
        hidden_dim: int = 128,
        mlp_alpha: float = 1e-4,
        mlp_max_iter: int = 500,
        n_neighbors: int = 15,
        knn_weights: str = "distance",
        calibration: str | None = None,
        calibration_cv: int = 3,
        random_state: int = 42,
        model_name: str | None = None,
    ):
        if head not in HEADS:
            raise ValueError(f"head must be one of {HEADS}, got {head!r}")
        if not isinstance(use_manual_features, (bool, np.bool_)):
            raise ValueError("use_manual_features must be a boolean")
        if encoder is not None and not callable(encoder):
            raise ValueError("encoder must be None or a callable")
        if embedding_cache is not None and not isinstance(embedding_cache, Mapping):
            raise ValueError("embedding_cache must be None or a mapping")
        if (
            isinstance(C, (bool, np.bool_))
            or not isinstance(C, Real)
            or not math.isfinite(C)
            or C <= 0
        ):
            raise ValueError("C must be a positive finite number")
        if class_weight not in (None, "balanced"):
            raise ValueError("class_weight must be None or 'balanced'")
        if (
            isinstance(hidden_dim, (bool, np.bool_))
            or not isinstance(hidden_dim, Integral)
            or hidden_dim < 1
        ):
            raise ValueError("hidden_dim must be a positive integer")
        if (
            isinstance(mlp_alpha, (bool, np.bool_))
            or not isinstance(mlp_alpha, Real)
            or not math.isfinite(mlp_alpha)
            or mlp_alpha < 0
        ):
            raise ValueError("mlp_alpha must be a non-negative finite number")
        if (
            isinstance(mlp_max_iter, (bool, np.bool_))
            or not isinstance(mlp_max_iter, Integral)
            or mlp_max_iter < 1
        ):
            raise ValueError("mlp_max_iter must be a positive integer")
        if (
            isinstance(n_neighbors, (bool, np.bool_))
            or not isinstance(n_neighbors, Integral)
            or n_neighbors < 1
        ):
            raise ValueError("n_neighbors must be a positive integer")
        if knn_weights not in KNN_WEIGHTS:
            raise ValueError(f"knn_weights must be one of {KNN_WEIGHTS}, got {knn_weights!r}")
        if calibration not in CALIBRATIONS:
            raise ValueError(f"calibration must be one of {CALIBRATIONS}, got {calibration!r}")
        if (
            isinstance(calibration_cv, (bool, np.bool_))
            or not isinstance(calibration_cv, Integral)
            or calibration_cv < 2
        ):
            raise ValueError("calibration_cv must be an integer >= 2")
        if isinstance(random_state, (bool, np.bool_)) or not isinstance(random_state, Integral):
            raise ValueError("random_state must be an integer")
        if model_name is not None and (not isinstance(model_name, str) or not model_name.strip()):
            raise ValueError("model_name must be None or a nonempty string")

        self.head = head
        self.use_manual_features = bool(use_manual_features)
        self.encoder = encoder
        self.embedding_cache = dict(embedding_cache) if embedding_cache is not None else None
        self.C = float(C)
        self.class_weight = class_weight
        self.hidden_dim = int(hidden_dim)
        self.mlp_alpha = float(mlp_alpha)
        self.mlp_max_iter = int(mlp_max_iter)
        self.n_neighbors = int(n_neighbors)
        self.knn_weights = knn_weights
        self.calibration = calibration
        self.calibration_cv = int(calibration_cv)
        self.random_state = int(random_state)
        self.model_name = model_name

        self.estimators_ = None
        self.scaler_ = None
        self.embedding_dim_ = None

    def encode_or_lookup(self, questions, *, check_dim: bool = True) -> np.ndarray:
        """Resolve embeddings for ``questions`` via ``embedding_cache`` and/or ``encoder``."""
        questions = _question_list(questions)
        if not questions:
            dim = self.embedding_dim_ if self.embedding_dim_ is not None else 0
            return np.empty((0, dim), dtype=np.float64)

        cache = self.embedding_cache or {}
        resolved: list[np.ndarray | None] = [None] * len(questions)
        missing_indices: list[int] = []
        missing_questions: list[str] = []

        for idx, text in enumerate(questions):
            if text in cache:
                vec = _validate_numeric_array(
                    cache[text],
                    expected_ndim=1,
                    context=f"Cached embedding for question index {idx}",
                )
                if vec.shape[0] < 1:
                    raise ValueError("Embedding dimension must be at least 1")
                resolved[idx] = vec
            else:
                missing_indices.append(idx)
                missing_questions.append(text)

        if missing_questions:
            if self.encoder is None:
                raise RuntimeError(
                    "No encoder provided and one or more questions were not found in embedding_cache"
                )
            encoded = _validate_numeric_array(
                self.encoder(missing_questions),
                expected_ndim=2,
                context="Encoded embeddings",
            )
            if encoded.shape[0] != len(missing_questions):
                raise ValueError(
                    f"Encoder returned {encoded.shape[0]} rows for {len(missing_questions)} questions"
                )
            if encoded.shape[1] < 1:
                raise ValueError("Embedding dimension must be at least 1")
            for idx, vec in zip(missing_indices, encoded):
                resolved[idx] = vec

        dims = {vec.shape[0] for vec in resolved if vec is not None}
        if len(dims) != 1:
            raise ValueError(f"Inconsistent embedding dimensions across batch: {sorted(dims)}")
        dim = dims.pop()
        if check_dim and self.embedding_dim_ is not None and dim != self.embedding_dim_:
            raise ValueError(
                f"Expected embedding dimension {self.embedding_dim_}, got {dim}"
            )

        return np.vstack(resolved).astype(np.float64, copy=False)

    def _build_features(self, questions) -> np.ndarray:
        embeddings = self.encode_or_lookup(questions, check_dim=True)
        norm_embeddings = _l2_normalize(embeddings)

        if not self.use_manual_features:
            return norm_embeddings

        if self.scaler_ is None:
            raise RuntimeError("Manual feature scaler is not fitted")
        manual_raw = extract_question_features(questions).to_numpy(dtype=np.float64, copy=False)
        manual_scaled = self.scaler_.transform(manual_raw)
        return np.hstack([norm_embeddings, manual_scaled])

    def _build_estimator(self, n_train_samples: int):
        if self.head == "logreg":
            return LogisticRegression(
                C=self.C,
                class_weight=self.class_weight,
                max_iter=1000,
                random_state=self.random_state,
            )
        if self.head == "mlp":
            return MLPClassifier(
                hidden_layer_sizes=(self.hidden_dim,),
                alpha=self.mlp_alpha,
                max_iter=self.mlp_max_iter,
                random_state=self.random_state,
            )
        if self.head == "knn":
            effective_k = min(self.n_neighbors, n_train_samples)
            return KNeighborsClassifier(
                n_neighbors=effective_k,
                weights=self.knn_weights,
            )
        raise ValueError(f"Unsupported head: {self.head!r}")

    def fit(self, train_rows):
        if not isinstance(train_rows, pd.DataFrame):
            raise ValueError("train_rows must be a pandas DataFrame")
        required = {"question", *TARGET_COLUMNS}
        missing = sorted(required - set(train_rows.columns))
        if missing:
            raise ValueError("Missing training columns: " + ", ".join(missing))
        if train_rows.empty:
            raise ValueError("Cannot fit the router on an empty training set")

        questions = _question_list(train_rows["question"].tolist())
        targets = {
            tier: _binary_targets(train_rows[target_column], target_column)
            for tier, target_column in zip(TIERS, TARGET_COLUMNS)
        }

        embeddings = self.encode_or_lookup(questions, check_dim=False)
        embedding_dim = int(embeddings.shape[1])

        norm_embeddings = _l2_normalize(embeddings)
        if self.use_manual_features:
            manual_raw = extract_question_features(questions).to_numpy(dtype=np.float64, copy=False)
            scaler = StandardScaler()
            manual_scaled = scaler.fit_transform(manual_raw)
            features = np.hstack([norm_embeddings, manual_scaled])
        else:
            scaler = None
            features = norm_embeddings

        n_train_samples = features.shape[0]
        estimators = {}
        for tier in TIERS:
            target = targets[tier]
            unique_classes, class_counts = np.unique(target, return_counts=True)
            if unique_classes.size == 1:
                estimators[tier] = float(unique_classes[0])
                continue
            minority_count = int(class_counts.min())
            if self.calibration is not None and minority_count >= 2:
                cv = min(self.calibration_cv, minority_count)
                inner_train_samples = max(1, n_train_samples - ((n_train_samples + cv - 1) // cv))
                base_est = self._build_estimator(inner_train_samples)
                cv_splitter = StratifiedKFold(
                    n_splits=cv,
                    shuffle=True,
                    random_state=self.random_state,
                )
                estimator = CalibratedClassifierCV(
                    estimator=base_est,
                    method=self.calibration,
                    cv=cv_splitter,
                )
            else:
                estimator = self._build_estimator(n_train_samples)
            estimator.fit(features, target)
            estimators[tier] = estimator

        self.embedding_dim_ = embedding_dim
        self.scaler_ = scaler
        self.estimators_ = estimators
        return self

    def predict_proba(self, questions):
        if self.estimators_ is None or self.embedding_dim_ is None:
            raise RuntimeError("EmbeddingRouter must be fitted before prediction")
        questions = _question_list(questions)
        if not questions:
            return np.empty((0, len(TIERS)), dtype=float)

        features = self._build_features(questions)
        scores = []
        for tier in TIERS:
            estimator = self.estimators_[tier]
            if isinstance(estimator, float):
                scores.append(np.full(len(questions), estimator, dtype=float))
            else:
                probabilities = estimator.predict_proba(features)
                positive = np.flatnonzero(estimator.classes_ == 1)
                if positive.size:
                    tier_scores = np.clip(probabilities[:, positive[0]], 0.0, 1.0)
                else:
                    tier_scores = np.zeros(len(questions), dtype=float)
                scores.append(tier_scores)
        return np.column_stack(scores).astype(float, copy=False)

    def save(self, path):
        if self.estimators_ is None or self.embedding_dim_ is None:
            raise RuntimeError("EmbeddingRouter must be fitted before saving")
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "artifact_type": "EmbeddingRouter",
            "config": {
                "head": self.head,
                "use_manual_features": self.use_manual_features,
                "C": self.C,
                "class_weight": self.class_weight,
                "hidden_dim": self.hidden_dim,
                "mlp_alpha": self.mlp_alpha,
                "mlp_max_iter": self.mlp_max_iter,
                "n_neighbors": self.n_neighbors,
                "knn_weights": self.knn_weights,
                "calibration": self.calibration,
                "calibration_cv": self.calibration_cv,
                "random_state": self.random_state,
                "model_name": self.model_name,
            },
            "estimators_": self.estimators_,
            "scaler_": self.scaler_,
            "embedding_dim_": self.embedding_dim_,
        }
        joblib.dump(payload, target)
        return target

    @classmethod
    def load(cls, path, encoder=None, embedding_cache=None):
        payload = joblib.load(Path(path))
        if not isinstance(payload, dict) or payload.get("artifact_type") != "EmbeddingRouter":
            raise TypeError(
                f"Expected an {cls.__name__} artifact, got {type(payload).__name__}"
            )
        router = cls(
            **payload["config"],
            encoder=encoder,
            embedding_cache=embedding_cache,
        )
        router.estimators_ = payload["estimators_"]
        router.scaler_ = payload["scaler_"]
        router.embedding_dim_ = payload["embedding_dim_"]
        return router
