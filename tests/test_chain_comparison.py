"""Synthetic offline evidence, not a val/test benchmark."""
import json

import pytest

from eval.chain_comparison import compare_chain_jsonl, compare_chain_logs, main


def row(id="a", config="C0", correct=True, **kwargs):
    return {"id": id, "config": config, "split": "val", "label": 3,
            "final_text": "synthetic", "correct": correct, **kwargs}


def compare(records):
    return compare_chain_logs(records, left_config="C0", right_config="C2-mix")


def fixture():
    records = []
    for id, a, b in [("a", True, True), ("b", True, False),
                     ("c", False, True), ("d", False, False),
                     ("e", None, True), ("f", None, False)]:
        records += [row(id, correct=a), row(id, "C2-mix", b)]
    records[-2].update(error="RuntimeError", final_text=None)
    records[0].update(cost_usd=1, latency_s=2)
    records[1].update(cost_usd=3, latency_s=1)
    return records + [row("left"), row("right", "C2-mix")]


def test_hand_calculated_fixture_and_permutation():
    records = fixture()
    result = compare(records)
    assert result == compare(list(reversed(records)))
    assert {k: result[k] for k in ("n_left_only", "n_right_only", "n_matched",
                                  "n_pair_graded", "n_error", "n_unknown")} == dict(
        n_left_only=1, n_right_only=1, n_matched=6, n_pair_graded=4, n_error=1, n_unknown=1)
    for key in ("both_correct", "left_only_correct", "right_only_correct", "both_wrong"):
        assert result[key] == 1
    assert result["left_accuracy"] == result["right_accuracy"] == .5
    assert result["delta_accuracy"] == 0
    assert result["label3"]["incremental_right_rescues"] == 1
    assert result["label3"]["lost_left_rescues"] == 1
    assert result["label3"]["right_rescue_count"] == 2
    cost = result["telemetry"]["cost_usd"]
    assert cost == dict(n_pair_measured=1, n_missing=5, coverage=1/6,
                        left_mean=1, right_mean=3, mean_delta=2)
    assert result["telemetry"]["latency_s"]["mean_delta"] == -1
    assert result["pairs"][4]["left_correct"] is None
    assert result["pairs"][5]["outcome"] is None


def test_modes_split_aliases_and_verbatim_id():
    records = [row(mode="hint"), row(config="C2-mix", tutor_mode="hint"),
               row(mode="full"), row(config="C2-mix", split="test", mode="full"),
               row(id=" a "), row(config="C2-mix")]
    result = compare(records)
    assert result["n_matched"] == 1
    assert result["pairs"][0]["mode"] == "hint"
    assert result["n_left_only"] == result["n_right_only"] == 2


def test_missing_null_mode_match_but_not_full():
    assert compare([row(), row(config="C2-mix", mode=None)])["n_matched"] == 1
    assert compare([row(), row(config="C2-mix", mode="full")])["n_matched"] == 0


@pytest.mark.parametrize("records", [[], [row()], [row(), row(config="C2-mix", correct=None)]])
def test_empty_unpaired_ungraded_preserve_null(records):
    result = compare(records)
    assert result["delta_accuracy"] is None
    assert result["n_pair_graded"] == 0
    assert result["telemetry"]["cost_usd"]["mean_delta"] is None
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("records,match", [
    ([row(), row()], "duplicate"),
    ([row(mode="hint"), row(tutor_mode="hint")], "duplicate"),
    ([row(), row(config="C2-mix", label=2)], "conflicting label"),
    ([row(config="C1", correct=1)], "correct"),
    ([row(error="failure")], "error outcome"),
    ([row(cost_usd=-1)], "cost_usd"),
    ([row(latency_s=float("nan"))], "latency_s"),
    ([row(cost_usd=True)], "cost_usd"),
    ([row(id=None)], "id"),
    ([row(mode="full", tutor_mode="hint")], "conflicting mode"),
])
def test_reuses_validation_and_rejects_conflicts(records, match):
    with pytest.raises(ValueError, match=match):
        compare(records)


def test_partial_label_metadata_not_inferred_and_no_marginal_delta():
    a = row()
    del a["label"]
    result = compare([a, row(config="C2-mix"), row("extra", correct=False)])
    assert result["label3"]["n_matched"] == 0
    assert result["label3"]["n_label_metadata_unknown"] == 1
    assert result["delta_accuracy"] == 0
    assert result["left_accuracy"] == 1


def test_error_precedes_unknown_and_zero_measurements_are_known():
    result = compare([row(error="failed", final_text=None, correct=None, cost_usd=0),
                      row(config="C2-mix", correct=None, cost_usd=0)])
    assert (result["n_error"], result["n_unknown"]) == (1, 0)
    assert result["telemetry"]["cost_usd"]["mean_delta"] == 0
    assert result["telemetry"]["cost_usd"]["coverage"] == 1


@pytest.mark.parametrize("left,right", [("C0", "C0"), ("bad", "C0"), (None, "C0")])
def test_explicit_distinct_configs(left, right):
    with pytest.raises(ValueError):
        compare_chain_logs([], left_config=left, right_config=right)


def test_jsonl_cli_and_strict_loader(tmp_path, capsys):
    path = tmp_path / "synthetic.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in fixture()), encoding="utf-8")
    expected = compare(fixture())
    assert compare_chain_jsonl(path, left_config="C0", right_config="C2-mix") == expected
    assert main([str(path), "--left", "C0", "--right", "C2-mix"]) == 0
    assert json.loads(capsys.readouterr().out) == expected
    path.write_text('{"id":"a","id":"b"}', encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid JSON"):
        compare_chain_jsonl(path, left_config="C0", right_config="C2-mix")
