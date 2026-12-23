from copy import deepcopy

import pytest

from examples.verify_error_localization_offline import demo, fixture_hash, fixtures, summarize


def observation(steps=None, **response):
    return {"middle": {"response": {"hop_le": False, "loi": "Bước 2 sai", **response},
                       "localized_steps": steps}}


def test_counterexample_and_denominators():
    result = demo()
    for name in result:
        assert result[name]["detection"] == {"count": 3, "denominator": 3, "rate": 1.0}
        assert result[name]["false_rejection"]["denominator"] == 1
    assert result["precise"]["localize_exact"]["count"] == 3
    assert result["imprecise"]["localize_any"]["count"] == 1
    assert result["imprecise"]["localize_exact"]["count"] == 0
    assert result["unannotated"]["localize_any"]["rate"] is None
    assert result["unannotated"]["localize_exact"]["denominator"] == 0
    assert result["unannotated"]["n_localization_unknown_wrong"] == 3


def test_missing_is_not_empty_and_never_parse_prose():
    rows = [fixtures()[2]]
    unknown = observation()
    del unknown["middle"]["localized_steps"]
    assert summarize(rows, unknown)["localize_any"]["rate"] is None
    assert summarize(rows, observation())["localize_exact"]["rate"] is None
    assert summarize(rows, observation([]))["localize_exact"]["rate"] == 0
    assert summarize(rows, observation([2]))["localize_exact"]["rate"] == 1


def test_unknown_gold_verdict_and_transport_error():
    rows = [fixtures()[2]]
    for response in [{}, {"hop_le": "false"}, {"hop_le": False, "loi": []}]:
        result = summarize(rows, {"middle": {"response": response, "localized_steps": [2]}})
        assert result["detection"]["rate"] is None
        assert result["n_verdict_unknown"] == 1
    obs = observation([2])
    obs["middle"]["error"] = "transport_error"
    assert summarize(rows, obs)["localize_any"]["rate"] is None
    del rows[0]["error_steps"]
    result = summarize(rows, observation([2]))
    assert result["n_gold_unknown"] == 1
    assert result["n_wrong"] == 0
    assert result["detection"]["rate"] is None


def test_extra_step_any_not_exact_and_acceptance_not_localization():
    rows = [fixtures()[2]]
    assert summarize(rows, observation([1, 2]))["localize_any"]["rate"] == 1
    assert summarize(rows, observation([1, 2]))["localize_exact"]["rate"] == 0
    assert summarize(rows, observation([2], hop_le=True))["localize_any"]["rate"] == 0


@pytest.mark.parametrize("steps", [[0], [4], [True], [1.0], [2, 2], "2"])
def test_invalid_annotation(steps):
    with pytest.raises(ValueError):
        summarize([fixtures()[2]], observation(steps))


def test_identity_and_empty_input():
    with pytest.raises(ValueError):
        summarize([fixtures()[0], fixtures()[0]], {})
    with pytest.raises(ValueError):
        summarize(fixtures(), {"unexpected": {}})
    assert summarize([], {})["localize_exact"]["rate"] is None


def test_fixture_provenance_isolation_and_hash():
    rows = fixtures()
    original = deepcopy(rows)
    assert {tuple(r["error_steps"]) for r in rows} == {(), (1,), (2,), (1, 2, 3)}
    assert all(r["source"] == "synthetic" and r["review_status"] == "not_reviewed" for r in rows)
    assert len(fixture_hash(rows)) == 64
    rows[0]["steps"][0] = "mutated"
    assert fixtures() == original
    assert fixture_hash(rows) != fixture_hash(original)
