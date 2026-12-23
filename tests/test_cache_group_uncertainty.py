"""Offline validation and independent whole-cluster bootstrap reference."""
import copy
import json
import random
import socket

import numpy as np
import pandas as pd
import pytest

from eval.cache_group_uncertainty import bootstrap_cache_groups
from examples.cache_group_uncertainty_offline import run_example


@pytest.fixture(autouse=True)
def deny_network(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("network forbidden")
    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket, "create_connection", denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)


def fixture():
    # Several paraphrases of one original question, uneven cluster sizes.
    specs = [("a1", "a", True, True, True), ("a2", "a", True, True, False),
             ("a3", "a", False, True, None), ("b1", "b", True, False, False),
             ("c1", "c", False, False, None)]
    return [dict(id=i, group_id=g, theta=.95, hit=h, is_paraphrase=p, entry_correct=c)
            for i, g, h, p, c in specs]


def test_reference_bootstrap_seed_and_permutation():
    rows = fixture()
    result = bootstrap_cache_groups(rows, theta=.95, n_bootstrap=19, seed=7)
    assert result == bootstrap_cache_groups(list(reversed(rows)), theta=.95, n_bootstrap=19, seed=7)
    assert result == bootstrap_cache_groups(pd.DataFrame(rows), theta=.95, n_bootstrap=19, seed=7)
    # Independent count-table reference; no calls into implementation internals.
    # Columns: pair count, hit count, correct, fp, negative count.
    table = np.array([[3, 2, 1, 0, 0], [1, 1, 0, 1, 1], [1, 0, 0, 0, 1]])
    rng = random.Random(7)
    draws = {k: [] for k in result["metrics"]}
    for _ in range(19):
        multiplicity = np.bincount([rng.randrange(3) for _ in range(3)], minlength=3)
        n, h, tp, fp, neg = multiplicity @ table
        vals = [h / n, fp / n, tp / h if h else None, fp / neg if neg else None]
        for key, val in zip(draws, vals):
            if val is not None:
                draws[key].append(val)
    for key, values in draws.items():
        assert result["metrics"][key]["n_valid_replicates"] == len(values)
        assert result["metrics"][key]["ci95"] == pytest.approx(np.percentile(values, [2.5, 97.5]))
    assert result["n_groups"] == 3 and result["n_pairs"] == 5
    assert result["metrics"]["hit_rate"]["point_estimate"] == .6
    assert result["metrics"]["false_hit_rate_all_pairs"]["point_estimate"] == .2
    assert result["metrics"]["correct_hit_precision"]["point_estimate"] == 1 / 3


def test_one_group_and_zero_hits():
    rows = fixture()[:3]
    result = bootstrap_cache_groups(rows, theta=.95, n_bootstrap=11)
    assert result["n_groups"] == 1
    assert result["metrics"]["correct_hit_precision"]["ci95"] == [.5, .5]
    for row in rows:
        row.update(hit=False, entry_correct=None)
    result = bootstrap_cache_groups(rows, theta=.95, n_bootstrap=11)
    assert result["metrics"]["correct_hit_precision"] == {
        "point_estimate": None, "ci95": None, "n_valid_replicates": 0}
    assert result["metrics"]["hit_rate"]["ci95"] == [0., 0.]
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("mutation", [
    "duplicate", "group_missing", "group_blank", "id_blank", "theta_mixed",
    "grade_missing", "grade_null", "miss_grade", "negative_correct", "hit_integer",
])
def test_reject_bad_rows(mutation):
    rows = copy.deepcopy(fixture())
    if mutation == "duplicate":
        rows.append(dict(rows[0]))
    elif mutation == "group_missing":
        del rows[0]["group_id"]
    elif mutation == "group_blank":
        rows[0]["group_id"] = " "
    elif mutation == "id_blank":
        rows[0]["id"] = ""
    elif mutation == "theta_mixed":
        rows[0]["theta"] = .96
    elif mutation == "grade_missing":
        del rows[0]["entry_correct"]
    elif mutation == "grade_null":
        rows[0]["entry_correct"] = None
    elif mutation == "miss_grade":
        rows[2]["entry_correct"] = False
    elif mutation == "negative_correct":
        rows[3]["entry_correct"] = True
    elif mutation == "hit_integer":
        rows[0]["hit"] = 1
    with pytest.raises(ValueError):
        bootstrap_cache_groups(rows, theta=.95)


@pytest.mark.parametrize("kwargs", [dict(theta=True), dict(theta=float("nan")),
    dict(theta=-.1), dict(theta=.95, n_bootstrap=0), dict(theta=.95, n_bootstrap=True),
    dict(theta=.95, seed=True), dict(theta=.95, seed=-1)])
def test_bad_options(kwargs):
    with pytest.raises(ValueError):
        bootstrap_cache_groups(fixture(), **kwargs)


def test_empty():
    with pytest.raises(ValueError, match="empty"):
        bootstrap_cache_groups([], theta=.95)


def test_real_cache_evaluator_example(monkeypatch):
    # The shared example fixture's vector(3, 1.0) overwrites its own axis
    # with sqrt(1 - 1**2), yielding zero instead of the intended orthogonal
    # miss vector. Keep this integration test on valid cosine inputs without
    # weakening SemanticCache's zero-norm validation or changing shared files.
    from examples import cache_group_uncertainty_offline as example

    build_fixture = example.build_fixture

    def valid_fixture():
        splits = copy.deepcopy(build_fixture())
        for rows in splits:
            misses = [row for row in rows if row["pair"]["query_question"] in (
                "Mô tả đường cong", "Định nghĩa hình học")]
            assert len(misses) == 2
            for row in misses:
                pair = row["pair"]
                assert pair["is_paraphrase"] is False
                assert pair["query_embedding"] == [0., 0., 0., 0.]
                pair["query_embedding"] = [0., 0., 0., 1.]
        return splits

    monkeypatch.setattr(example, "build_fixture", valid_fixture)
    result = run_example(n_bootstrap=37, seed=9)
    assert result["source"] == "synthetic"
    stats = result["uncertainty"]
    assert stats["n_pairs"] == 6 and stats["n_groups"] == 3
    assert stats["counts"]["evaluated_hits"] == 4
    assert stats["counts"]["correct_entry_hits"] == 2
    assert stats["counts"]["false_hits"] == 1
    assert stats["counts"]["wrong_entry_hits"] == 1
    assert stats["metrics"]["correct_hit_precision"]["point_estimate"] == result["evaluator"]["correct_hit_precision"]
    assert stats["metrics"]["evaluator_false_hit_rate"]["point_estimate"] == result["evaluator"]["false_hit_rate"]
    json.dumps(result, allow_nan=False)
