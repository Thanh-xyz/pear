from copy import deepcopy
import json

import pytest

from examples.self_verify_confusion_offline import digest, execute
from examples.self_verify_prevalence_shift_offline import (
    count_local, finite_fixture, run_example, transport,
)


def test_transport_matches_independently_counted_populations():
    output = run_example()
    assert output["baseline"]["sensitivity"] == 0.8
    assert output["baseline"]["false_accept_rate"] == 0.2
    for scenario, accepted, correct, wrong, escalated in zip(
        output["scenarios"], (32, 50, 68), (16, 40, 64), (16, 10, 4), (68, 50, 32)
    ):
        finite = scenario["finite"]
        assert scenario["reweighted"] == pytest.approx(finite)
        assert finite["sensitivity"] == 0.8
        assert finite["false_accept_rate"] == 0.2
        assert (finite["accepted"], finite["accepted_correct"], finite["accepted_wrong"], finite["escalated"]) == (accepted, correct, wrong, escalated)
        assert finite["accepted_precision"] == correct / accepted
        assert finite["wrong_return_rate"] == wrong / 100
        assert finite["accepted_error_rate"] == wrong / accepted
    assert [s["finite"]["accepted_precision"] for s in output["scenarios"]] == pytest.approx([0.5, 0.8, 16 / 17])


def test_oracle_is_posthoc_and_verdict_is_not_correctness():
    fixture = finite_fixture()
    before = deepcopy(fixture)
    rows = execute(fixture["cases"])
    baseline = count_local(rows, fixture["oracle"])
    changed = deepcopy(fixture["oracle"])
    for grades in changed.values():
        grades["local"] = not grades["local"]
    rescored = count_local(rows, changed)
    assert rescored["accepted_precision"] != baseline["accepted_precision"]
    assert rescored["sensitivity"] == 0.2
    assert digest(execute(fixture["cases"])) == digest(rows)
    assert fixture == before
    assert baseline["accepted_wrong"] == 2
    assert baseline["escalated"] == 10


def test_empty_denominators_and_boundary_prevalences():
    empty = count_local([], {})
    assert empty["accepted"] == empty["escalated"] == 0
    for key in ("acceptance_rate", "accepted_precision", "accepted_error_rate", "wrong_return_rate", "escalation_rate", "sensitivity", "false_accept_rate"):
        assert empty[key] is None
        assert transport(0.5, 0.8, 0.2, 0)[key] is None
    none_accepted = transport(0.5, 0, 0)
    assert none_accepted["accepted_precision"] is None
    assert none_accepted["accepted_error_rate"] is None
    assert none_accepted["wrong_return_rate"] == 0
    assert none_accepted["escalated"] == 100
    for prevalence, expected_precision in ((0, 0), (1, 1)):
        result = transport(prevalence, 0.8, 0.2)
        assert result["accepted_precision"] == expected_precision
        fixture = finite_fixture(int(prevalence * 100), int((1 - prevalence) * 100))
        assert result == pytest.approx(count_local(execute(fixture["cases"]), fixture["oracle"]))


@pytest.mark.parametrize("bad", [None, True, -0.1, 1.1, float("nan"), float("inf"), "0.5"])
@pytest.mark.parametrize("index", [0, 1, 2])
def test_invalid_probabilities_fail_closed(bad, index):
    values = [0.5, 0.8, 0.2]
    values[index] = bad
    with pytest.raises(ValueError):
        transport(*values)


@pytest.mark.parametrize("bad", [-1, 1.5, True])
def test_invalid_population_sizes(bad):
    with pytest.raises(ValueError):
        transport(0.5, 0.8, 0.2, bad)


def test_unknown_or_unparseable_events_not_wrong_or_negative():
    fixture = finite_fixture()
    rows = execute(fixture["cases"])
    fixture["oracle"][rows[0]["id"]]["local"] = None
    with pytest.raises(ValueError, match="known binary"):
        count_local(rows, fixture["oracle"])
    fixture = finite_fixture()
    fixture["cases"][0]["tape"][1]["response"] = "maybe"
    with pytest.raises(ValueError, match="known binary"):
        count_local(execute(fixture["cases"]), fixture["oracle"])


def test_fixture_count_guard_and_serialization():
    for count in (-5, 3, True, 5.0):
        with pytest.raises(ValueError):
            finite_fixture(count, 10)
    output = run_example()
    assert output == run_example()
    assert output["usage"] is output["cost_usd"] is None
    json.dumps(output, allow_nan=False)
