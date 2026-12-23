"""Synthetic fixtures only: not real val/test results."""
import json
import random

import pytest

from eval.chain_eval import summarize_chain_logs
from eval.chain_strata import main, summarize_chain_strata, summarize_chain_strata_jsonl


def row(id="same", config="C3", **changes):
    return dict(id=id, split="val", config=config, final_text="synthetic",
                correct=True, label=3, **changes)


def fixture():
    records = []
    for split in ("val", "test"):
        for mode in ("hint", "full"):
            records.append({**row(), "split": split, "mode": mode})
    records += [row("missing"), row("null", tutor_mode=None)]
    for config in ("C0", "C1", "C2", "C2-mix"):
        records.append(row(config=config))
    return records


def test_split_mode_config_isolation_conservation_and_permutation():
    records = fixture()
    result = summarize_chain_strata(records)
    assert (result["n_input"], result["n_selected"], result["n_strata"]) == (10, 10, 9)
    assert sum(r["n_total"] for r in result["rows"]) == len(records)
    index = {(r["split"], r["mode"], r["config"]): r for r in result["rows"]}
    assert index["val", None, "C3"]["n_total"] == 2
    for split in ("val", "test"):
        for mode in ("hint", "full"):
            assert index[split, mode, "C3"]["n_total"] == 1
    assert "overall" not in result
    for seed in range(5):
        shuffled = records.copy()
        random.Random(seed).shuffle(shuffled)
        assert summarize_chain_strata(shuffled) == result


def test_denominators_nulls_errors_and_coverage():
    records = [row("a", cost_usd=0, latency_s=0),
               {**row("b"), "correct": False, "label": 1, "cost_usd": 2, "latency_s": 4},
               {**row("c"), "correct": None},
               {**row("d"), "error": "synthetic failure", "final_text": None, "correct": None}]
    result = summarize_chain_strata(records)["rows"][0]
    baseline = summarize_chain_logs(records)["rows"][0]
    assert all(result[k] == v for k, v in baseline.items())
    assert [result[k] for k in ("n_total", "n_valid", "n_graded", "n_error")] == [4, 3, 2, 1]
    assert result["accuracy"] == .5
    assert result["label3_total"] == 3
    assert result["label3_valid"] == 2
    assert result["label3_error"] == result["label3_graded"] == 1
    assert result["label3_rescue_rate"] == 1/3
    assert result["label3_rescue_rate_graded"] == 1
    assert result["cost_coverage"] == result["latency_coverage"] == .5
    assert result["n_cost_known"] == result["n_latency_known"] == 2
    assert result["total_cost_usd"] is None
    assert result["known_cost_usd"] == 2
    assert result["latency_s_p50"] == 2


def test_ungraded_and_unknown_label_not_inferred():
    record = {**row(), "correct": None}
    del record["label"]
    result = summarize_chain_strata([record])["rows"][0]
    assert result["n_label_unknown"] == 1
    assert result["label3_total"] == result["n_graded"] == 0
    for key in ("accuracy", "label3_rescue_rate", "label3_rescue_rate_graded",
                "total_cost_usd", "known_cost_usd", "latency_s_p50", "latency_s_p95"):
        assert result[key] is None
    assert result["cost_coverage"] == result["latency_coverage"] == 0


@pytest.mark.parametrize("bad,match", [
    ([row(), row()], "duplicate"),
    ([row(mode="hint"), row(tutor_mode="hint")], "duplicate"),
    ([row(), row(mode=None)], "duplicate"),
    ([row(cost_usd=-1)], "cost_usd"),
    ([row(latency_s=float("nan"))], "latency_s"),
    ([row(mode="full", tutor_mode="hint")], "conflicting mode"),
    ([{**row(), "correct": 1}], "correct"),
])
def test_global_validation_before_filters(bad, match):
    with pytest.raises(ValueError, match=match):
        summarize_chain_strata(bad, split_name="absent", configs=["C0"])


def test_aliases_and_floating_point_permutation():
    records = [row("a", mode="hint", cost_usd=1e16),
               row("b", tutor_mode="hint", cost_usd=1),
               row("c", mode="hint", tutor_mode="hint", cost_usd=1)]
    assert summarize_chain_strata(records) == summarize_chain_strata(records[::-1])
    assert summarize_chain_strata(records)["n_strata"] == 1


def test_empty_and_selection():
    assert summarize_chain_strata([])["rows"] == []
    result = summarize_chain_strata(fixture(), split_name="val", configs=["C3"])
    assert result["n_input"] == 10
    assert result["n_selected"] == 4
    assert result["n_strata"] == 3
    assert summarize_chain_strata(fixture(), configs=[])["n_selected"] == 0
    with pytest.raises(ValueError, match="known chain configs"):
        summarize_chain_strata([], configs=["bad"])


def test_jsonl_cli_and_strict_validation(tmp_path, capsys):
    path = tmp_path / "synthetic.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in fixture()), encoding="utf-8")
    expected = summarize_chain_strata(fixture(), split_name="val", configs=["C3"])
    assert summarize_chain_strata_jsonl(path, split_name="val", configs=["C3"]) == expected
    assert main([str(path), "--split", "val", "--config", "C3"]) == 0
    assert json.loads(capsys.readouterr().out) == expected
    for raw in ('{"id":"x","id":"y"}', 'NaN', '{broken'):
        path.write_text(raw, encoding="utf-8")
        with pytest.raises(ValueError):
            summarize_chain_strata_jsonl(path, split_name="absent")
    path.write_text("\n".join(json.dumps(row()) for _ in range(2)), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        summarize_chain_strata_jsonl(path, configs=["C0"])
