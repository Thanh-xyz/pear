"""Synthetic regression of independent row/mapping permutations through public API."""
from itertools import product

import numpy as np
import pandas as pd
import pytest

from examples.feature_row_alignment_offline import (
    ATOL, SEED, VARIANTS, align, make_fixture, run_example,
)


@pytest.fixture(scope="module")
def run():
    return run_example()


def test_fixture_is_id_sensitive_and_synthetic():
    train, evaluation, mapping = make_fixture()
    ids = train.id.tolist() + evaluation.id.tolist()
    assert all(isinstance(key, str) and key.startswith("0") for key in ids)
    assert list(mapping) == ids[::-1]
    assert train.index.tolist() != list(range(len(train)))
    assert evaluation.index.tolist() != list(range(len(evaluation)))
    assert set(train.index) & set(evaluation.index)  # pandas index cannot be a join key
    assert set(train.id).isdisjoint(evaluation.id)
    assert set(train.group_id).isdisjoint(evaluation.group_id)
    assert "target" not in evaluation
    assert len({tuple(vector) for vector in mapping.values()}) == len(ids)


@pytest.mark.parametrize("case_index,flags", list(enumerate(product((False, True), repeat=3))))
def test_independent_permutations_preserve_features_predictions(run, case_index, flags):
    train, evaluation, mapping = make_fixture()
    case = run["cases"][case_index]
    assert (case["train"].id.tolist() != train.id.tolist()) == flags[0]
    assert (case["evaluation"].id.tolist() != evaluation.id.tolist()) == flags[1]
    assert (list(case["mapping"]) != list(mapping)) == flags[2]
    assert tuple(case["result"].variants) == VARIANTS
    for name in VARIANTS:
        actual, ref = case["result"].variants[name], run["baseline"].variants[name]
        assert actual.head.random_state == SEED
        assert actual.feature_names == ref.feature_names
        for frame, matrix, base_frame, reference in (
            (case["train"], actual.train_features, train, ref.train_features),
            (case["evaluation"], actual.eval_features, evaluation, ref.eval_features),
        ):
            np.testing.assert_array_equal(matrix[:, :3], [mapping[key] for key in frame.id])
            np.testing.assert_allclose(align(frame, matrix), align(base_frame, reference), atol=ATOL, rtol=0)
            pd.testing.assert_frame_equal(
                align(frame, actual.head.predict(matrix)),
                align(base_frame, ref.head.predict(reference)))
            np.testing.assert_allclose(
                align(frame, actual.head.predict_proba(matrix)),
                align(base_frame, ref.head.predict_proba(reference)), atol=ATOL, rtol=0)


def test_negative_control_exposes_wrong_id_join(run):
    assert run["report"]["conditions"] == 8
    assert run["report"]["variant_comparisons"] == 24
    for witness in run["report"]["negative_control"]:
        assert len(witness["wrong_feature_ids"]) == 4
    assert run["report"]["inputs_unchanged"]


def test_positional_production_mutant_is_rejected(monkeypatch):
    # Mutation sensitivity, without editing the production module on disk.
    monkeypatch.setattr("eval.feature_ablation._embedding_rows",
                        lambda ids, mapping: np.asarray(list(mapping.values()), dtype=float))
    with pytest.raises(AssertionError):
        run_example()


def test_deterministic_report(run):
    assert run_example()["report"] == run["report"]
