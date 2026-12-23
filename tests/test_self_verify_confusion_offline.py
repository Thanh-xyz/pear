from copy import deepcopy
import json

import pytest

from examples.self_verify_confusion_offline import execute, fixed_fixture, run_example, score


def test_manual_call_accounting_and_terminal_no_verification():
    output = run_example()
    rows = output["rows"]
    assert [r["result"]["calls_count"] for r in rows] == [2, 4, 4, 4, 5, 2, 4, 5]
    assert output["diagnostics"]["call_counts"] == {
        "local": {"generate": 8, "verify": 8},
        "flash": {"generate": 6, "verify": 6},
        "pro": {"generate": 2, "verify": 0}}
    assert [r["result"]["latency_s"] for r in rows] == [2, 6, 6, 6, 10, 2, 6, 10]
    assert output["diagnostics"]["cumulative_synthetic_latency_s"] == 48
    assert all(s.get("kind") != "verify" for r in rows
               for s in r["result"]["trace"] if s["tier"] == "pro")


def test_oracle_change_cannot_change_execution():
    baseline = run_example()
    oracle = fixed_fixture()["oracle"]
    for grades in oracle.values():
        for tier, value in grades.items():
            grades[tier] = not value if value is not None else True
    changed = run_example(oracle)
    assert changed["rows"] == baseline["rows"]
    assert changed["execution_sha256"] == baseline["execution_sha256"]
    assert changed["diagnostics"] != baseline["diagnostics"]
    assert changed["oracle_sha256"] != baseline["oracle_sha256"]


def test_matrix_known_unknown_and_final_denominators():
    diag = run_example()["diagnostics"]
    assert diag["denominators"] == [dict(tier="local", total=8, known=6, unknown=2),
                                     dict(tier="flash", total=6, known=6, unknown=0)]
    cells = {(r["tier"], r["verdict"], r["correctness"]): r["count"]
             for r in diag["matrix"]}
    assert cells["local", "yes", "incorrect"] == 1
    assert cells["flash", "yes", "incorrect"] == 1
    assert cells["local", "no", "correct"] == 1
    assert cells["local", "unparseable", "correct"] == 1
    assert cells["flash", "unparseable", "incorrect"] == 1
    assert sum(cells.values()) == 14
    assert diag["final"] == dict(correct=3, incorrect=3, unknown=2, total=8,
                                 known=6, accuracy_known=0.5)


def test_empty_positive_escalates_and_unknown_is_not_wrong():
    output = run_example()
    rows = {r["id"]: r["result"] for r in output["rows"]}
    empty = rows["empty_positive"]
    assert empty["trace"][0]["response"] == ""
    assert empty["trace"][1]["verdict"] is True
    assert empty["final_tier"] == "flash"
    finals = {r["id"]: r for r in output["diagnostics"]["final_rows"]}
    assert finals["pro_wrong"]["correctness"] == "incorrect"
    assert finals["pro_unknown"]["correctness"] == "unknown"
    assert finals["unknown_accepted"]["correctness"] == "unknown"
    assert finals["false_reject_harm"]["correctness"] == "incorrect"


def test_missing_oracle_and_metadata_stay_unknown():
    fixture = fixed_fixture()
    fixture["cases"][0]["tape"][0]["meta"] = {}
    rows = execute(fixture["cases"])
    diag = score(rows, {})
    assert diag["final"]["unknown"] == 8
    assert diag["final"]["accuracy_known"] is None
    assert diag["cumulative_synthetic_latency_s"] is None
    assert rows[0]["result"]["known_latency_s"] == 1
    assert rows[0]["result"]["unknown_latency_count"] == 1
    assert diag["cost_usd"] is None and diag["usage"] is None
    assert all(r["result"]["cost_usd"] is None for r in rows)


def test_fixture_immutable_and_json_deterministic():
    fixture = fixed_fixture()
    before = deepcopy(fixture)
    execute(fixture["cases"])
    assert fixture == before
    assert run_example() == run_example()
    json.dumps(run_example(), allow_nan=False)


def test_tape_rejects_unconsumed_calls():
    cases = fixed_fixture()["cases"][:1]
    cases[0]["tape"].append(deepcopy(cases[0]["tape"][0]))
    with pytest.raises(AssertionError, match="Unconsumed"):
        execute(cases)
