"""Separate physical files/record numbers; original provenance is mandatory."""
from copy import deepcopy
from hashlib import sha256
import json
import pandas as pd
import pytest
from test_manual_adjudication import fixture_case,jsonl
from src.labeling import TIERS
from src.multisource_labels import build_labels_from_manifest
from src.manual_adjudication import record_sha256
from scripts.make_labels import main


def case(tmp_path, *, all_tiers=False):
    c=fixture_case(tmp_path)
    one=tmp_path/'one.jsonl';two=tmp_path/'two.jsonl'
    jsonl(one,[c['responses']['local'][0]]);jsonl(two,[c['responses']['local'][1]])
    original=json.loads(c['source'].read_text())
    original['raw_response_file_sha256']=sha256(one.read_bytes()).hexdigest()
    jsonl(c['source'],[original])
    review=deepcopy(c['review']);review['raw_response_file_sha256']=original['raw_response_file_sha256']
    review['source_review_ledger_sha256']=sha256(c['source'].read_bytes()).hexdigest()
    review['source_review_record_sha256']=record_sha256(original);jsonl(c['ledger'],[review])
    sources=[]
    for sid,tier,path,ids in [('one','local',one,['0000']),('two','local',two,['0001'])]+(
        [(t,t,c['paths'][t],['0000','0001']) for t in ('flash','pro')] if all_tiers else []):
        r=dict(source_id=sid,tier=tier,path=str(path),ids=ids,sha256=sha256(path.read_bytes()).hexdigest())
        if sid=='one':r.update(manual_review_ledger=str(c['ledger']),manual_review_sha256=sha256(c['ledger'].read_bytes()).hexdigest())
        sources.append(r)
    manifest=tmp_path/'sources.json';c['sources']=sources;c['manifest']=manifest
    save(c);return c


def save(c):
    c['manifest'].write_text(json.dumps(c['identity']|dict(schema_version='response-sources-v1',sources=c['sources'])))


def build(c,**kw):
    return build_labels_from_manifest(c['data'],c['identity'],c['manifest'],contract=c['contract'],**kw)


def test_raw_default_and_explicit_review_preserve_distinct_sources(tmp_path):
    c=case(tmp_path);before={str(p):sha256(p.read_bytes()).hexdigest() for p in [c['source'],c['ledger']]+[__import__('pathlib').Path(s['path']) for s in c['sources']]}
    raw,rs,_=build(c);view,vs,_=build(c,apply_manual=True)
    assert rs['per_tier']['local']['scope_valid_ids']==1
    assert vs['per_tier']['local']['scope_valid_ids']==2
    assert vs['assigned_rows']==0 and vs['unknown_rows']==2
    assert view.iloc[0]['grade_source_local']=='manual_adjudication'
    assert view.iloc[0]['response_record_local']==1
    assert view.iloc[1]['response_record_local']==1
    assert view.iloc[0]['response_source_id_local']=='one' and view.iloc[1]['response_source_id_local']=='two'
    assert all(sha256(__import__('pathlib').Path(p).read_bytes()).hexdigest()==h for p,h in before.items())


def test_complete_triples_use_review_without_inventing_missing_tiers(tmp_path):
    c=case(tmp_path,all_tiers=True)
    assert build(c)[1]['assigned_rows']==1
    frame,summary,_=build(c,apply_manual=True)
    assert summary['assigned_rows']==2 and frame['label'].tolist()==[0,0]
    assert not frame['need_strong'].any()


def test_scope_order_and_disjoint_source_coverage(tmp_path):
    c=case(tmp_path,all_tiers=True);frame,summary,_=build(c,scope_ids=['0001','0000'])
    assert frame['id'].tolist()==['0001','0000']
    assert summary['unknown_rows']==1 and frame['label'].isna().sum()==1


@pytest.mark.parametrize('mutation',['overlap','duplicate_source','unknown_id','bad_file_hash','bad_ledger_hash','wrong_tier','wrong_schema','wrong_dataset','wrong_actual_ids'])
def test_manifest_corruption_fails_closed(tmp_path,mutation):
    c=case(tmp_path)
    if mutation=='overlap':
        c['sources'].append(dict(c['sources'][0],source_id='duplicate-other-name'))
    elif mutation=='duplicate_source':c['sources'][1]['source_id']='one'
    elif mutation=='unknown_id':c['sources'][1]['ids']=['unknown']
    elif mutation=='bad_file_hash':c['sources'][0]['sha256']='0'*64
    elif mutation=='bad_ledger_hash':c['sources'][0]['manual_review_sha256']='0'*64
    elif mutation=='wrong_tier':c['sources'][0]['tier']='pro'
    elif mutation=='wrong_actual_ids':c['sources'][0]['ids']=['0001']
    save(c)
    if mutation in ('wrong_schema','wrong_dataset'):
        d=json.loads(c['manifest'].read_text());d['schema_version' if mutation=='wrong_schema' else 'dataset_sha256']='bad';c['manifest'].write_text(json.dumps(d))
    with pytest.raises(ValueError):build(c,apply_manual=True)


def test_repeated_record_numbers_do_not_cross_apply_manual_review(tmp_path):
    c=case(tmp_path);f,_,_=build(c,apply_manual=True)
    assert f.iloc[0]['manual_review_id_local']=='review-1'
    assert pd.isna(f.iloc[1]['manual_review_id_local'])


def test_revoked_source_review_is_not_applied(tmp_path):
    c=case(tmp_path);review=json.loads(c['ledger'].read_text());review['review_status']='revoked';jsonl(c['ledger'],[review]);c['sources'][0]['manual_review_sha256']=sha256(c['ledger'].read_bytes()).hexdigest();save(c)
    assert build(c,apply_manual=True)[1]['per_tier']['local']['scope_valid_ids']==1


def test_cli_explicit_manifest_export_and_default_raw(tmp_path,capsys):
    c=case(tmp_path,all_tiers=True);args=['--data',str(c['dataset']),'--contract',str(c['contract_path']),'--response-sources-manifest',str(c['manifest'])]
    assert main(args+['--check-only'])==2
    dest=tmp_path/'view.jsonl'
    assert main(args+['--apply-source-reviews','--output',str(dest)])==0
    assert len(dest.read_text().splitlines())==2
    with pytest.raises(ValueError):main(args+['--apply-source-reviews','--output',str(dest)])


def test_cli_rejects_ambiguous_source_modes(tmp_path):
    c=case(tmp_path)
    with pytest.raises(ValueError):main(['--data',str(c['dataset']),'--apply-source-reviews'])
    with pytest.raises(ValueError):main(['--data',str(c['dataset']),'--response-sources-manifest',str(c['manifest']),'--responses-dir',str(c['root'])])
