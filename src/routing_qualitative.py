"""Hash-bound question examples from an existing train-only routing audit.

Observations describe question text, not answer correctness or routing targets.
Selection never implies review; missing labels never become label 3.
"""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

import pandas as pd

from src.labeling import load_dataset

TASK = "EDA-01-ROUTING/QUALITATIVE"
LABELS = ("0", "1", "2", "3", "unknown")


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def packet_sha256(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def select_examples(features, dataset, *, seed=42, per_label=10):
    """Select stable examples independently of row order or pandas RNG version."""
    if type(seed) is not int or type(per_label) is not int or per_label < 1:
        raise ValueError("Integer seed and positive per-label cap required")
    features, dataset = pd.DataFrame(features).copy(), pd.DataFrame(dataset)
    if features.empty or features.id.duplicated().any() or dataset.id.duplicated().any():
        raise ValueError("Unique nonempty feature and dataset IDs required")
    if (not features.split.eq("train").all() or set(features.id) - set(dataset.id)
            or not features.id.map(lambda x: isinstance(x, str) and bool(x)).all()):
        raise ValueError("Examples must be known train IDs")
    if not features.label.map(lambda x: isinstance(x, str) and x in LABELS).all():
        raise ValueError("Explicit string labels required; missing is not label 3")
    by_id = dataset.set_index("id")
    for row in features.itertuples():
        original = by_id.loc[row.id]
        if any(original[field] != getattr(row, field) for field in ("source", "split", "group_id")):
            raise ValueError("Dataset/feature identity mismatch")
    counts = {label: int(features.label.eq(label).sum()) for label in LABELS}
    cases = []
    for label in LABELS[:-1]:
        group = features[features.label.eq(label)].copy()
        group["selection_key"] = group.id.map(
            lambda identifier: sha256(f"{seed}\0{label}\0{identifier}".encode()).hexdigest())
        for row in group.sort_values(["selection_key", "id"]).head(per_label).to_dict("records"):
            question = by_id.loc[row["id"], "question"]
            if not isinstance(question, str) or not question.strip():
                raise ValueError("Question must be nonempty text")
            case = {key: row[key] for key in ("id", "source", "split", "group_id", "label")}
            case.update(question=question, question_sha256=sha256(question.encode()).hexdigest(),
                        question_chars=len(question), question_whitespace_units=len(question.split()),
                        answer_type=str(by_id.loc[row["id"], "answer_type"]),
                        math_level=str(row.get("math_level", "unknown")), review_status="not_reviewed")
            case["case_sha256"] = packet_sha256(case)
            cases.append(case)
    return cases, counts


def prepare_qualitative_packet(audit_path, expected_audit_sha256, *, seed=42, per_label=10):
    audit_path = Path(audit_path).resolve()
    if digest(audit_path) != expected_audit_sha256:
        raise ValueError("Input audit hash drift")
    audit = json.loads(audit_path.read_text())
    if (audit.get("status") != "TRAIN70_REVIEWED_DIAGNOSTIC_ONLY"
            or audit.get("scope_rows") != 70 or audit.get("scope_groups") != 69
            or audit.get("physical_response_records") != 210):
        raise ValueError("Expected the frozen train70 audit")
    for pin in audit["input_pins"]:
        if digest(pin["path"]) != pin["sha256"]:
            raise ValueError("Pinned input drift: " + pin["path"])
    dataset_pin = next(pin for pin in audit["input_pins"] if pin["role"] == "dataset")
    dataset, identity = load_dataset(dataset_pin["path"])
    if any(audit[key] != value for key, value in identity.items()):
        raise ValueError("Dataset identity differs from audited dataset")
    features = pd.DataFrame(audit["tables"]["question_features"])
    if len(features) != 70 or features.group_id.nunique() != 69:
        raise ValueError("Feature inventory drift")
    cases, counts = select_examples(features, dataset, seed=seed, per_label=per_label)
    if {key: value for key, value in counts.items() if value} != audit["label_counts"]:
        raise ValueError("Feature label counts differ from audit")
    return {"schema_version": "routing-qualitative-packet-v1", "task_id": TASK,
            "seed": seed, "per_label": per_label,
            "input_audit": {"path": str(audit_path), "sha256": expected_audit_sha256},
            "dataset_identity": identity, "scope": {"rows": 70, "groups": 69, "responses": 210},
            "eligible_label_counts": counts,
            "selection_method": "sha256(seed + NUL + label + NUL + id), ascending; ID tie-break",
            "selected_ids_sha256": packet_sha256([case["id"] for case in cases]), "cases": cases}


def build_qualitative_audit(packet, observations=None):
    """Validate question-only observations and return JSON plus pandas views."""
    if packet.get("task_id") != TASK or packet.get("schema_version") != "routing-qualitative-packet-v1":
        raise ValueError("Unsupported qualitative packet")
    cases = packet["cases"]
    ids = [case["id"] for case in cases]
    if len(ids) != len(set(ids)) or packet_sha256(ids) != packet["selected_ids_sha256"]:
        raise ValueError("Selected IDs drift or duplicates")
    counts = packet["eligible_label_counts"]
    if (set(counts) != set(LABELS) or any(type(n) is not int or n < 0 for n in counts.values())
            or sum(counts.values()) != packet["scope"]["rows"]
            or type(packet["per_label"]) is not int or packet["per_label"] < 1):
        raise ValueError("Invalid eligible scope or cap")
    for case in cases:
        body = {key: value for key, value in case.items() if key != "case_sha256"}
        if (packet_sha256(body) != case["case_sha256"] or case["split"] != "train"
                or case["label"] not in LABELS[:-1] or case["review_status"] != "not_reviewed"
                or sha256(case["question"].encode()).hexdigest() != case["question_sha256"]):
            raise ValueError("Case hash/scope/default review state drift")
    for label in LABELS[:-1]:
        if sum(case["label"] == label for case in cases) != min(counts[label], packet["per_label"]):
            raise ValueError("Selected label counts differ from selection contract")
    packet_hash = packet_sha256(packet)
    ledger = observations
    if ledger is not None and (ledger.get("schema_version") != "question-observations-v1"
            or ledger.get("task_id") != TASK or ledger.get("packet_sha256") != packet_hash
            or ledger.get("scope") != "question_text_features_only"
            or ledger.get("reviewer") != "assistant_session" or ledger.get("human_review") is not False):
        raise ValueError("Observation ledger attribution or packet hash mismatch")
    rows = [] if ledger is None else ledger["observations"]
    if not isinstance(rows, list) or len({row["id"] for row in rows}) != len(rows):
        raise ValueError("Duplicate observation ID")
    by_id = {case["id"]: case for case in cases}
    by_observation = {}
    for row in rows:
        case = by_id.get(row["id"])
        tags, span = row.get("observed_features"), row.get("evidence_span")
        if (set(row) != {"id", "case_sha256", "question_sha256", "observation_status",
                        "evidence_span", "observed_features", "observation"}
                or case is None or row.get("case_sha256") != case["case_sha256"]
                or row.get("question_sha256") != case["question_sha256"]
                or row.get("observation_status") != "assistant_observed"
                or not isinstance(span, str) or len(span.strip()) < 8 or span not in case["question"]
                or not isinstance(row.get("observation"), str) or not row["observation"].strip()
                or not isinstance(tags, list) or not tags or len(tags) != len(set(tags))
                or not all(isinstance(tag, str) and tag.strip() for tag in tags)):
            raise ValueError("Observation identity, literal excerpt, notes or tags invalid")
        by_observation[row["id"]] = row
    columns = ["id", "source", "split", "group_id", "label", "question", "question_sha256",
               "question_chars", "question_whitespace_units", "answer_type", "math_level",
               "review_status", "case_sha256", "observation_status", "evidence_span",
               "observed_features", "observation"]
    frame = pd.DataFrame([{**case, "observation_status": "not_reviewed", "evidence_span": None,
                           "observed_features": [], "observation": None,
                           **by_observation.get(case["id"], {})} for case in cases], columns=columns)
    coverage = pd.DataFrame([{"label": label, "eligible_rows": counts[label],
        "selected_rows": sum(case["label"] == label for case in cases),
        "observed_rows": int((frame.label.eq(label) & frame.observation_status.eq("assistant_observed")).sum())}
        for label in LABELS])
    coverage["not_reviewed_rows"] = coverage.selected_rows - coverage.observed_rows
    source_rows, feature_rows = [], []
    for source in sorted(frame.source.unique()):
        for label in LABELS:
            selected = frame[frame.source.eq(source) & frame.label.eq(label)]
            source_rows.append({"source": source, "label": label, "selected_rows": len(selected),
                                "observed_rows": int(selected.observation_status.eq("assistant_observed").sum())})
    for label in LABELS:
        selected = frame[frame.label.eq(label) & frame.observation_status.eq("assistant_observed")]
        tags = sorted({tag for values in selected.observed_features for tag in values})
        for tag in tags:
            feature_rows.append({"feature": tag, "label": label,
                "observations_with_feature": sum(tag in values for values in selected.observed_features),
                "label_observed_rows": len(selected)})
    tables = {"coverage": coverage, "source_labels": pd.DataFrame(source_rows),
              "feature_counts": pd.DataFrame(feature_rows, columns=["feature", "label",
                                    "observations_with_feature", "label_observed_rows"]), "cases": frame}
    audit = {"schema_version": "routing-qualitative-audit-v1", "task_id": TASK,
             "status": "QUESTION_FEATURE_OBSERVATIONS_ONLY", "seed": packet["seed"],
             "scope_rows": packet["scope"]["rows"], "selected_rows": len(cases),
             "observed_rows": len(rows), "not_reviewed_rows": len(cases) - len(rows),
             "label_counts": {label: int(frame.label.eq(label).sum()) for label in LABELS},
             "unobserved_labels": [label for label in LABELS[:-1] if counts[label] == 0],
             "packet_sha256": packet_hash, "input_audit": packet["input_audit"],
             "dataset_identity": packet["dataset_identity"], "reviewer": "assistant_session" if rows else None,
             "human_review": False, "new_answer_grading_decisions": 0, "labels_changed": 0,
             "provider_requests": 0, "generation_calls": 0, "training_runs": 0,
             "heldout_metrics": None, "observations_ledger_sha256": packet_sha256(ledger) if ledger else None,
             "limitations": ["Selected development examples; not population estimates or trained features",
                             "Question text observations do not verify gold or response correctness",
                             "Tags may overlap; percentages must use observed label rows",
                             "Label2 has one eligible example; label3 is unobserved in train70"],
             "tables": {name: table.to_dict("records") for name, table in tables.items()}}
    return audit, tables
