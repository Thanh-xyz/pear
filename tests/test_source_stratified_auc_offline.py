"""AP299 exact finite-population checks; networking is forbidden throughout."""
import json
import socket

import pandas as pd
import pytest


@pytest.fixture(autouse=True)
def deny_network(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("Network forbidden in AP299")
    monkeypatch.setattr(socket, "socket", denied)
    monkeypatch.setattr(socket, "create_connection", denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)


def api():
    # Import under the network guard too.
    from examples import source_stratified_auc_offline
    return source_stratified_auc_offline


def test_locked_fixture_manual_pair_counts():
    module = api()
    result = module.analyze_auc(module.make_fixture())
    assert result["rows"] == 20
    assert result["eligible_sources"] == 2
    assert result["source_coverage"] == 1
    assert result["total_pairs"] == 100
    assert result["macro_source_auc"] == .5
    assert [s["auc"] for s in result["per_source"]] == [.5, .5]
    assert result["pooled_auc"] == pytest.approx(.9)
    # Hand count: 9*9 wins, 1*1 loss, 9*1 + 1*9 ties.
    within, between = (result["components"][k] for k in ("within", "between"))
    assert within == dict(concordant=0, discordant=0, ties=18, pairs=18,
                          credit=9., auc=.5, weight=.18)
    assert between == dict(concordant=81, discordant=1, ties=0, pairs=82,
                           credit=81., auc=81/82, weight=.82)
    assert result["reconstructed_pooled_auc"] == .9
    assert sum(c["weight"] * c["auc"] for c in (within, between)) == pytest.approx(.9)
    assert sum(block["pairs"] for block in result["pair_blocks"]) == 100


def test_concordant_discordant_and_half_tie_hand_count():
    frame = pd.DataFrame(dict(id=list("abcd"), source=["one"]*4,
                              target=[1, 1, 0, 0], score=[2., 1., 1., 3.]))
    result = api().analyze_auc(frame)
    # (2,1) wins; (2,3),(1,3) lose; (1,1) ties -> 1.5 / 4.
    assert result["pooled_auc"] == .375
    assert result["macro_source_auc"] == .375
    assert result["components"]["within"]["ties"] == 1
    assert result["components"]["between"]["auc"] is None
    assert result["components"]["between"]["weight"] == 0


def test_single_class_source_coverage_and_cross_pairs():
    module = api()
    extra = pd.DataFrame([dict(id="only-positive", source="single", target=1, score=.5)])
    result = module.analyze_auc(pd.concat([module.make_fixture(), extra], ignore_index=True))
    single = next(row for row in result["per_source"] if row["source"] == "single")
    assert single["auc"] is None
    assert single["reason"] == "single_class_source"
    assert result["eligible_sources"] == 2
    assert result["eligible_rows"] == 20
    assert result["source_coverage"] == 2/3
    assert result["total_pairs"] == 110
    assert result["macro_source_auc"] == .5
    assert result["reconstructed_pooled_auc"] == pytest.approx(result["pooled_auc"])
    assert sum(b["pairs"] for b in result["pair_blocks"] if b["positive_source"] == "single") == 10


def test_all_single_class_and_no_global_pairs_are_null():
    module = api()
    frame = pd.DataFrame(dict(id=["a", "b"], source=["x", "y"], target=[1, 0], score=[2., 1.]))
    result = module.analyze_auc(frame)
    assert result["macro_source_auc"] is None
    assert result["source_coverage"] == 0
    assert result["pooled_auc"] == 1
    frame["target"] = 1
    result = module.analyze_auc(frame)
    assert result["pooled_auc"] is None
    assert result["reconstructed_pooled_auc"] is None
    assert result["total_pairs"] == 0
    assert all(c["weight"] is None for c in result["components"].values())
    json.dumps(result, allow_nan=False)


def test_permutation_repeatability_and_no_input_mutation():
    module = api()
    frame = module.make_fixture()
    before = frame.copy(deep=True)
    assert module.analyze_auc(frame) == module.analyze_auc(frame.sample(frac=1, random_state=299))
    pd.testing.assert_frame_equal(frame, before)
    assert module.canonical_json(module.run_example()) == module.canonical_json(module.run_example())


def test_source_shift_preserves_within_but_changes_pooled():
    result = api().run_example()
    baseline, shifted = result["baseline"], result["source_shifted"]
    assert baseline["per_source"] == shifted["per_source"]
    assert baseline["components"]["within"] == shifted["components"]["within"]
    assert baseline["pooled_auc"] == pytest.approx(.9)
    assert shifted["pooled_auc"] == pytest.approx(.1)


def test_macro_is_not_within_pair_weighted_auc():
    frame = pd.DataFrame(dict(id=list("abcdef"), source=["a"]*4 + ["b"]*2,
                              target=[1, 1, 0, 0, 1, 0], score=[2., 1., 1., 3., 4., 0.]))
    result = api().analyze_auc(frame)
    assert result["macro_source_auc"] == (.375 + 1.) / 2
    assert result["components"]["within"]["auc"] == (1.5 + 1.) / 5
    assert result["macro_source_auc"] != result["components"]["within"]["auc"]


@pytest.mark.parametrize("column,value", [("score", float("nan")), ("score", float("inf")),
    ("score", True), ("score", "0.5"), ("target", None), ("target", 2),
    ("target", True), ("source", ""), ("source", None), ("id", "")])
def test_invalid_rows_rejected(column, value):
    module = api()
    frame = module.make_fixture().astype(object)
    frame.loc[0, column] = value
    with pytest.raises(ValueError):
        module.analyze_auc(frame)


def test_empty_missing_column_and_duplicate_ids_rejected():
    module = api()
    frame = module.make_fixture()
    for invalid in (frame.iloc[:0], frame.drop(columns="score"), pd.concat([frame, frame])):
        with pytest.raises(ValueError):
            module.analyze_auc(invalid)
