"""Synthetic denominator/coverage/provenance regression checks, offline only."""
from copy import deepcopy
from hashlib import sha256
import json

import pandas as pd
import pytest

from src.labeling import LATENCY_SCOPE, TIERS
from src.routing_eda import (INPUT_ROLES, _records, _verified_pins, digest,
                             routing_tables, validate_train_scope)


@pytest.fixture
def synthetic():
    selected = pd.DataFrame([
        dict(id="a", source="math_vi", split="train", group_id="ga", answer_type="number", question="1 + 1", level=2),
        dict(id="b", source="vigsm8k", split="train", group_id="gb", answer_type="number", question="2 + 2", level=None),
        dict(id="c", source="math_vi", split="train", group_id="gc", answer_type="number", question="3 + 3", level=5)])
    labels = pd.DataFrame([
        dict(id="a", correct_local=True, correct_flash=False, correct_pro=True, label=0),
        dict(id="b", correct_local=False, correct_flash=False, correct_pro=False, label=3),
        dict(id="c", correct_local=None, correct_flash=True, correct_pro=False, label=None)])
    obs = []
    for row in labels.to_dict("records"):
        source = selected.set_index("id").loc[row["id"], "source"]
        for tier in TIERS:
            unknown = row["id"] == "c" and tier == "local"
            obs.append(dict(id=row["id"], source=source, tier=tier, correct=row["correct_" + tier],
                            latency_s=None if unknown else 2., cost_usd=None if unknown else .2,
                            input_tokens=None if unknown else 10,
                            output_tokens=None if unknown else 2, thinking_tokens=3,
                            recorded_latency_scope=LATENCY_SCOPE, cost_basis="synthetic_estimate"))
    return selected, labels, pd.DataFrame(obs)


def row_for(tables, source="math_vi", tier="local"):
    table = tables["source_tier"]
    return table[table.source.eq(source) & table.tier.eq(tier)].iloc[0]


def test_unknown_answer_not_wrong_and_partial_telemetry_not_zero(synthetic):
    tables = routing_tables(*synthetic)
    row = row_for(tables)
    assert (row.scope_rows, row.correct, row.incorrect, row.unknown, row.correctness_observed) == (2, 1, 0, 1, 1)
    assert row.accuracy_observed == 1 and pd.isna(row.accuracy_full_scope)
    assert row.cost_observed == 1 and row.cost_missing == 1
    assert pd.isna(row.logged_cost_usd) and row.known_cost_subtotal_usd == .2
    assert row.latency_observed == 1 and row.latency_missing == 1
    assert row.latency_mean_observed_s == 2 and pd.isna(row.latency_mean_full_scope_s)
    assert row.latency_p50_s == 2 and row.latency_p95_s == 2
    assert pd.isna(row.billed_cost_usd)


def test_total_output_adds_reasoning_exactly_once_and_propagates_missing(synthetic):
    tables = routing_tables(*synthetic)
    obs = tables["response_observations"]
    assert obs.loc[obs.id.eq("a"), "total_output_tokens"].tolist() == [5, 5, 5]
    assert pd.isna(obs.loc[obs.id.eq("c") & obs.tier.eq("local"), "total_output_tokens"].iloc[0])
    token = tables["output_tokens"]
    stat = token[token.source.eq("math_vi") & token.tier.eq("local") & token.token_metric.eq("total_output")].iloc[0]
    assert stat.scope_rows == 2 and stat.observed == 1 and stat.missing == 1 and stat["mean"] == 5


def test_labels_include_empty_categories_and_unknown_separate_from_label3(synthetic):
    tables = routing_tables(*synthetic)
    counts = tables["source_labels"].set_index(["source", "label"])
    assert len(counts) == 10
    assert counts.loc[("math_vi", "unknown"), "rows"] == 1
    assert counts.loc[("math_vi", "3"), "rows"] == 0
    assert counts.loc[("vigsm8k", "3"), "rows"] == 1
    assert counts.loc[("math_vi", "0"), "share_of_source_scope"] == .5
    features = tables["question_features"].set_index("id")
    assert features.loc["a", "question_chars"] == 5 and features.loc["a", "question_whitespace_units"] == 3
    assert features.loc["a", "math_level"] == "2" and features.loc["b", "math_level"] == "not_applicable"


def test_json_null_serialization_preserves_float_precision(synthetic):
    tables = routing_tables(*synthetic)
    rows = _records(tables["source_tier"])
    json.dumps(rows, allow_nan=False)
    row = next(r for r in rows if r["source"] == "math_vi" and r["tier"] == "local")
    assert row["accuracy_full_scope"] is None and row["logged_cost_usd"] is None
    assert row["known_cost_subtotal_usd"] == .2


def test_diagnostic_does_not_mutate_supplied_frames(synthetic):
    originals = [frame.copy(deep=True) for frame in synthetic]
    routing_tables(*synthetic)
    for original, actual in zip(originals, synthetic):
        pd.testing.assert_frame_equal(original, actual)


@pytest.mark.parametrize("mutation", ["duplicate_dataset", "duplicate_labels", "heldout", "missing_slot", "duplicate_slot", "wrong_source", "wrong_verdict", "unknown_to3"])
def test_invalid_scope_or_join_fails_closed(synthetic, mutation):
    data, labels, obs = [f.copy(deep=True) for f in synthetic]
    if mutation == "duplicate_dataset": data = pd.concat([data, data.iloc[:1]], ignore_index=True)
    if mutation == "duplicate_labels": labels = pd.concat([labels, labels.iloc[:1]], ignore_index=True)
    if mutation == "heldout": data.loc[0, "split"] = "val"
    if mutation == "missing_slot": obs = obs.iloc[:-1]
    if mutation == "duplicate_slot": obs = pd.concat([obs, obs.iloc[:1]], ignore_index=True)
    if mutation == "wrong_source": obs.loc[0, "source"] = "other"
    if mutation == "wrong_verdict": obs.loc[0, "correct"] = False
    if mutation == "unknown_to3": labels.loc[2, "label"] = 3
    with pytest.raises(ValueError): routing_tables(data, labels, obs)


@pytest.mark.parametrize("field,value", [("correct", 1), ("output_tokens", -1), ("thinking_tokens", 1.5),
                                        ("input_tokens", True), ("latency_s", float("inf")), ("cost_usd", -.1)])
def test_invalid_normalized_values_rejected(synthetic, field, value):
    data, labels, obs = synthetic
    obs = obs.astype(object)
    obs.loc[0, field] = value
    with pytest.raises(ValueError): routing_tables(data, labels, obs)


def test_legacy_latency_scope_keeps_answer_valid_but_latency_unknown(synthetic):
    data, labels, obs = synthetic
    obs.loc[obs.id.eq("a") & obs.tier.eq("local"), "recorded_latency_scope"] = "legacy_unspecified"
    tables = routing_tables(data, labels, obs)
    row = row_for(tables)
    assert row.correctness_observed == 1 and row.latency_observed == 0 and pd.isna(row.latency_p50_s)


def test_nonmonotonic_evidence_keeps_existing_hash_attribution(synthetic):
    data, labels, obs = synthetic
    labels.loc[0, "correct_pro"] = False
    labels.loc[0, "response_record_sha256_pro"] = "a" * 64
    labels.loc[0, "manual_source_review_ledger_sha256_local"] = "b" * 64
    obs.loc[obs.id.eq("a") & obs.tier.eq("pro"), "correct"] = False
    tables = routing_tables(data, labels, obs)
    evidence = tables["nonmonotonic_evidence"].iloc[0]
    assert evidence.id == "a" and evidence.pattern == "T/F/F"
    assert evidence.response_record_sha256_pro == "a" * 64
    assert evidence.manual_source_review_ledger_sha256_local == "b" * 64
    assert not evidence.new_semantic_review


def expected_scope(data, ids):
    selected = data[data.id.isin(ids)]
    return dict(question_ids=len(ids), groups=selected.group_id.nunique(),
                source_counts=selected.source.value_counts().to_dict(),
                scope_ids_sha256=sha256(json.dumps(ids, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest())


def test_scope_validation_checks_group_membership_and_order(synthetic):
    data = synthetic[0]
    ids = data.id.tolist()
    expected = expected_scope(data, ids)
    assert len(validate_train_scope(data, ids, expected)) == 3
    with pytest.raises(ValueError, match="ordered-ID"):
        validate_train_scope(data, ids[::-1], expected)
    data = data.copy()
    data.loc[2, "group_id"] = "ga"
    ids = ["a", "b"]
    with pytest.raises(ValueError, match="cuts a dataset group"):
        validate_train_scope(data, ids, expected_scope(data, ids))


def test_scope_rejects_duplicate_or_heldout_or_wrongcounts(synthetic):
    data = synthetic[0]
    ids = data.id.tolist()
    expected = expected_scope(data, ids)
    with pytest.raises(ValueError): validate_train_scope(data, ["a", "a"], expected)
    data.loc[0, "split"] = "test"
    with pytest.raises(ValueError, match="train"):
        validate_train_scope(data, ids, expected)


def test_ingestion_pin_drift_blocks_before_shared_join(tmp_path):
    path = tmp_path / "input.json"
    path.write_text("synthetic")
    contract = dict(input_pins={r: dict(path=str(path), sha256=digest(path)) for r in INPUT_ROLES}, source_pins=[])
    assert len(_verified_pins(contract)) == len(INPUT_ROLES)
    path.write_text("drift")
    with pytest.raises(ValueError, match="input hash drift"):
        _verified_pins(contract)


def test_cli_shared_output_exclusive_directory_and_csv(tmp_path, monkeypatch, capsys):
    from scripts import audit_routing_eda
    audit = dict(status="synthetic", scope_rows=1, table_rows={"example": 1}, tables={"example": [{"x": None}]})
    calls = []
    def build(path):
        calls.append(path)
        return audit, {"example": pd.DataFrame([dict(x=None)])}
    monkeypatch.setattr(audit_routing_eda, "build_routing_eda", build)
    output = tmp_path / "new"
    args = ["--scope-contract", str(tmp_path / "scope"), "--output-dir", str(output)]
    assert audit_routing_eda.main(args) == 0
    assert json.loads((output / "audit.json").read_text()) == audit
    assert (output / "example.csv").exists()
    assert json.loads(capsys.readouterr().out)["scope_rows"] == 1
    assert len(calls) == 1
    with pytest.raises(ValueError, match="overwrite"):
        audit_routing_eda.main(args)
    assert len(calls) == 1
