"""AP298: selector leakage witnesses and train-only real classifier evidence."""
from copy import deepcopy
import socket

import pandas as pd
import pytest

from examples import ablation_winner_optimism_offline as demo


def test_evaluation_relabeling_witness_and_train_only_fit(monkeypatch):
    train, selection, evaluation = demo.make_fixture()
    originals = [x.copy(deep=True) for x in (train, selection, evaluation)]
    calls = []
    original_fit = demo.TrainOnlyTree.fit

    def recording_fit(self, frame):
        calls.append(frame.id.tolist())
        return original_fit(self, frame)

    monkeypatch.setattr(demo.TrainOnlyTree, "fit", recording_fit)
    base = demo.run_example(train, selection, evaluation)
    pred = {r["variant"]: [p["prediction"] for p in r["rows"]]
            for r in base["predictions"] if r["split"] == "evaluation"}
    first = demo.VARIANTS[0][0]
    other = next(name for name, values in pred.items() if values != pred[first])
    runs = []
    for name in (first, other):
        changed = evaluation.copy(deep=True)
        changed["gold"] = pred[name]
        runs.append(demo.run_example(train, selection, changed))
    a, b = runs
    assert a["selectors"]["valid"] == b["selectors"]["valid"] or (
        a["selectors"]["valid"]["winner"] == b["selectors"]["valid"]["winner"]
        and a["selectors"]["valid"]["scores"] == b["selectors"]["valid"]["scores"])
    assert a["selectors"]["negative_control"]["winner"] != b["selectors"]["negative_control"]["winner"]
    assert a["fit_ledger"] == b["fit_ledger"] == base["fit_ledger"]
    assert a["predictions"] == b["predictions"]
    assert len(calls) == 3 * len(demo.VARIANTS)
    assert all(ids == train.id.tolist() for ids in calls)
    for before, after in zip(originals, (train, selection, evaluation)):
        pd.testing.assert_frame_equal(before, after)


def test_determinism_and_ledger():
    result = demo.run_example()
    assert result == demo.run_example()
    assert len(result["metrics"]) == 8
    assert result["apparent_evaluation_advantage"] >= 0
    for key, split in (("valid", "selection"), ("negative_control", "evaluation")):
        ledger = result["selectors"][key]
        assert ledger["accessed_split"] == split
        assert ledger["accessed_ids"] == [x["id"] for x in result["fixture"][split]]
        assert ledger["negative_control"] == (key == "negative_control")
    for metric in result["metrics"]:
        rows = next(r["rows"] for r in result["predictions"]
                    if r["variant"] == metric["variant"] and r["split"] == metric["split"])
        assert demo.digest(rows) == metric["predictions_sha256"]
        gold = {r["id"]: r["gold"] for r in result["fixture"][metric["split"]]}
        assert metric["accuracy"] == sum(r["prediction"] == gold[r["id"]] for r in rows) / len(rows)


def test_fixed_tie_break_independent_of_mapping_order():
    scores = {v[0]: 0.5 for v in reversed(demo.VARIANTS)}
    assert demo.select_winner(scores, "selection", ["a"])["winner"] == demo.VARIANTS[0][0]


@pytest.mark.parametrize("column", ["id", "group_id", "question"])
@pytest.mark.parametrize("pair", [(0, 1), (0, 2), (1, 2)])
def test_pairwise_disjoint_guard(column, pair):
    frames = list(deepcopy(demo.make_fixture()))
    left, right = pair
    value = frames[left].loc[0, column]
    frames[right].loc[0, column] = f"  {value}  " if column == "question" else value
    with pytest.raises(ValueError, match="overlap"):
        demo.run_example(*frames)


def test_offline_guard():
    with demo.network_blocked(), pytest.raises(RuntimeError, match="network disabled"):
        socket.create_connection(("example.com", 443))
