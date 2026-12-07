"""Selection and observation boundaries, without model calls or real gold review."""
from copy import deepcopy
from hashlib import sha256
import json

import pandas as pd
import pytest

from src.routing_qualitative import TASK, packet_sha256, select_examples, build_qualitative_audit


@pytest.fixture
def fixture():
    dataset = pd.DataFrame([dict(id=str(i), source="synthetic", split="train", group_id="g" + str(i),
        question="Câu hỏi giả lập số " + str(i), answer_type="number") for i in range(14)])
    features = dataset.drop(columns=["question"]).copy()
    features["label"] = ["0"] * 11 + ["1", "2", "unknown"]
    cases, counts = select_examples(features, dataset)
    packet = dict(schema_version="routing-qualitative-packet-v1", task_id=TASK, seed=42, per_label=10,
        cases=cases, eligible_label_counts=counts, scope=dict(rows=14, groups=14, responses=42),
        selected_ids_sha256=packet_sha256([case["id"] for case in cases]),
        dataset_identity=dict(dataset_version="synthetic"), input_audit=dict(path="synthetic", sha256="0" * 64))
    return dataset, features, packet


def ledger_for(packet):
    case = packet["cases"][0]
    return dict(schema_version="question-observations-v1", task_id=TASK,
        packet_sha256=packet_sha256(packet), reviewer="assistant_session", human_review=False,
        scope="question_text_features_only", observations=[dict(id=case["id"],
        case_sha256=case["case_sha256"], question_sha256=case["question_sha256"],
        observation_status="assistant_observed", evidence_span="Câu hỏi giả lập", observed_features=["synthetic"],
        observation="Chỉ kiểm test, không là quan sát dữ liệu thật.")])


def test_selection_is_row_order_independent_and_preserves_unicode(fixture):
    dataset, features, packet = fixture
    cases, counts = select_examples(features.iloc[::-1], dataset.iloc[::-1])
    assert cases == packet["cases"] and counts == packet["eligible_label_counts"]
    assert len(cases) == 12 and len({case["id"] for case in cases}) == 12
    assert counts["unknown"] == 1 and not any(case["label"] == "3" for case in cases)
    assert all(case["question_sha256"] == sha256(case["question"].encode()).hexdigest() for case in cases)
    different, _ = select_examples(features, dataset, seed=7)
    assert [case["id"] for case in different] != [case["id"] for case in cases]


def test_selection_is_not_review_and_empty_label_is_unobserved(fixture):
    _, _, packet = fixture
    audit, tables = build_qualitative_audit(packet)
    assert audit["selected_rows"] == 12 and audit["observed_rows"] == 0
    assert audit["not_reviewed_rows"] == 12 and audit["unobserved_labels"] == ["3"]
    row = tables["coverage"].set_index("label").loc["unknown"]
    assert row.eligible_rows == 1 and row.selected_rows == 0
    assert tables["feature_counts"].empty and tables["cases"].review_status.eq("not_reviewed").all()


def test_partial_question_observations_have_separate_denominators(fixture):
    _, _, packet = fixture
    before = deepcopy(packet)
    audit, tables = build_qualitative_audit(packet, ledger_for(packet))
    assert packet == before and audit["observed_rows"] == 1 and audit["not_reviewed_rows"] == 11
    assert audit["labels_changed"] == audit["new_answer_grading_decisions"] == 0
    assert tables["feature_counts"].iloc[0].label_observed_rows == 1
    assert audit["human_review"] is False and audit["heldout_metrics"] is None


@pytest.mark.parametrize("mutation", ["heldout", "duplicate", "source", "missing_label"])
def test_invalid_input_selection_fails(fixture, mutation):
    dataset, features, _ = fixture
    if mutation == "heldout": features.loc[0, "split"] = "test"
    if mutation == "duplicate": features.loc[1, "id"] = features.loc[0, "id"]
    if mutation == "source": features.loc[0, "source"] = "other"
    if mutation == "missing_label": features.loc[0, "label"] = None
    with pytest.raises(ValueError): select_examples(features, dataset)


@pytest.mark.parametrize("mutation", ["duplicate", "question_hash", "case_hash", "excerpt", "wrong_packet",
                                     "human", "scope", "inject_label", "empty_notes", "duplicate_tags"])
def test_invalid_observation_ledger_fails_closed(fixture, mutation):
    _, _, packet = fixture
    ledger = ledger_for(packet)
    row = ledger["observations"][0]
    if mutation == "duplicate": ledger["observations"].append(deepcopy(row))
    if mutation == "question_hash": row["question_sha256"] = "0" * 64
    if mutation == "case_hash": row["case_sha256"] = "0" * 64
    if mutation == "excerpt": row["evidence_span"] = "Not present in question"
    if mutation == "wrong_packet": ledger["packet_sha256"] = "0" * 64
    if mutation == "human": ledger["human_review"] = True
    if mutation == "scope": ledger["scope"] = "gold_review"
    if mutation == "inject_label": row["label"] = "3"
    if mutation == "empty_notes": row["observation"] = ""
    if mutation == "duplicate_tags": row["observed_features"] *= 2
    with pytest.raises(ValueError): build_qualitative_audit(packet, ledger)


def test_case_text_tampering_and_false_review_default_fail(fixture):
    _, _, packet = fixture
    altered = deepcopy(packet)
    altered["cases"][0]["question"] += " khác"
    with pytest.raises(ValueError): build_qualitative_audit(altered)
    altered = deepcopy(packet)
    altered["cases"][0]["review_status"] = "reviewed"
    with pytest.raises(ValueError): build_qualitative_audit(altered)


def test_all_unknown_scope_has_zero_selected_without_label3():
    dataset = pd.DataFrame([dict(id="a", source="s", split="train", group_id="g", question="Câu giả lập", answer_type="number")])
    features = dataset.drop(columns=["question"]).assign(label="unknown")
    cases, counts = select_examples(features, dataset)
    packet = dict(schema_version="routing-qualitative-packet-v1", task_id=TASK, seed=42, per_label=10,
        cases=cases, eligible_label_counts=counts, scope=dict(rows=1, groups=1, responses=3),
        selected_ids_sha256=packet_sha256([]), dataset_identity={}, input_audit={})
    audit, tables = build_qualitative_audit(packet)
    assert audit["selected_rows"] == 0 and audit["label_counts"]["3"] == 0
    assert tables["cases"].empty


def test_audit_hash_drift_fails_before_reading_other_pins(tmp_path):
    from src.routing_qualitative import prepare_qualitative_packet
    path = tmp_path / "audit.json"
    path.write_text(json.dumps({"status": "irrelevant"}))
    with pytest.raises(ValueError, match="hash drift"):
        prepare_qualitative_packet(path, "0" * 64)
