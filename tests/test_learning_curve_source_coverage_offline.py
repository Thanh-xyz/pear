import json
import math

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import accuracy_score

from examples.learning_curve_source_coverage_offline import (
    CoverageRouter, FRACTIONS, SEED, SOURCES, build_fixture, content_hash,
    features, run_example,
)


@pytest.mark.parametrize("seed", [SEED, 7])
def test_reproducible(seed):
    assert run_example(seed=seed) == run_example(seed=seed)


def test_actual_fit_manifest_panel_and_source_totals(monkeypatch, tmp_path):
    actual = []
    original = CoverageRouter.fit

    def fit(self, rows):
        actual.append(rows.copy(deep=True))
        return original(self, rows)

    monkeypatch.setattr(CoverageRouter, "fit", fit)
    report = run_example(tmp_path)
    train, evaluation = build_fixture()
    for column in ("id", "group_id", "question"):
        assert not set(train[column]) & set(evaluation[column])
    assert not set(features(train.question).ravel()) & set(features(evaluation.question).ravel())
    assert json.loads((tmp_path / "replay.json").read_text()) == report
    assert len(pd.read_csv(tmp_path / "source_coverage.csv")) == 24
    assert len(actual) == 8
    for branch_index, (branch, result) in enumerate(report["branches"].items()):
        previous = set()
        for index, capture in enumerate(result["manifests"]):
            rows = actual[branch_index * 4 + index]
            assert capture["members"] == rows[["id", "group_id", "source"]].to_dict("records")
            assert capture["ids"] == rows.id.tolist()
            assert capture["fit_input_sha256"] == content_hash(rows.to_dict("records"))
            assert capture["n_train_rows"] == len(rows)
            assert capture["n_train_groups"] == math.ceil(FRACTIONS[index] * result["available_train_groups"])
            # Independently reconstruct the public sampler contract.
            pool = train if branch_index == 0 else train.loc[train.source.eq(SOURCES[0])]
            ordered = sorted(pool.group_id.unique())
            shuffled = [ordered[i] for i in np.random.default_rng(SEED).permutation(len(ordered))]
            assert set(rows.group_id) == set(shuffled[:capture["n_train_groups"]])
            assert previous <= set(rows.group_id)
            previous = set(rows.group_id)
            assert capture["evaluation_ids"] == evaluation.id.tolist()
            assert capture["evaluation_input_sha256"] == report["evaluation_input_sha256"]
            assert len(capture["predictions"]) == len(evaluation)
            assert capture["accuracy"] == accuracy_score(evaluation.label, capture["predictions"])
            # Independent refit: predictions/parameters are from actual learning.
            refit = CoverageRouter([]).fit(rows)
            assert refit.model.predict(features(evaluation.question)).tolist() == capture["predictions"]
            assert refit.capture["coefficients"] == capture["coefficients"]
            coverage = [r for r in report["source_coverage"]
                        if r["branch"] == branch and r["fraction"] == capture["fraction"]]
            assert {r["source"] for r in coverage} == set(SOURCES)
            assert sum(r["n_train_rows"] for r in coverage) == len(rows)
            assert sum(r["n_train_groups"] for r in coverage) == rows.group_id.nunique()
            assert sum(r["n_eval_rows"] for r in coverage) == len(evaluation)
            for row in coverage:
                source = row["source"]
                subset = rows.loc[rows.source.eq(source)]
                mask = evaluation.source.eq(source)
                assert row["n_train_rows"] == len(subset)
                assert row["n_train_groups"] == subset.group_id.nunique()
                assert row["source_seen"] == bool(len(subset))
                correct = (np.asarray(capture["predictions"])[mask] == evaluation.loc[mask, "label"]).sum()
                assert row["n_eval_correct"] == correct
                assert row["eval_accuracy"] == correct / mask.sum()


def test_discovery_and_same_source_growth_witnesses():
    report = run_example()
    discovery = report["branches"]["source_discovery"]["manifests"]
    assert [len(m["sources"]) for m in discovery] == [1, 1, 2, 3]
    assert any(m["new_sources"] for m in discovery[1:])
    control = report["branches"]["same_source_growth"]["manifests"]
    assert all(m["sources"] == [SOURCES[0]] for m in control)
    assert any(m["added_groups"] > 0 and not m["new_sources"] for m in control[1:])
    unseen = [r for r in report["source_coverage"] if not r["source_seen"]]
    assert unseen and all(r["n_eval_rows"] > 0 for r in unseen)
    assert all(r["n_train_rows"] == r["n_train_groups"] == 0 for r in unseen)
