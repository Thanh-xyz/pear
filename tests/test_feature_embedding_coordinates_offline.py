"""AP324 synthetic coordinate controls through the real ablation API."""
import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from examples.feature_embedding_coordinates_offline import (
    ATOL, PERMUTATION, make_fixture, run_example, write_artifacts,
)


@pytest.fixture(scope="module")
def run():
    return run_example()


def test_fixture_is_disjoint_and_coordinate_witness_is_explicit():
    train, evaluation, mapping = make_fixture()
    for column in ("id", "group_id", "question"):
        assert set(train[column]).isdisjoint(evaluation[column])
    assert sorted(PERMUTATION) == [0, 1, 2]
    assert PERMUTATION != (0, 1, 2)
    for frame in (train, evaluation):
        assert frame.target.nunique() == 2
        assert all(mapping[k][0] == -mapping[k][1] for k in frame.id)


@pytest.mark.parametrize("variant", ["embedding_only", "embedding_manual", "embedding_manual_source"])
def test_synchronized_invariance_and_one_sided_failure(run, variant):
    metrics = pd.DataFrame(run["report"]["metrics"]).query("variant == @variant").set_index("condition")
    for condition in ("original", "synchronized", "original_reordered", "synchronized_reordered"):
        assert metrics.loc[condition, "synthetic_accuracy"] == 1.0
        assert metrics.loc[condition, "changed_predictions"] == 0
        assert metrics.loc[condition, "max_probability_delta"] <= ATOL
    for condition in ("eval_only", "eval_only_reordered"):
        assert metrics.loc[condition, "changed_predictions"] == 12
        assert metrics.loc[condition, "synthetic_accuracy"] == 0.0


@pytest.mark.parametrize("condition", ["original", "synchronized", "eval_only"])
def test_row_and_mapping_order_are_id_aligned(run, condition):
    pairs = pd.DataFrame(run["paired"])
    first = pairs[pairs.condition == condition].set_index(["variant", "id"]).sort_index()
    second = pairs[pairs.condition == condition + "_reordered"].set_index(["variant", "id"]).sort_index()
    assert first.index.equals(second.index)
    assert first.prediction.equals(second.prediction)
    np.testing.assert_allclose(np.stack(first.probability), np.stack(second.probability), atol=ATOL, rtol=0)
    a = run["matrices"][condition]["embedding_only"]
    b = run["matrices"][condition + "_reordered"]["embedding_only"]
    assert a["train_ids"] != b["train_ids"] and a["eval_ids"] != b["eval_ids"]
    assert a["mapping_insertion_ids"] == b["mapping_insertion_ids"][::-1]


def test_saved_artifacts_retain_actual_blocks_ids_and_pairing(run, tmp_path):
    write_artifacts(tmp_path, run)
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    for name, digest in manifest.items():
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == digest
    saved = json.loads((tmp_path / "matrices.json").read_text())
    for condition, result in run["results"].items():
        for name, variant in result.variants.items():
            matrix = saved[condition][name]
            assert matrix["feature_names"] == list(variant.feature_names)
            np.testing.assert_array_equal(matrix["train"], variant.train_features)
            np.testing.assert_array_equal(matrix["eval"], variant.eval_features)
    assert len(json.loads((tmp_path / "paired.json").read_text())) == 216
    assert run["report"]["inputs_unchanged"]
    assert run["report"]["n_fits"] == 18
