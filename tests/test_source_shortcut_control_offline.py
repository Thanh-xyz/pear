"""Synthetic-only, fitted source shortcut intervention contract."""
import hashlib
import json
import pickle
from collections import Counter

import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression

from eval.feature_ablation import run_embedding_feature_ablation
from examples.source_shortcut_control_offline import (
    digest, make_fixture, run_example, source_intervention_features, write_artifacts,
)


def test_fixture_disjoint_and_only_source_changes():
    run = run_example()
    fixture = run["fixture"]
    train, evaluation = pd.DataFrame(fixture["train"]), pd.DataFrame(fixture["eval"])
    for column in ("id", "group_id", "question"):
        assert set(train[column]).isdisjoint(evaluation[column])
    assert train.target.str.startswith("toy_class_").all()
    pd.testing.assert_frame_equal(evaluation.drop(columns="source"),
                                  run["permuted_eval"].drop(columns="source"))
    assert Counter(evaluation.source) == Counter(run["permuted_eval"].source)
    assert (evaluation.source != run["permuted_eval"].source).all()
    assert run["report"]["fixture_sha256"] == digest(fixture)
    assert run["report"]["eval_ids_before"] == run["report"]["eval_ids_after"]
    assert run["report"]["eval_invariants_sha256"] == run["report"]["permuted_eval_invariants_sha256"]


def test_real_fit_once_and_paired_sensitivity(monkeypatch):
    fits = []
    original_fit = LogisticRegression.fit

    def record(self, X, y, **kwargs):
        fits.append((np.array(X, copy=True), list(y)))
        return original_fit(self, X, y, **kwargs)

    monkeypatch.setattr(LogisticRegression, "fit", record)
    run = run_example()
    assert len(fits) == 3
    train = pd.DataFrame(run["fixture"]["train"])
    paired = run["paired"]
    assert len(paired) == 24 and not paired.duplicated(["variant", "id"]).any()
    for name, variant in run["ablation"].variants.items():
        assert isinstance(variant.head, LogisticRegression)
        assert variant.head.fit_calls_ == 1
        assert variant.head.n_iter_.max() < variant.head.max_iter
        np.testing.assert_array_equal(variant.head.fit_X_, variant.train_features)
        np.testing.assert_array_equal(variant.head.fit_y_, train.target)
        rows = paired[paired.variant == name]
        assert rows.id.tolist() == run["report"]["eval_ids_before"]
        np.testing.assert_array_equal(rows.delta_correct,
            rows.correct_after.astype(int) - rows.correct_before.astype(int))
        metric = next(m for m in run["report"]["metrics"] if m["variant"] == name)
        assert metric["fit_ids"] == train.id.tolist()
        assert metric["delta_accuracy"] == rows.delta_correct.mean()
        if not variant.diagnostic_only:
            np.testing.assert_array_equal(variant.eval_features, run["intervened_features"][name])
            assert not rows.changed.any()
            assert metric["accuracy_before"] == metric["accuracy_after"] == 0.5
        else:
            width = len(run["ablation"].source_vocabulary)
            np.testing.assert_array_equal(variant.eval_features[:, :-width],
                                          run["intervened_features"][name][:, :-width])
            assert rows.changed.all()
            assert metric["accuracy_before"] == 1.0
            assert metric["accuracy_after"] == 0.0
    assert run["report"]["fitted_state_unchanged"]


def test_unseen_source_uses_frozen_vocabulary_without_mutation():
    run = run_example()
    ablation = run["ablation"]
    evaluation = pd.DataFrame(run["fixture"]["eval"])
    frozen = pickle.dumps(ablation)
    matrices = source_intervention_features(ablation, evaluation, ["unseen"] * len(evaluation))
    np.testing.assert_array_equal(matrices["embedding_manual_source"][:, -2:], np.zeros((8, 2)))
    assert ablation.source_vocabulary == ("toy_source_0", "toy_source_1")
    assert pickle.dumps(ablation) == frozen
    # Independently check parity against the actual shared module's unseen handling.
    train, _, embeddings = make_fixture()
    shared = run_embedding_feature_ablation(train, evaluation.assign(source="unseen"),
        embeddings, target_col="target", evaluator=lambda *args: {})
    np.testing.assert_array_equal(shared.variants["embedding_manual_source"].eval_features,
                                  matrices["embedding_manual_source"])


@pytest.mark.parametrize("missing", [None, "", "  ", float("nan"), 17])
def test_missing_source_rejected_like_shared_module(missing):
    run = run_example()
    train, evaluation, embeddings = make_fixture()
    sources = evaluation.source.tolist()
    sources[0] = missing
    with pytest.raises(ValueError, match="nonempty strings"):
        source_intervention_features(run["ablation"], evaluation, sources)
    with pytest.raises(ValueError, match="nonempty strings"):
        run_embedding_feature_ablation(train, evaluation.assign(source=sources), embeddings,
            target_col="target", evaluator=lambda *args: {})
    with pytest.raises(ValueError):
        source_intervention_features(run["ablation"], evaluation, sources[:-1])


def test_missing_source_column_rejected_by_shared_module():
    train, evaluation, embeddings = make_fixture()
    with pytest.raises(ValueError, match="source"):
        run_embedding_feature_ablation(train, evaluation.drop(columns="source"), embeddings,
            target_col="target", evaluator=lambda *args: {})


def test_reproducible_export_and_hashes(tmp_path):
    first, second = run_example(), run_example()
    assert first["report"] == second["report"]
    pd.testing.assert_frame_equal(first["paired"], second["paired"])
    manifest = write_artifacts(tmp_path, first)
    assert json.loads((tmp_path / "manifest.json").read_text()) == manifest
    for name, expected in manifest.items():
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == expected
    rows = json.loads((tmp_path / "paired.json").read_text())
    assert digest(rows) == first["report"]["paired_sha256"]
    assert len(pd.read_csv(tmp_path / "paired.csv")) == 24
    assert first["report"]["usage"] is None and first["report"]["cost_usd"] is None
