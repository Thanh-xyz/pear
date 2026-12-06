from copy import deepcopy
from hashlib import sha256
import json
from io import StringIO

import pytest
import pandas as pd

from src.grader_followup import (audit_followup, digest, load_gap_cases,
                                migrate_sources, record_sha256)


@pytest.fixture
def source(tmp_path):
    def lines(path, rows):
        path.write_text("".join(json.dumps(row) + "\n" for row in rows))
        return path
    raw = dict(id="one", tier="local", source="synthetic", split="train", text="B",
               gold="B", answer_type="mcq", pred=None, correct=None)
    raw_path = lines(tmp_path / "raw.jsonl", [raw])
    original = dict(id="one", tier="local", manual_pred="B", manual_correct=True,
                    gold="B", evidence="Synthetic choice", reviewer="assistant_session",
                    human_review=False, independent_reviewer=False,
                    raw_response_file_sha256=digest(raw_path),
                    response_text_sha256=sha256(b"B").hexdigest())
    decisions = lines(tmp_path / "decisions.jsonl", [original])
    review = dict(original, answer_type="mcq", response_record=1,
                  response_record_sha256=record_sha256(raw), automatic_pred=None,
                  automatic_correct=None, source_review_ledger_path=decisions.name,
                  source_review_ledger_sha256=digest(decisions), source_review_record=1,
                  source_review_record_sha256=record_sha256(original))
    ledger = lines(tmp_path / "review.jsonl", [review])
    findings = lines(tmp_path / "findings.jsonl", [dict(id="one", tier="local", kind="automatic_grading_gap")])
    case = dict(case_id="gap", id="one", tier="local", text="B", gold="B", answer_type="mcq",
                raw_path=raw_path.name, raw_file_sha256=digest(raw_path), response_record=1,
                response_record_sha256=record_sha256(raw), response_text_sha256=sha256(b"B").hexdigest(),
                manual_review_ledger_path=ledger.name, manual_review_ledger_sha256=digest(ledger),
                manual_review_record_sha256=record_sha256(review),
                finding_path=findings.name, finding_file_sha256=digest(findings),
                expected_pred="B", expected_correct=True, prior_pred=None, prior_correct=None,
                expected_automatic_pred="B", expected_automatic_correct=True,
                expected_automatic_status="correct")
    case["case_sha256"] = record_sha256(case)
    cases = lines(tmp_path / "cases.jsonl", [case])
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(dict(schema_version="response-sources-v1", sources=[dict(
        source_id="one", tier="local", ids=["one"], path=raw_path.name, sha256=digest(raw_path),
        manual_review_ledger=ledger.name, manual_review_sha256=digest(ledger))])))
    return dict(root=tmp_path, cases=cases, manifest=manifest, raw=raw_path, ledger=ledger,
                case=case, lines=lines)


def test_migration_changes_only_automatic_snapshot_and_preserves_source_decisions(source):
    before = {p: digest(p) for p in source["root"].iterdir()}
    cases = load_gap_cases(source["cases"], root=source["root"])
    details, path = migrate_sources(source["manifest"], source["root"] / "derived")
    compared, summary = audit_followup(cases, details, root=source["root"])
    assert summary["status"] == "PASS" and summary["automatic_resolved"] == 1
    assert summary["per_tier"][0]["current_correct"] == 1
    assert summary["snapshot_changes"] == 1
    manifest = json.loads(path.read_text())
    review = json.loads(open(manifest["sources"][0]["manual_review_ledger"]).read())
    original = json.loads(source["ledger"].read_text())
    assert review["automatic_correct"] is True and original["automatic_correct"] is None
    assert review["manual_correct"] is True and review["evidence"] == original["evidence"]
    assert review["source_review_record_sha256"] == original["source_review_record_sha256"]
    assert review["evaluation_migration"]["new_semantic_review"] is False
    assert all(digest(p) == h for p, h in before.items())
    reread = pd.read_json(StringIO(details.to_json(orient="records", lines=True)), lines=True)
    assert audit_followup(cases, reread, root=source["root"])[1] == summary
    mixed = pd.concat([details, details.assign(id="ungraded", current_correct=None,
                      logged_correct=None, manual_correct=False)], ignore_index=True)
    mixed.loc[0, "logged_correct"] = False
    reread_mixed = pd.read_json(StringIO(mixed.to_json(orient="records", lines=True)), lines=True)
    counts = audit_followup(cases, reread_mixed, root=source["root"])[1]["per_tier"][0]
    assert (counts["current_correct"], counts["current_incorrect"], counts["current_unknown"]) == (1, 0, 1)
    assert (counts["logged_correct"], counts["logged_incorrect"], counts["logged_unknown"]) == (0, 1, 1)
    assert counts["manual_correct"] == 1
    with pytest.raises(FileExistsError):
        migrate_sources(source["manifest"], path.parent)


@pytest.mark.parametrize("target", ["raw", "ledger", "cases"])
def test_changed_evidence_blocks_fixture_before_grading(source, target):
    source[target].write_text(source[target].read_text().replace('"B"', '"C"'))
    with pytest.raises(ValueError, match="hash drift"):
        load_gap_cases(source["cases"], root=source["root"])


def test_fixture_expected_verdict_cannot_override_review_even_when_rehashed(source):
    row = deepcopy(source["case"])
    row["expected_correct"] = False
    del row["case_sha256"]
    row["case_sha256"] = record_sha256(row)
    source["lines"](source["cases"], [row])
    with pytest.raises(ValueError, match="verdict provenance"):
        load_gap_cases(source["cases"], root=source["root"])


def test_migration_rejects_tampered_raw_before_creating_output(source):
    source["raw"].write_text("{}\n")
    out = source["root"] / "derived"
    with pytest.raises(ValueError, match="hash drift"):
        migrate_sources(source["manifest"], out)
    assert not out.exists()


def test_duplicate_fixture_records_are_rejected(source):
    source["lines"](source["cases"], [source["case"], source["case"]])
    with pytest.raises(ValueError, match="Duplicate fixture"):
        load_gap_cases(source["cases"], root=source["root"])


def test_gap_fixture_must_belong_to_the_migrated_source(source):
    cases = load_gap_cases(source["cases"], root=source["root"])
    details, _ = migrate_sources(source["manifest"], source["root"] / "derived")
    details.loc[0, "id"] = "different-response"
    with pytest.raises(ValueError, match="outside migrated response scope"):
        audit_followup(cases, details, root=source["root"])


@pytest.mark.parametrize("bad", [1, 0, "true"])
def test_rehashed_non_boolean_verdict_is_rejected(source, bad):
    row = deepcopy(source["case"])
    row["expected_automatic_correct"] = bad
    del row["case_sha256"]
    row["case_sha256"] = record_sha256(row)
    source["lines"](source["cases"], [row])
    with pytest.raises(ValueError, match="boolean or null"):
        load_gap_cases(source["cases"], root=source["root"])
