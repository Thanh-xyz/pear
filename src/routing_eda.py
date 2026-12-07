"""Train-only diagnostics of existing reviewed routing observations.

This module performs no inference, new review, label export, or heldout analysis.
Logged public-list costs are estimates; local API fees exclude hardware. Recorded
latency includes collection-time limiting/counting/retries and is not deployment
latency. Missing observations retain their coverage and never become incorrect.
"""
from __future__ import annotations

from hashlib import sha256
import json
import math
from numbers import Real
from pathlib import Path

import pandas as pd

from src.labeling import LATENCY_SCOPE, TIERS, load_dataset, read_jsonl_strict
from src.manual_adjudication import record_sha256
from src.metrics import summarize_observations
from src.multisource_labels import build_labels_from_manifest

ROOT = Path(__file__).resolve().parents[1]
LABELS = ("0", "1", "2", "3", "unknown")
STATUS = "TRAIN70_REVIEWED_DIAGNOSTIC_ONLY"
INPUT_ROLES = ("dataset", "contract", "scope", "response_manifest", "prior_summary",
               "shared_join", "shared_labels", "shared_metrics")


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def _records(frame):
    """Keep JSON nulls instead of pandas NA/NaN and preserve numeric precision."""
    rows = frame.astype(object).where(pd.notna(frame), None).to_dict("records")
    return json.loads(json.dumps(rows, ensure_ascii=False, allow_nan=False))


def _number(value, *, integer=False):
    if value is None or pd.isna(value):
        return None
    if (isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value)
            or value < 0 or (integer and int(value) != value)):
        raise ValueError("Invalid normalized diagnostic telemetry")
    return int(value) if integer else float(value)


def _label(value):
    if value is None or pd.isna(value):
        return "unknown"
    if isinstance(value, bool) or value not in (0, 1, 2, 3):
        raise ValueError("Invalid routing label")
    return str(int(value))


def _correct(value):
    if value is None or pd.isna(value):
        return None
    # pandas nullable booleans can be numpy.bool_. Numeric 0/1 are not verdicts.
    if type(value).__name__ not in ("bool", "bool_"):
        raise ValueError("Correctness must be boolean or missing")
    return bool(value)


def validate_train_scope(dataset, scope_ids, expected):
    """Validate the declared full scope without selecting complete cases."""
    frame = pd.DataFrame(dataset)
    if (not isinstance(scope_ids, list) or not scope_ids or len(set(scope_ids)) != len(scope_ids)
            or any(not isinstance(i, str) or not i for i in scope_ids)
            or frame.id.duplicated().any() or set(scope_ids) - set(frame.id)):
        raise ValueError("Scope needs unique known string IDs")
    selected = frame.set_index("id").loc[scope_ids].reset_index()
    if not selected.split.eq("train").all():
        raise ValueError("Routing diagnostic is restricted to train")
    if (selected.group_id.isna().any() or not selected.group_id.map(
            lambda v: isinstance(v, str) and bool(v.strip())).all()):
        raise ValueError("Missing group identity")
    if len(selected) != expected["question_ids"] or selected.group_id.nunique() != expected["groups"]:
        raise ValueError("Scope row/group counts drift")
    counts = {str(k): int(v) for k, v in selected.source.value_counts().items()}
    if counts != expected["source_counts"]:
        raise ValueError("Scope source counts drift")
    if sha256(json.dumps(scope_ids, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest() != expected["scope_ids_sha256"]:
        raise ValueError("Scope ordered-ID hash drift")
    # No heldout text/gold is inspected: only ID/group membership is checked.
    if set(frame.loc[frame.group_id.isin(selected.group_id), "id"]) != set(scope_ids):
        raise ValueError("Diagnostic scope cuts a dataset group")
    return selected


def _distribution(values):
    values = pd.Series(list(values), dtype="float64").dropna()
    return {"observed": len(values), "mean": float(values.mean()) if len(values) else None,
            "p50": float(values.median()) if len(values) else None,
            "p95": float(values.quantile(.95)) if len(values) else None,
            "minimum": float(values.min()) if len(values) else None,
            "maximum": float(values.max()) if len(values) else None}


def routing_tables(selected_dataset, reviewed_labels, observations, *, provenance=None):
    """Pure pandas aggregation used by the audit and synthetic tests.

    Every scope ID must have one observation slot per tier, including missing
    answer/telemetry slots. The actual train70 audit additionally requires the
    reviewed join to match its already verified complete scope and label counts.
    """
    selected = pd.DataFrame(selected_dataset).copy()
    labels = pd.DataFrame(reviewed_labels).copy()
    obs = pd.DataFrame(observations).copy()
    if (selected.empty or labels.empty or selected.id.duplicated().any()
            or labels.id.duplicated().any() or not selected.split.eq("train").all()
            or set(selected.id) != set(labels.id)):
        raise ValueError("Unique train-only dataset/label scope is required")
    required = {"id", "tier", "source", "correct", "latency_s", "cost_usd",
                "input_tokens", "output_tokens", "thinking_tokens"}
    if not required.issubset(obs) or obs.duplicated(["id", "tier"]).any():
        raise ValueError("Observation fields/ID-tier slots invalid or duplicate")
    expected_pairs = {(i, t) for i in selected.id for t in TIERS}
    if set(zip(obs.id, obs.tier)) != expected_pairs:
        raise ValueError("Exactly one observation slot per scope ID/tier is required")
    sources_by_id = selected.set_index("id").source
    if not all(sources_by_id[r.id] == r.source for r in obs.itertuples()):
        raise ValueError("Observation source identity mismatch")
    label_index = labels.set_index("id")
    for row in labels.to_dict("records"):
        values = [_correct(row["correct_" + tier]) for tier in TIERS]
        expected_label = next((str(i) for i, v in enumerate(values) if v), "3") if all(
            v is not None for v in values) else "unknown"
        if _label(row["label"]) != expected_label:
            raise ValueError("Reviewed label is inconsistent with full triple validity")
    for row in obs.to_dict("records"):
        if _correct(row["correct"]) != _correct(label_index.loc[row["id"], "correct_" + row["tier"]]):
            raise ValueError("Observation verdict differs from reviewed label join")
    obs["correct"] = pd.array([_correct(v) for v in obs.correct], dtype="boolean")
    for field in ("latency_s", "cost_usd", "input_tokens", "output_tokens", "thinking_tokens"):
        obs[field] = [_number(v, integer=field.endswith("_tokens")) for v in obs[field]]
    if "recorded_latency_scope" in obs:
        obs.loc[~obs.recorded_latency_scope.eq(LATENCY_SCOPE), "latency_s"] = None
    obs["total_output_tokens"] = [None if pd.isna(v) or pd.isna(t) else int(v) + int(t)
                                  for v, t in zip(obs.output_tokens, obs.thinking_tokens)]
    features = selected[["id", "source", "split", "group_id", "answer_type"]].copy()
    features["math_level"] = selected.get("level", pd.Series(None, index=selected.index, dtype=object)).map(
        lambda v: "unknown" if pd.isna(v) else str(int(v)) if isinstance(v, Real) and float(v).is_integer() else str(v))
    features.loc[~features.source.eq("math_vi"), "math_level"] = "not_applicable"
    if not selected.question.map(lambda v: isinstance(v, str) and bool(v.strip())).all():
        raise ValueError("Question text must be nonempty")
    features["question_chars"] = selected.question.str.len()
    features["question_whitespace_units"] = selected.question.str.split().str.len()
    features["label"] = features.id.map(labels.set_index("id").label.map(_label))
    features["evidence_scope"] = "existing_reviewed_development_observations_no_new_review"
    coverage, source_tier, token_rows = [], [], []
    sources = sorted(features.source.unique())
    for tier in TIERS:
        g = obs[obs.tier.eq(tier)]
        coverage.append({"tier": tier, "scope_ids": len(selected), "observation_slots": len(g),
                         "correctness_observed": int(g.correct.notna().sum()),
                         "correctness_missing": int(g.correct.isna().sum()),
                         "telemetry_usage_observed": int(g.input_tokens.notna().sum()),
                         "reviewed_label_assigned": int(features.label.ne("unknown").sum()),
                         "reviewed_label_unknown": int(features.label.eq("unknown").sum())})
        for source in sources:
            g = obs[obs.tier.eq(tier) & obs.source.eq(source)]
            metric = summarize_observations(g[["correct", "cost_usd", "latency_s"]])
            latency = _distribution(g.latency_s)
            bases = sorted(g.cost_basis.dropna().unique()) if "cost_basis" in g else ["unknown"]
            source_tier.append({"source": source, "tier": tier, "scope_rows": len(g),
                "correct": int(g.correct.eq(True).sum()), "incorrect": int(g.correct.eq(False).sum()),
                "unknown": int(g.correct.isna().sum()), "correctness_observed": metric["correct_observed"],
                "accuracy_observed": metric["accuracy"],
                "accuracy_full_scope": metric["accuracy"] if metric["correct_observed"] == len(g) else None,
                "cost_observed": metric["cost_observed"], "cost_missing": metric["cost_missing"],
                "logged_cost_usd": metric["cost_usd"], "known_cost_subtotal_usd": metric["known_cost_subtotal_usd"],
                "cost_basis": "; ".join(bases), "billed_cost_usd": None,
                "latency_observed": metric["latency_observed"], "latency_missing": metric["latency_missing"],
                "latency_mean_observed_s": latency["mean"],
                "latency_mean_full_scope_s": latency["mean"] if latency["observed"] == len(g) else None,
                "latency_p50_s": metric["latency_p50_s"], "latency_p95_s": metric["latency_p95_s"],
                "latency_scope": LATENCY_SCOPE})
            for field, name in (("input_tokens", "input"), ("output_tokens", "visible_output"),
                                ("thinking_tokens", "reasoning_output"), ("total_output_tokens", "total_output")):
                stat = _distribution(g[field])
                token_rows.append({"source": source, "tier": tier, "token_metric": name,
                                   "scope_rows": len(g), "missing": len(g) - stat["observed"], **stat})
    label_rows, length_rows, level_rows = [], [], []
    for source in sources:
        g = features[features.source.eq(source)]
        for label in LABELS:
            n = int(g.label.eq(label).sum())
            label_rows.append({"source": source, "label": label, "rows": n,
                               "source_rows": len(g), "share_of_source_scope": n / len(g)})
    for label in LABELS:
        g = features[features.label.eq(label)]
        for metric in ("question_chars", "question_whitespace_units"):
            length_rows.append({"label": label, "length_metric": metric, "scope_rows": len(g),
                                **_distribution(g[metric])})
    math = features[features.source.eq("math_vi")]
    for level in sorted(math.math_level.unique()):
        g = math[math.math_level.eq(level)]
        for label in LABELS:
            level_rows.append({"math_level": level, "label": label, "rows": int(g.label.eq(label).sum()),
                               "level_rows": len(g), "scope": "observed_math_train_subset"})
    patterns, nonmonotonic = [], []
    for item in features.to_dict("records"):
        row = label_index.loc[item["id"]]
        values = [_correct(row["correct_" + t]) for t in TIERS]
        pattern = "/".join("?" if v is None else "T" if v else "F" for v in values)
        patterns.append({"id": item["id"], "source": item["source"], "pattern": pattern})
        if values[0] is True and values[2] is False:
            evidence = {"id": item["id"], "source": item["source"], "pattern": pattern,
                        "correct_local": True, "correct_pro": False, "new_semantic_review": False}
            for tier in TIERS:
                evidence.update({key + "_" + tier: row.get(key + "_" + tier) for key in (
                    "response_source_id", "response_source_path", "raw_response_file_sha256", "response_record",
                    "response_record_sha256", "response_text_sha256", "manual_review_id", "grade_source",
                    "manual_review_ledger_sha256", "manual_source_review_ledger_sha256")})
            nonmonotonic.append(evidence)
    pattern_frame = pd.DataFrame(patterns)
    pattern_counts = pattern_frame.groupby(["source", "pattern"], sort=True).size().rename("rows").reset_index()
    pattern_counts["source_rows"] = pattern_counts.source.map(features.source.value_counts()).astype(int)
    tables = {"coverage": pd.DataFrame(coverage), "provenance": pd.DataFrame(provenance or []),
              "source_tier": pd.DataFrame(source_tier), "source_labels": pd.DataFrame(label_rows),
              "label_lengths": pd.DataFrame(length_rows), "math_level_labels": pd.DataFrame(level_rows),
              "output_tokens": pd.DataFrame(token_rows), "correctness_patterns": pattern_counts,
              "nonmonotonic_evidence": pd.DataFrame(nonmonotonic, columns=list(nonmonotonic[0]) if nonmonotonic
                                                    else ["id", "source", "pattern", "correct_local", "correct_pro", "new_semantic_review"]),
              "response_observations": obs.sort_values(["source", "tier", "id"]).reset_index(drop=True),
              "question_features": features.sort_values(["source", "id"]).reset_index(drop=True)}
    return tables


def _verified_pins(contract):
    pins = []
    for role in INPUT_ROLES:
        pin = contract["input_pins"][role]
        if not Path(pin["path"]).is_file() or digest(pin["path"]) != pin["sha256"]:
            raise ValueError("Diagnostic input hash drift: " + role)
        pins.append({"role": role, **pin})
    for pin in contract["source_pins"]:
        if not Path(pin["path"]).is_file() or digest(pin["path"]) != pin["sha256"]:
            raise ValueError("Diagnostic source hash drift")
        pins.append(pin)
    return pins


def build_routing_eda(scope_contract_path):
    """Return (JSON audit including tables, dict[str, pandas.DataFrame])."""
    scope_contract_path = Path(scope_contract_path)
    scope_contract = json.loads(scope_contract_path.read_text())
    pins = _verified_pins(scope_contract)
    paths = {role: scope_contract["input_pins"][role]["path"] for role in INPUT_ROLES}
    dataset, identity = load_dataset(paths["dataset"])
    selection = json.loads(Path(paths["scope"]).read_text())
    if any(selection.get(k) != v for k, v in identity.items()) or selection.get("split") != "train":
        raise ValueError("Pinned selection identity/split mismatch")
    expected = scope_contract["scope"]
    if (scope_contract["task_id"] != "EDA-01-ROUTING/TRAIN70-DIAGNOSTIC"
            or expected["question_ids"] != 70 or expected["groups"] != 69
            or expected["label_counts_from_existing_verified_summary"] != {"0": 35, "1": 34, "2": 1}):
        raise ValueError("Expected frozen train70 diagnostic contract")
    selected = validate_train_scope(dataset, selection["selected_ids"], expected)
    contract = json.loads(Path(paths["contract"]).read_text())
    labels, summary, findings = build_labels_from_manifest(dataset, identity, paths["response_manifest"],
        contract=contract, scope_ids=selection["selected_ids"], apply_manual=True)
    prior = json.loads(Path(paths["prior_summary"]).read_text())["summary"]
    for key in ("scope_rows", "assigned_rows", "unknown_rows", "label_counts", "per_tier",
                "response_findings", "finding_ids", "nonmonotonic_local_correct_pro_wrong"):
        if summary[key] != prior[key]:
            raise ValueError("Reviewed join differs from verified prior summary: " + key)
    if summary["assigned_rows"] != 70 or summary["unknown_rows"] != 0:
        raise ValueError("Frozen reviewed train70 scope is incomplete")
    manifest_path = Path(paths["response_manifest"])
    manifest = json.loads(manifest_path.read_text())
    by_id = labels.set_index("id")
    obs, provenance, seen = [], [], set()
    declared_pins = {(str(Path(p["path"]).resolve()), p["sha256"]) for p in scope_contract["source_pins"]}
    for source in manifest["sources"]:
        tier, source_id = source["tier"], source["source_id"]
        raw_path = (manifest_path.parent / source["path"]).resolve()
        ledger_path = (manifest_path.parent / source["manual_review_ledger"]).resolve()
        if not {(str(raw_path), source["sha256"]),
                (str(ledger_path), source["manual_review_sha256"])} <= declared_pins:
            raise ValueError("Manifest source is missing from diagnostic pins")
        rows = read_jsonl_strict(raw_path)
        if len({r["id"] for r in rows}) != len(rows):
            raise ValueError("Duplicate raw source ID; no last-write-wins telemetry")
        provenance.append({"source_id": source_id, "tier": tier, "records": len(rows),
            "raw_path": str(raw_path), "raw_sha256": source["sha256"],
            "derived_review_path": str(ledger_path), "derived_review_sha256": source["manual_review_sha256"],
            "model": contract["tiers"][tier]["model"],
            "generation_config_sha256": contract["tiers"][tier]["generation_config_sha256"]})
        for record_no, raw in enumerate(rows, 1):
            identifier = raw["id"]
            if identifier not in by_id.index or (identifier, tier) in seen:
                raise ValueError("Raw observation outside scope or duplicate ID-tier")
            seen.add((identifier, tier))
            reviewed = by_id.loc[identifier]
            if (reviewed["response_source_id_" + tier] != source_id
                    or reviewed["response_record_" + tier] != record_no
                    or reviewed["response_record_sha256_" + tier] != record_sha256(raw)):
                raise ValueError("Raw telemetry does not match reviewed physical response")
            extra = raw.get("extra") or {}
            row = {"id": identifier, "source": reviewed["source"], "tier": tier,
                "correct": reviewed["correct_" + tier], "response_source_id": source_id,
                "response_record": record_no, "raw_response_file_sha256": source["sha256"],
                "response_record_sha256": reviewed["response_record_sha256_" + tier],
                "response_text_sha256": reviewed["response_text_sha256_" + tier],
                "grade_source": reviewed["grade_source_" + tier],
                "manual_review_id": reviewed["manual_review_id_" + tier],
                "manual_review_ledger_sha256": reviewed["manual_review_ledger_sha256_" + tier],
                "manual_source_review_ledger_sha256": reviewed["manual_source_review_ledger_sha256_" + tier],
                "human_review": reviewed["manual_human_review_" + tier],
                "independent_review": reviewed["manual_independent_reviewer_" + tier],
                "cost_basis": ("logged_local_api_fee_excludes_hardware" if tier == "local" else
                               extra.get("cost_basis", "unknown")),
                "recorded_latency_scope": extra.get("latency_scope"), "billed_cost_usd": None}
            row.update({field: reviewed[field + "_" + tier] for field in
                        ("cost_usd", "latency_s", "input_tokens", "output_tokens", "thinking_tokens")})
            obs.append(row)
    if len(obs) != expected["physical_response_records"] or len(provenance) != 9:
        raise ValueError("Physical observation inventory differs from scope contract")
    tables = routing_tables(selected, labels, obs, provenance=provenance)
    runtime_pins = [{"role": "evaluation_runtime", "path": str(ROOT / p), "sha256": digest(ROOT / p)} for p in
        ("src/routing_eda.py", "src/answer_extract.py", "src/manual_adjudication.py", "src/data_adapters.py")]
    audit = {"schema_version": "routing-eda-train70-v1", "status": STATUS,
        "task_id": scope_contract["task_id"], "seed": expected["seed"], **identity,
        "scope_contract_sha256": digest(scope_contract_path), "scope_ids_sha256": expected["scope_ids_sha256"],
        "scope_rows": len(selected), "scope_groups": int(selected.group_id.nunique()),
        "physical_response_records": len(obs), "physical_sources": len(provenance),
        "assigned_rows": summary["assigned_rows"], "unknown_rows": summary["unknown_rows"],
        "label_counts": summary["label_counts"], "response_findings": len(findings),
        "response_finding_ids": len({f["id"] for f in findings}), "findings": findings,
        "nonmonotonic_local_correct_pro_wrong": len(tables["nonmonotonic_evidence"]),
        "nonmonotonic_denominator": len(selected), "input_pins": pins + runtime_pins,
        "tables": {name: _records(table) for name, table in tables.items()},
        "table_rows": {name: len(table) for name, table in tables.items()},
        "cost_basis": "logged local API fee/public-list cloud modeled estimate; billed and hardware unknown",
        "billed_cost_usd": None, "hardware_cost_usd": None, "latency_scope": LATENCY_SCOPE,
        "latency_limit": "includes deliberate limiter/counting/retries/collection pauses; not deployment latency",
        "review_attribution": "existing assistant context-aware final-only decisions; no new human/blind/independent semantic review",
        "limitations": scope_contract["interpretation_limits"], "production_labels_written": False,
        "new_semantic_review": False, "heldout_metrics": None, "provider_requests": 0,
        "generation_calls": 0, "canonical_label_export": False}
    return audit, tables
