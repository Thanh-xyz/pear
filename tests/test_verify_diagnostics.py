"""Synthetic only: no API, judge, gold changes, or claims about real Verify quality."""
import copy
import json
import random

import pytest

from eval.verify_diagnostics import main, summarize_verify_diagnostics, summarize_verify_jsonl


def record(i="one", **changes):
    row = dict(id=i, split="val", config="C2", final_text="synthetic",
               correct=True, verify_passed=True, error=None)
    row.update(changes)
    return row


def test_four_cells_coverage_and_denominators():
    rows = [record("ac"), record("aw", correct=False),
            record("rc", verify_passed=False),
            record("rw", verify_passed=False, correct=False),
            record("err", error="timeout", final_text=None, correct=None),
            record("missing", verify_passed=None), record("unknown", correct=None)]
    before = copy.deepcopy(rows)
    result = summarize_verify_diagnostics(rows)
    group = result["rows"][0]
    assert group["table_2x2"] == dict(accepted_correct=1, accepted_wrong=1,
                                     rejected_correct=1, rejected_wrong=1)
    assert [group[k] for k in ("n_total", "n_error", "n_no_verify", "n_unknown", "n_comparable")] == [7, 1, 1, 1, 4]
    for key in ("accepted_but_wrong", "rejected_but_correct"):
        assert group[key] == dict(count=1, denominator=2, rate=0.5)
    assert rows == before
    for seed in range(10):
        shuffled = rows.copy()
        random.Random(seed).shuffle(shuffled)
        assert summarize_verify_diagnostics(shuffled) == result


def test_scopes_null_mode_and_split_are_separate():
    rows = [record(config=config, verify_passed=None if config in ("C0", "C1") else True)
            for config in ("C0", "C1", "C2", "C2-mix", "C3", "C3-mix")]
    rows += [record(config="C3", mode="full"), record(config="C3", tutor_mode="hint"),
             record(config="C3", split="test")]
    groups = summarize_verify_diagnostics(rows)["rows"]
    assert len(groups) == 9
    for group in groups:
        assert "not ground truth" in group["limitation"]
        if group["config"].startswith("C3"):
            assert group["correctness_scope"] == "final_tutor_output"
            assert "not Solve" in group["limitation"]
        elif group["config"].startswith("C2"):
            assert group["correctness_scope"] == "final_solve_output"
        else:
            assert group["n_no_verify"] == 1
            assert group["n_comparable"] == 0
            assert group["accepted_but_wrong"]["rate"] is None
        assert group["rejected_but_correct"] == dict(count=0, denominator=0, rate=None)
    assert summarize_verify_diagnostics(list(reversed(rows)))["rows"] == groups


def test_empty_and_ungraded_are_not_incorrect():
    assert summarize_verify_diagnostics([])["rows"] == []
    group = summarize_verify_diagnostics([record(correct=None), record("both", correct=None, verify_passed=None)])["rows"][0]
    assert (group["n_unknown"], group["n_no_verify"], group["n_comparable"]) == (1, 1, 0)
    assert group["accepted_but_wrong"] == dict(count=0, denominator=0, rate=None)


@pytest.mark.parametrize("changes", [dict(correct=1), dict(verify_passed="true"),
    dict(error="failed"), dict(final_text=""), dict(mode="bad"),
    dict(mode="full", tutor_mode="hint"), dict(config="C9")])
def test_reuses_evaluator_validation(changes):
    with pytest.raises(ValueError):
        summarize_verify_diagnostics([record(**changes)])


def test_duplicate_validation():
    with pytest.raises(ValueError, match="duplicate"):
        summarize_verify_diagnostics([record(), record()])


def test_jsonl_cli_roundtrip(tmp_path, capsys):
    path = tmp_path / "synthetic.jsonl"
    path.write_text(json.dumps(record()) + "\n", encoding="utf-8")
    assert main([str(path)]) == 0
    assert json.loads(capsys.readouterr().out) == summarize_verify_jsonl(path)
    for raw in ('{"id":"x", "id":"y"}', '{"correct":NaN}', 'not json'):
        path.write_text(raw, encoding="utf-8")
        with pytest.raises(ValueError, match="Invalid JSON"):
            summarize_verify_jsonl(path)
