"""Synthetic mapping diagnostics: no network, clients or real routing labels."""
import socket

import pandas as pd
import pytest

from examples import llm_difficulty_route_disagreement_offline as example


@pytest.fixture(autouse=True)
def block_live(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network/client forbidden in offline diagnostics")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr("src.routers.llm_router._default_client_factory", forbidden)
    monkeypatch.setattr("src.routers.llm_router.LLMRouter.__init__", forbidden)


def test_equal_ordinal_metrics_different_routing_and_denominators():
    outputs = example.run_example()
    for name, changed in (("within_tier", 0), ("across_boundary", 2)):
        tables = outputs[name]
        row = tables["summary"].iloc[0]
        assert row["n_ids"] == 6
        assert row["exact_count"] == 4
        assert row["absolute_error_sum"] == 2
        assert row["exact_agreement"] == pytest.approx(4 / 6)
        assert row["ordinal_mae"] == pytest.approx(2 / 6)
        assert row["tier_change_count"] == changed
        assert row["tier_change_rate"] == pytest.approx(changed / 6)
        for field in ("exact_denominator", "mae_denominator", "tier_change_denominator"):
            assert row[field] == 6
        assert tables["difficulty_matrix"].shape == (5, 5)
        assert tables["tier_matrix"].shape == (3, 3)
        for field in ("difficulty_matrix", "tier_matrix"):
            assert tables[field].to_numpy().sum() == 6
        assert tables["tier_matrix"].to_numpy().trace() == 6 - changed
    within = outputs["within_tier"]["difficulty_matrix"]
    across = outputs["across_boundary"]["difficulty_matrix"]
    assert within.loc[1, 2] == within.loc[4, 5] == 1
    assert across.loc[2, 3] == across.loc[3, 4] == 1


def test_existing_mapping_called_and_boundary_witnesses(monkeypatch):
    original = example.difficulty_to_tier
    seen = []

    def traced(value):
        seen.append(value)
        return original(value)

    monkeypatch.setattr(example, "difficulty_to_tier", traced)
    outputs = example.run_example()
    assert len(seen) == 24
    for name, ids, changed in (("within_tier", ("s01", "s04"), False),
                               ("across_boundary", ("s02", "s03"), True)):
        paired = outputs[name]["paired"].set_index("id")
        for identifier in ids:
            assert paired.loc[identifier, "absolute_difference"] == 1
            assert bool(paired.loc[identifier, "tier_changed"]) is changed


def test_permutation_invariant_and_no_input_mutation():
    reference = example.fixture_frame(example.REFERENCE)
    candidate = example.fixture_frame(example.ACROSS_BOUNDARY)
    before = candidate.copy(deep=True)
    expected = example.compare_difficulties(reference, candidate)
    actual = example.compare_difficulties(reference.sample(frac=1, random_state=17),
                                          candidate.sample(frac=1, random_state=29))
    for key in expected:
        pd.testing.assert_frame_equal(expected[key], actual[key])
    pd.testing.assert_frame_equal(candidate, before)


@pytest.mark.parametrize("value", [None, pd.NA, float("nan"), True, False, 0, 6, -1, 1.5, 2.0, "2", "parse_error", float("inf")])
@pytest.mark.parametrize("side", ["reference", "candidate"])
def test_invalid_difficulty_rejected_before_mapping(value, side, monkeypatch):
    def forbidden(value):
        raise AssertionError("invalid input reached mapping")

    monkeypatch.setattr(example, "difficulty_to_tier", forbidden)
    frames = {name: example.fixture_frame(example.REFERENCE).astype({"difficulty": object})
              for name in ("reference", "candidate")}
    frames[side].loc[0, "difficulty"] = value
    with pytest.raises(ValueError, match="difficulty must be integer"):
        example.compare_difficulties(**frames)


@pytest.mark.parametrize("kind", ["missing_column", "duplicate_column", "duplicate_id", "missing_id", "extra_id", "null_id", "blank_id", "numeric_id", "empty", "not_frame"])
def test_bad_input_rejected(kind):
    reference = example.fixture_frame(example.REFERENCE)
    candidate = reference.copy()
    if kind == "missing_column":
        candidate = candidate.drop(columns="difficulty")
    elif kind == "duplicate_column":
        candidate = pd.concat([candidate, candidate[["difficulty"]]], axis=1)
    elif kind == "duplicate_id":
        candidate.loc[1, "id"] = "s01"
    elif kind == "missing_id":
        candidate = candidate.iloc[1:]
    elif kind == "extra_id":
        candidate = pd.concat([candidate, pd.DataFrame([{"id": "extra", "difficulty": 1}])])
    elif kind in ("null_id", "blank_id", "numeric_id"):
        candidate.loc[0, "id"] = {"null_id": None, "blank_id": " ", "numeric_id": 1}[kind]
    elif kind == "empty":
        candidate = candidate.iloc[:0]
    else:
        candidate = None
    with pytest.raises(ValueError):
        example.compare_difficulties(reference, candidate)


@pytest.mark.parametrize("dtype", ["uint8", "UInt8", "uint64"])
@pytest.mark.parametrize("left,right", [(1, 2), (2, 1)])
def test_unsigned_unit_difference_does_not_wrap(dtype, left, right):
    reference = pd.DataFrame({"id": ["x"], "difficulty": pd.Series([left], dtype=dtype)})
    candidate = pd.DataFrame({"id": ["x"], "difficulty": pd.Series([right], dtype=dtype)})
    before_reference, before_candidate = reference.copy(), candidate.copy()
    tables = example.compare_difficulties(reference, candidate)
    row = tables["summary"].iloc[0]
    assert row["ordinal_mae"] == 1
    assert row["absolute_error_sum"] == 1
    assert row["mae_denominator"] == 1
    assert tables["paired"]["absolute_difference"].tolist() == [1]
    assert tables["difficulty_matrix"].loc[left, right] == 1
    pd.testing.assert_frame_equal(reference, before_reference)
    pd.testing.assert_frame_equal(candidate, before_candidate)


@pytest.mark.parametrize("dtype", ["uint8", "UInt8", "uint64"])
@pytest.mark.parametrize("rows", [example.WITHIN_TIER, example.ACROSS_BOUNDARY])
def test_unsigned_fixtures_match_signed_and_permutation(dtype, rows):
    reference = example.fixture_frame(example.REFERENCE)
    candidate = example.fixture_frame(rows)
    expected = example.compare_difficulties(reference, candidate)
    unsigned_reference = reference.astype({"difficulty": dtype})
    unsigned_candidate = candidate.astype({"difficulty": dtype})
    actual = example.compare_difficulties(unsigned_reference, unsigned_candidate)
    permuted = example.compare_difficulties(
        unsigned_reference.sample(frac=1, random_state=17),
        unsigned_candidate.sample(frac=1, random_state=29),
    )
    for key in expected:
        pd.testing.assert_frame_equal(expected[key], actual[key])
        pd.testing.assert_frame_equal(expected[key], permuted[key])


def test_main_prints_all_tables_and_warning(capsys):
    example.main()
    output = capsys.readouterr().out
    for text in ("SYNTHETIC ONLY", "not correctness", "n_ids", "ordinal_mae", "tier_change_rate", "difficulty_matrix", "tier_matrix", "unknown"):
        assert text in output
