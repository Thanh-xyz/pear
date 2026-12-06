"""Synthetic grading contracts, legacy parser preservation, unknown propagation."""
from copy import deepcopy
import ast
import json
from pathlib import Path

import pandas as pd
import pytest

from scripts.audit_grader import main
from scripts.run_models import summarize
from src.answer_extract import GRADER_VERSION, grade, grade_detailed, parse_number
from src.baseline_examples import synthetic_baseline_inputs
from src.baselines import baseline_report
from src.data_adapters import content_hash, validate_number_gold
from src.grader_audit import audit_cases, audit_figure, case_hash, load_cases
from src.labeling import build_labels

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "tests/fixtures/grader_cases_v3.jsonl"
FIXTURE = load_cases(CASES).to_dict("records")


@pytest.mark.parametrize("case", FIXTURE, ids=[c["case_id"] for c in FIXTURE])
def test_hand_authored_contract(case):
    result = grade_detailed(case["text"], case["gold"], case["answer_type"])
    assert result["pred"] == case["expected_pred"]
    assert result["correct"] is case["expected_correct"]
    assert result["status"] == case["expected_status"]
    assert grade(case["text"], case["gold"], case["answer_type"]) == (result["pred"], result["correct"])
    assert result["grader_version"] == GRADER_VERSION


def test_legacy_source_parser_preserved_instead_of_reinterpreting_source_gold():
    assert parse_number("12.000") == 12000 and validate_number_gold("12.000")
    assert parse_number("25%") == 25 and parse_number("12 000 đồng") == 12000
    assert grade("Đáp án: 12.000", "12000", "number") == (None, None)
    assert grade("Đáp án: 25%", "25", "number") == (None, None)


def test_audit_counts_records_and_affected_cases_separately():
    cases = load_cases(CASES)
    before = [dict(case_id=r["case_id"], case_sha256=r["case_sha256"], pred=None, correct=None) for r in FIXTURE]
    details, summary, findings = audit_cases(cases, before)
    assert summary["status"] == "PASS" and summary["cases"] == 93
    assert summary["case_counts"] == dict(expr=30, mcq=24, number=39)
    assert summary["finding_records"] == summary["finding_case_ids"] == 0
    assert summary["expected_unknown_cases"] > 0 and summary["model_accuracy"] is None
    broken = cases.copy(deep=True)
    broken.loc[0, "expected_pred"] = "wrong"
    broken.loc[0, "expected_status"] = "wrong"
    _, summary, findings = audit_cases(broken)
    assert summary["finding_records"] == 2 and summary["finding_case_ids"] == 1
    assert len(findings) == 2
    assert summary["before_verdict_deviations"] is None


@pytest.mark.parametrize("defect", ["hash", "duplicate", "type", "nullability", "missing_verdict", "empty"])
def test_fixture_input_fails_closed(tmp_path, defect):
    rows = deepcopy(FIXTURE)
    if defect == "hash": rows[0]["gold"] = "drifted"
    elif defect == "duplicate": rows.append(rows[0])
    elif defect == "type": rows[0]["expected_correct"] = 1; rows[0]["case_sha256"] = case_hash(rows[0])
    elif defect == "nullability": rows[0]["expected_correct"] = None; rows[0]["case_sha256"] = case_hash(rows[0])
    elif defect == "missing_verdict": rows[0].pop("expected_correct"); rows[0]["case_sha256"] = case_hash(rows[0])
    else: rows = []
    p = tmp_path / "cases.jsonl";p.write_text("".join(json.dumps(r)+"\n" for r in rows))
    with pytest.raises(ValueError): load_cases(p)


@pytest.mark.parametrize("defect", ["hash", "duplicate", "scope", "type", "missing_verdict"])
def test_before_evidence_must_be_exact_id_hash_scope(defect):
    before = [dict(case_id=r["case_id"],case_sha256=r["case_sha256"],pred=None,correct=None) for r in FIXTURE]
    if defect == "hash": before[0]["case_sha256"] = "f"*64
    elif defect == "duplicate": before.append(before[0])
    elif defect == "scope": before.pop()
    elif defect == "missing_verdict": before[0].pop("correct")
    else: before[0]["correct"] = 0
    with pytest.raises(ValueError): audit_cases(load_cases(CASES), before)


def test_unknown_grader_result_never_becomes_wrong_routing_label_or_baseline():
    data, identity, contract, responses = synthetic_baseline_inputs()
    responses["local"][0].update(text="Đáp án: 2+2",pred="2",correct=False)
    labels, summary, findings = build_labels(data,identity,responses,contract=contract,scope_ids=[data.iloc[0].id])
    assert summary["unknown_rows"] == 1 and pd.isna(labels.iloc[0].label)
    assert pd.isna(labels.iloc[0].correct_local)
    assert findings[0]["code"] == "no_extractable_answer"
    report = baseline_report(data,identity,responses,contract=contract,scope_ids=[data.iloc[0].id])
    assert report["status"] == "INCOMPLETE" and report["results"] == []


def test_changed_verdict_requires_logged_grade_review_not_silent_relabel():
    data,identity,contract,responses = synthetic_baseline_inputs()
    # Synthetic legacy prefix bug: first gold is1; old extraction called1e3 ->1.
    responses["local"][0].update(text="Đáp án: 1e3",pred="1",correct=True)
    labels,summary,findings=build_labels(data,identity,responses,contract=contract,scope_ids=[data.iloc[0].id])
    assert summary["unknown_rows"] == 1 and pd.isna(labels.iloc[0].label)
    assert findings[0]["code"] == "logged_grade_disagrees_with_shared_grader"


def test_unsupported_symbolic_equivalence_stays_unknown_in_join():
    data,identity,contract,responses=synthetic_baseline_inputs()
    data.loc[0,["gold","answer_type"]]=["2x","expr"]
    for tier in responses:
        row=responses[tier][0];row.update(gold="2x",answer_type="expr",question_content_sha256=content_hash(data.iloc[0].to_dict()),text="Đáp án: 2x",pred="2x",correct=True)
    responses["local"][0].update(text="Đáp án: x+x",pred="x+x",correct=False)
    labels,summary,findings=build_labels(data,identity,responses,contract=contract,scope_ids=[data.iloc[0].id])
    assert summary["unknown_rows"] == 1 and pd.isna(labels.iloc[0].correct_local)
    assert findings[0]["code"]=="no_extractable_answer"


def test_runner_summary_excludes_ungraded_from_accuracy_and_reports_denominator(tmp_path,capsys):
    p=tmp_path/'responses.jsonl'
    rows=[dict(id=str(i),source='synthetic',error=None,pred=pred,correct=ok,cost_usd=.01,latency_s=1)
          for i,(pred,ok) in enumerate([('1',True),('2',False),(None,None)])]
    p.write_text(''.join(json.dumps(r)+'\n' for r in rows));summarize(p)
    lines=[l.split() for l in capsys.readouterr().out.splitlines() if l.startswith('synthetic')]
    assert lines[0][1:5] == ['3','2','0.500','1']
    rows=[dict(id='legacy',source='synthetic',error=None,pred=None,correct=False,cost_usd=None,latency_s=1)]
    p.write_text(json.dumps(rows[0])+'\n');summarize(p)
    assert 'unknown' in capsys.readouterr().out


def test_cli_exclusive_outputs_and_figure_guard(tmp_path,capsys):
    before=[dict(case_id=r['case_id'],case_sha256=r['case_sha256'],pred=None,correct=None) for r in FIXTURE]
    bp=tmp_path/'before.json';bp.write_text(json.dumps(before))
    out=tmp_path/'audit'
    assert main(['--cases',str(CASES),'--before-results',str(bp),'--output-dir',str(out),'--figure'])==0
    summary=json.loads(capsys.readouterr().out)
    assert json.loads((out/'summary.json').read_text())==summary
    assert (out/'grader-contract.png').is_file()
    with pytest.raises(ValueError,match='overwrite'):main(['--cases',str(CASES),'--output-dir',str(out)])
    with pytest.raises(SystemExit):main(['--cases',str(CASES),'--figure'])
    assert main(['--cases',str(CASES)])==0
    assert json.loads(capsys.readouterr().out)['before_false_accepts'] is None


def test_unknown_answer_type_and_unsupported_resource_size_are_rejected():
    with pytest.raises(ValueError):grade_detailed('Đáp án: 1','1','other')
    assert grade('Đáp án: '+('9'*1025),'1','number')==(None,None)
    assert grade('Đáp án: '+('x'*4097),'x'*4097,'expr')==(None,None)
