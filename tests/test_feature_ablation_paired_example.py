"""AP107 bridge regression checks; synthetic only, no network or held-out IO."""
import hashlib
import json
import socket
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression

from eval.benchmark_paired import compare_paired_benchmarks
from examples.feature_ablation_paired_offline import (
    canonical_json, digest, make_fixture, normalize_question, run_example, write_artifacts,
)


def test_fit_members_shared_embedding_head_and_seed(monkeypatch):
    train, evaluation, embeddings = make_fixture()
    fitted = []
    original = LogisticRegression.fit

    def record(self, X, y, *args, **kwargs):
        fitted.append((X.copy(), y.copy()))
        return original(self, X, y, *args, **kwargs)

    def denied(*args, **kwargs):
        pytest.fail("Network forbidden")

    monkeypatch.setattr(LogisticRegression, "fit", record)
    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket, "create_connection", denied)
    run = run_example(train, evaluation, embeddings)
    variants = list(run["ablation"].variants.values())
    assert len(fitted) == 3
    assert set(train.id).isdisjoint(evaluation.id)
    assert set(train.group_id).isdisjoint(evaluation.group_id)
    assert set(train.question.map(normalize_question)).isdisjoint(evaluation.question.map(normalize_question))
    expected = np.asarray([embeddings[key] for key in sorted(train.id)])
    excluded = {tuple(embeddings[key]) for key in evaluation.id}
    for (X, y), variant in zip(fitted, variants):
        assert X.shape[0] == 24
        np.testing.assert_array_equal(X, variant.train_features)
        np.testing.assert_array_equal(y, train.sort_values("id").gold)
        np.testing.assert_array_equal(X[:, :4], expected)
        assert all(tuple(row) not in excluded for row in X[:, :4])
        assert type(variant.head) is LogisticRegression
        assert variant.head.get_params() == variants[0].head.get_params()
        assert variant.head.random_state == 107
        np.testing.assert_array_equal(variant.eval_features[:, :4], variants[0].eval_features)
    assert run["ablation"].manual_scaler.n_samples_seen_ == 24
    assert [v.diagnostic_only for v in variants] == [False, False, True]


def test_pairing_reference_coverage_unknown_cost_and_marginal_pitfall():
    run = run_example(n_bootstrap=73)
    report, outcomes = run["report"], run["outcomes"]
    assert (report["n_train"], report["n_eval"], report["n_train_groups"], report["n_eval_groups"]) == (24, 12, 12, 4)
    assert sorted(report["eval_group_sizes"].values()) == [1, 2, 3, 6]
    left, right = outcomes["embedding_only"], outcomes["embedding_manual"]
    result = report["comparisons"]["embedding_manual"]
    assert result == compare_paired_benchmarks(left[::-1], right[3:] + right[:3], seed=107, n_bootstrap=73)
    assert result["n_paired"] == 12
    assert result["accuracy"]["n_eligible_groups"] == 4
    assert result["accuracy"]["coverage_of_paired"] == 1
    assert result["accuracy"]["coverage_of_union"] == 1
    assert result["delta_direction"] == "right - left"
    by_left = {row["id"]: row for row in left}
    by_right = {row["id"]: row for row in right}
    groups = sorted({row["group"] for row in left})
    rng = np.random.default_rng(107)
    draws = []
    for _ in range(73):
        sampled = rng.choice(groups, size=len(groups), replace=True)
        values = [int(by_right[key]["correct"]) - int(row["correct"])
                  for group in sampled for key, row in by_left.items() if row["group"] == group]
        draws.append(np.mean(values))
    assert [result["accuracy"]["ci95_low"], result["accuracy"]["ci95_high"]] == pytest.approx(np.quantile(draws, [.025, .975]))
    assert result["accuracy"]["delta"] == pytest.approx(np.mean([r["correct"] for r in right]) - np.mean([r["correct"] for r in left]))
    assert result["cost"]["delta"] is result["cost"]["ci95_low"] is result["cost"]["ci95_high"] is None
    assert result["cost"]["n_eligible_pairs"] == 0
    assert report["cost_usd"] is report["usage"] is None
    pitfall = report["marginal_pitfall"]
    assert isinstance(pitfall["naive_difference"], float)
    assert pitfall["paired_result"]["n_paired"] == 0
    assert pitfall["paired_result"]["accuracy"]["delta"] is None
    assert pitfall["paired_result"]["accuracy"]["ci95_low"] is None


def test_reproducible_row_order_and_eval_gold_not_fit_inputs():
    train, evaluation, embeddings = make_fixture()
    first = run_example(train, evaluation, embeddings, n_bootstrap=31)
    second = run_example(train.sample(frac=1, random_state=9), evaluation.iloc[::-1], embeddings, n_bootstrap=31)
    third = run_example(n_bootstrap=31)
    assert first["report"] == second["report"] == third["report"]
    assert first["outcomes"] == second["outcomes"] == third["outcomes"]
    changed = run_example(train, evaluation.assign(gold="unobserved_toy_label"), embeddings, n_bootstrap=31)
    for name, variant in first["ablation"].variants.items():
        other = changed["ablation"].variants[name]
        np.testing.assert_array_equal(variant.head.coef_, other.head.coef_)
        np.testing.assert_array_equal(variant.train_features, other.train_features)
        np.testing.assert_array_equal(variant.eval_features, other.eval_features)


@pytest.mark.parametrize("fault", ["id", "group", "content"])
def test_overlap_rejected(fault):
    train, evaluation, embeddings = make_fixture()
    column = {"id": "id", "group": "group_id", "content": "question"}[fault]
    evaluation.loc[0, column] = train.loc[0, column]
    with pytest.raises(ValueError, match="overlap|Duplicate"):
        run_example(train, evaluation, embeddings)


def test_cli_and_hashes(tmp_path):
    root = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, str(root / "examples/feature_ablation_paired_offline.py"),
                    "--output-dir", str(tmp_path)], cwd=tmp_path, check=True, capture_output=True)
    fixture = json.loads((tmp_path / "fixture.json").read_text())
    report = json.loads((tmp_path / "comparison.json").read_text())
    assert digest(fixture) == report["fixture_sha256"]
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    for name, expected in manifest.items():
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == expected
    for identity, vector in fixture["embeddings"].items():
        seed = int.from_bytes(hashlib.sha256(f"AP107:{identity}".encode()).digest()[:8], "big")
        np.testing.assert_array_equal(vector, np.random.default_rng(seed).normal(size=4))
    run = run_example()
    assert report == run["report"]
    assert write_artifacts(tmp_path / "repeat", run) == manifest
    assert "SYNTHETIC" in report["warning"]
    assert json.loads(canonical_json(report)) == report
