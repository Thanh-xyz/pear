"""Synthetic fixtures only; these are not real provider responses/benchmarks."""
from copy import deepcopy
from hashlib import sha256
import json

import pandas as pd
import pytest

from scripts.make_labels import main
from src.answer_extract import grade
from src.data_adapters import content_hash
from src.labeling import TIERS, LATENCY_SCOPE, build_labels, load_dataset, read_jsonl_strict


@pytest.fixture
def synthetic():
    data=[dict(id=f"{i:04}",question="1+1",gold="2",answer_type="number",source="synthetic",
               split="train",group_id=f"group-{i}") for i in range(4)]
    identity=dict(dataset_version="synthetic-v1",dataset_sha256="a"*64,dataset_manifest_sha256="b"*64)
    contract={**identity,"tier_order":list(TIERS),"tiers":{t:{"model":"synthetic-"+t,
              "generation_config_sha256":str(i+1)*64} for i,t in enumerate(TIERS)}}
    truth=[(True,False,True),(False,True,False),(False,False,True),(False,False,False)]
    logs={t:[] for t in TIERS}
    for item,answers in zip(data,truth):
        for tier,correct in zip(TIERS,answers):
            text="Đáp án: 2" if correct else "Đáp án: 3"
            pred,checked=grade(text,item["gold"],item["answer_type"])
            logs[tier].append({**identity,**contract["tiers"][tier],
                **{k:item[k] for k in ("id","gold","answer_type","source","split")},
                "tier":tier,"question_content_sha256":content_hash(item),"error":None,
                "text":text,"pred":pred,"correct":checked,"finish_reason":"STOP",
                "cost_usd":.01,"latency_s":1,"input_tokens":10,"output_tokens":20,
                "thinking_tokens":0,"extra":{"latency_scope":LATENCY_SCOPE}})
    return data,identity,contract,logs


def build(synthetic):
    data,identity,contract,logs=synthetic
    return build_labels(pd.DataFrame(data),identity,logs,contract=contract)


def test_complete_truth_table_labels_and_string_ids(synthetic):
    before=deepcopy(synthetic)
    labels,summary,findings=build(synthetic)
    assert labels["label"].tolist()==[0,1,2,3]
    assert labels["need_strong"].tolist()==[False,False,True,True]
    assert labels["id"].tolist()==["0000","0001","0002","0003"]
    assert summary["assigned_rows"]==4 and summary["unknown_rows"]==0
    assert summary["label_counts"]=={"0":1,"1":1,"2":1,"3":1}
    assert findings==[] and synthetic==before


def test_missing_pro_is_unknown_even_when_local_is_correct(synthetic):
    synthetic[3]["pro"]=synthetic[3]["pro"][1:]
    labels,summary,_=build(synthetic)
    assert pd.isna(labels.loc[0,"label"]) and pd.isna(labels.loc[0,"need_strong"])
    assert summary["unknown_rows"]==1 and summary["per_tier"]["pro"]["scope_missing_ids"]==1


@pytest.mark.parametrize("change", [{"error":"quota","correct":False},
    {"text":"","correct":False},{"text":"không có đáp án","pred":None,"correct":False},
    {"finish_reason":"MAX_TOKENS"},{"finish_reason":None}])
def test_invalid_response_is_unknown_never_label3(synthetic,change):
    synthetic[3]["pro"][3].update(change)
    labels,summary,findings=build(synthetic)
    assert pd.isna(labels.loc[3,"label"])
    assert pd.isna(labels.loc[3,"correct_pro"])
    assert summary["assigned_rows"]==3 and len(findings)==1


def test_latest_valid_survives_a_later_error_record(synthetic):
    later=deepcopy(synthetic[3]["local"][0]);later.update(error="quota",correct=None,pred=None)
    synthetic[3]["local"].append(later)
    labels,summary,findings=build(synthetic)
    assert labels.loc[0,"label"]==0
    assert summary["per_tier"]["local"]["response_records"]==5
    assert summary["per_tier"]["local"]["valid_unique_ids"]==4
    assert len(findings)==1


def test_latest_valid_replaces_earlier_valid_grade(synthetic):
    later=deepcopy(synthetic[3]["local"][0]);later.update(text="Đáp án: 3",pred="3",correct=False)
    synthetic[3]["local"].append(later)
    labels,summary,_=build(synthetic)
    assert labels.loc[0,"label"]==2
    assert summary["per_tier"]["local"]["valid_records"]==5


@pytest.mark.parametrize("field,value", [
    ("dataset_version","wrong"),("dataset_sha256","f"*64),("dataset_manifest_sha256","f"*64),
    ("question_content_sha256","f"*64),("model","another-model"),
    ("generation_config_sha256","f"*64),("tier","reference"),("gold","different"),("id","unknown")])
def test_mixed_identity_fails_closed_even_for_error_rows(synthetic,field,value):
    synthetic[3]["local"][0].update({field:value,"error":"error still bound to a model"})
    with pytest.raises(ValueError): build(synthetic)


def test_grade_disagreement_requires_review_not_silent_relabel(synthetic):
    synthetic[3]["local"][0]["correct"]=False
    labels,summary,findings=build(synthetic)
    assert pd.isna(labels.loc[0,"label"])
    assert findings[0]["code"]=="logged_grade_disagrees_with_shared_grader"


def test_findings_and_unique_ids_are_separate(synthetic):
    row=synthetic[3]["pro"][0];row["error"]="quota"
    synthetic[3]["pro"].append(deepcopy(row))
    _,summary,_=build(synthetic)
    assert summary["response_findings"]==2 and summary["finding_ids"]==1


def test_missing_usage_does_not_erase_a_valid_answer_or_become_free(synthetic):
    synthetic[3]["local"][0]["extra"]["usage_missing"]=True
    labels,_,_=build(synthetic)
    assert labels.loc[0,"label"]==0
    assert pd.isna(labels.loc[0,"cost_usd_local"])
    assert pd.isna(labels.loc[0,"input_tokens_local"])
    assert labels.loc[0,"latency_s_local"]==1


def test_prior_retry_unknown_cost_and_legacy_latency_are_not_reported_as_known(synthetic):
    synthetic[3]["local"][0]["extra"]={"prior_attempt_usage_unknown":True}
    labels,_,_=build(synthetic)
    assert labels.loc[0,"label"]==0
    assert pd.isna(labels.loc[0,"cost_usd_local"]) and pd.isna(labels.loc[0,"latency_s_local"])


def test_contract_required_for_existing_logs_but_empty_readiness_is_allowed(synthetic):
    data,identity,_,logs=synthetic
    with pytest.raises(ValueError,match="explicit"):build_labels(data,identity,logs)
    labels,summary,_=build_labels(data,identity,{})
    assert labels["label"].isna().all() and summary["unknown_rows"]==4


def test_contract_order_cannot_redefine_three_tier_labels(synthetic):
    synthetic[2]["tier_order"]=["pro","flash","local"]
    with pytest.raises(ValueError):build(synthetic)


def test_scope_ids_are_unique_bound_and_preserve_order(synthetic):
    data,identity,contract,logs=synthetic
    labels,summary,_=build_labels(data,identity,logs,contract=contract,scope_ids=["0002","0000"])
    assert labels["id"].tolist()==["0002","0000"] and summary["scope_rows"]==2
    with pytest.raises(ValueError):build_labels(data,identity,{},scope_ids=["0000","0000"])
    with pytest.raises(ValueError):build_labels(data,identity,{},scope_ids=["absent"])


@pytest.mark.parametrize("text", ['{"id":', '[1]\n', '{"id": NaN}\n'])
def test_strict_reader_does_not_skip_broken_tail_or_nonobjects(tmp_path,text):
    p=tmp_path/'broken.jsonl';p.write_text(text)
    with pytest.raises(ValueError):read_jsonl_strict(p)


def version(tmp_path,data):
    folder=tmp_path/'version';folder.mkdir()
    p=folder/'dataset.jsonl';p.write_text(''.join(json.dumps(r)+'\n' for r in data))
    (folder/'manifest.json').write_text(json.dumps({'version':'synthetic-v1','files':[
        {'path':p.name,'sha256':sha256(p.read_bytes()).hexdigest(),'size_bytes':p.stat().st_size}]}))
    return p


def test_cli_missing_logs_check_only_reports_incomplete_without_label_file(synthetic,tmp_path,capsys):
    p=version(tmp_path,synthetic[0]);summary=tmp_path/'readiness.json'
    assert main(['--data',str(p),'--responses-dir',str(tmp_path/'responses'),'--check-only',
                 '--summary-output',str(summary)])==2
    result=json.loads(summary.read_text())['summary']
    assert result['assigned_rows']==0 and result['unknown_rows']==4
    assert not any(result['response_files_present'].values())
    assert not (tmp_path/'responses').exists()


def test_cli_refuses_implicit_incomplete_export_and_overwrite(synthetic,tmp_path):
    p=version(tmp_path,synthetic[0]);output=tmp_path/'labels.jsonl'
    args=['--data',str(p),'--responses-dir',str(tmp_path/'responses'),'--output',str(output)]
    with pytest.raises(ValueError,match='Incomplete'):main(args)
    assert not output.exists()
    assert main(args+['--allow-incomplete'])==2
    rows=read_jsonl_strict(output)
    assert len(rows)==4 and all(r['label'] is None for r in rows)
    with pytest.raises(ValueError,match='overwrite'):main(args+['--allow-incomplete'])


def test_dataset_manifest_hash_and_gold_strings_are_enforced(synthetic,tmp_path):
    p=version(tmp_path,synthetic[0]);frame,_=load_dataset(p)
    assert frame['id'].tolist()==['0000','0001','0002','0003']
    p.write_text(p.read_text()+'\n')
    with pytest.raises(ValueError,match='manifest'):load_dataset(p)


def test_cli_complete_contract_export_is_bound_to_real_file_identity(synthetic,tmp_path):
    data,_,contract,logs=synthetic
    p=version(tmp_path,data);_,identity=load_dataset(p)
    contract.update(identity)
    contract_file=tmp_path/'contract.json';contract_file.write_text(json.dumps(contract))
    responses=tmp_path/'responses';namespace=responses/(identity['dataset_version']+'-'+identity['dataset_sha256'][:12])
    namespace.mkdir(parents=True)
    for tier,rows in logs.items():
        for row in rows:row.update(identity)
        (namespace/(tier+'.jsonl')).write_text(''.join(json.dumps(r)+'\n' for r in rows))
    output=tmp_path/'labels.jsonl'
    assert main(['--data',str(p),'--responses-dir',str(responses),'--contract',str(contract_file),
                 '--output',str(output)])==0
    result=read_jsonl_strict(output)
    assert [r['label'] for r in result]==[0,1,2,3]
    assert all(r['dataset_sha256']==identity['dataset_sha256'] for r in result)


def test_cli_rejects_selection_declared_split_mismatch(synthetic,tmp_path):
    p=version(tmp_path,synthetic[0]);_,identity=load_dataset(p)
    selection=tmp_path/'selection.json'
    selection.write_text(json.dumps({**identity,'selected_ids':['0000'],'split':'test'}))
    with pytest.raises(ValueError,match='split'):
        main(['--data',str(p),'--responses-dir',str(tmp_path/'responses'),
              '--scope-selection',str(selection),'--check-only'])
