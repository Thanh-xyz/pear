"""Pinned runner selection and mocked bounded resume; no model/server calls."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import pytest

import scripts.run_models as runner
from src.data_adapters import content_hash
from src.llm_client import LLMResponse


@pytest.fixture
def case(tmp_path, monkeypatch):
    rows = [dict(id=f'{i:04}', question='1+1?', gold='2', answer_type='number',
                 source='synthetic', split='train' if i < 2 else 'val') for i in range(3)]
    data = tmp_path / 'dataset.jsonl'; data.write_text(''.join(json.dumps(r)+'\n' for r in rows))
    digest = sha256(data.read_bytes()).hexdigest()
    manifest = data.with_name('manifest.json'); manifest.write_text(json.dumps({'version':'synthetic-scope',
        'files':[{'path':data.name,'sha256':digest,'size_bytes':data.stat().st_size}]}))
    identity = dict(dataset_version='synthetic-scope', dataset_sha256=digest,
                    dataset_manifest_sha256=sha256(manifest.read_bytes()).hexdigest())
    calls = []
    class Client:
        provider = 'ollama'
        model = 'synthetic-local'
        temperature = 0.0
        max_output_tokens = 32
        cfg = {}
        def validate_model(self): pass
        def generate(self, prompt, *, system, limits, **kw):
            limits.reserve(output_tokens=32, cost_usd=0); calls.append(prompt)
            limits.record(0, reserved_cost_usd=0, output_tokens=3, output_cap=32)
            return LLMResponse(tier='local', model=self.model, text='Đáp án: 2',
                               input_tokens=10, output_tokens=3, cost_usd=0,
                               latency_s=.1, finish_reason='stop')
    client = Client(); fp = runner.generation_fingerprint(client, {'max_output_tokens':32})
    ids = ['0001','0000']
    selection = {**identity, 'split':'train','tier':'local','model':client.model,
                 'generation_config_sha256':fp, 'selected_ids':ids,
                 'question_content_sha256_by_id':{r['id']:content_hash(r) for r in rows[:2]}}
    selection_file = tmp_path/'selection.json'; selection_file.write_text(json.dumps(selection))
    output_root = tmp_path/'responses'; output = output_root/('synthetic-scope-'+digest[:12])/'local.jsonl'
    monkeypatch.setattr(runner,'data_cfg',lambda:dict(seed=42,paths=dict(processed=str(data),responses_dir=str(output_root))))
    monkeypatch.setattr(runner,'path',Path)
    monkeypatch.setattr(runner,'get_client',lambda tier:client)
    args = ['--tier','local','--split','train','--data',str(data),'--responses-dir',str(output_root),
            '--scope-selection',str(selection_file)]
    limits = ['--workers','1','--max-requests','2','--deadline-seconds','10',
              '--max-total-output-tokens','64','--max-output-tokens','32',
              '--request-timeout-seconds','5','--max-cost-usd','0','--max-retries','0']
    return dict(rows=rows, identity=identity, selection=selection, file=selection_file, args=args,
                limits=limits, output=output, root=output_root, client=client, calls=calls)


def load(c):
    return runner.load_scope_selection(c['rows'][:2],c['identity'],c['file'],split='train',tier='local')


def test_load_preserves_explicit_order_and_inputs(case):
    before=deepcopy(case['rows']);items,digest,spec=load(case)
    assert [r['id'] for r in items]==['0001','0000'] and case['rows']==before
    assert digest==sha256(case['file'].read_bytes()).hexdigest() and spec==case['selection']


@pytest.mark.parametrize('field,value',[
    ('dataset_version','wrong'),('dataset_sha256','f'*64),('dataset_manifest_sha256','f'*64),
    ('split','val'),('tier','flash'),('model',''),('generation_config_sha256','invalid'),
    ('selected_ids',[]),('selected_ids',['0000','0000']),('selected_ids',[0]),
    ('selected_ids',['absent']),('selected_ids',['0002']),
    ('question_content_sha256_by_id',{}),('question_content_sha256_by_id',{'0000':'f'*64})])
def test_bad_pins_are_rejected(case,field,value):
    case['selection'][field]=value;case['file'].write_text(json.dumps(case['selection']))
    with pytest.raises(ValueError):load(case)
    assert not case['root'].exists() and not case['calls']


@pytest.mark.parametrize('text',['[]','{"selected_ids":NaN}','{'])
def test_malformed_selection_is_rejected(case,text):
    case['file'].write_text(text)
    with pytest.raises(ValueError):load(case)


def test_missing_manifest_identity_is_rejected(case):
    case['identity']['dataset_manifest_sha256']=None
    with pytest.raises(ValueError,match='manifest'):load(case)


def test_dry_run_never_constructs_client_or_creates_output(case,monkeypatch,capsys):
    def forbidden(*args):raise AssertionError('dry-run called a client')
    monkeypatch.setattr(runner,'get_client',forbidden)
    assert runner.main(case['args']+['--dry-run']) is None
    result=json.loads(capsys.readouterr().out.splitlines()[-1])
    assert result['selected_ids']==result['pending_ids']==['0001','0000']
    assert result['scope_selection_sha256']==sha256(case['file'].read_bytes()).hexdigest()
    assert not case['root'].exists()


@pytest.mark.parametrize('extra',[['--limit','1'],['--sources','synthetic'],['--summary-only']])
def test_ambiguous_selection_flags_are_rejected(case,extra):
    with pytest.raises(ValueError,match='cannot be combined'):runner.main(case['args']+extra+['--dry-run'])
    assert not case['root'].exists() and not case['calls']


@pytest.mark.parametrize('mismatch',['model','config'])
def test_live_model_or_config_drift_fails_before_generation(case,mismatch):
    if mismatch=='model':case['client'].model='different-model'
    else:
        case['selection']['generation_config_sha256']='f'*64
        case['file'].write_text(json.dumps(case['selection']))
    with pytest.raises(ValueError,match='Live model/config'):runner.main(case['args']+case['limits'])
    assert not case['calls'] and not case['root'].exists()


def test_live_receipt_is_bound_to_selection_and_order(case):
    assert runner.main(case['args']+case['limits'])==0
    rows=[json.loads(l) for l in case['output'].read_text().splitlines()]
    assert [r['id'] for r in rows]==['0001','0000'] and len(case['calls'])==2
    receipts=list(case['root'].rglob('*.run.json'));assert len(receipts)==1
    receipt=json.loads(receipts[0].read_text())
    assert receipt['scope_selection_sha256']==sha256(case['file'].read_bytes()).hexdigest()
    assert receipt['selected_ids']==receipt['initial_pending_ids']==['0001','0000']
    assert receipt['pending_ids']==[] and receipt['limits']['requests']==2


def test_stop_limit_keeps_pending_and_selection_hash(case):
    args=list(case['limits']);args[args.index('--max-requests')+1]='1'
    assert runner.main(case['args']+args)==1
    receipt=json.loads(next(case['root'].rglob('*.run.json')).read_text())
    assert len(case['calls'])==1 and receipt['pending_ids']==['0000']
    assert receipt['selected_ids']==['0001','0000'] and receipt['status']=='STOPPED_LIMIT'


def test_resume_does_not_regenerate_completed_ungraded_response(case,capsys):
    item=case['rows'][1]
    row={**case['identity'],'id':item['id'],'question_content_sha256':content_hash(item),
         'generation_config_sha256':case['selection']['generation_config_sha256'],
         'error':None,'pred':None,'correct':None}
    case['output'].parent.mkdir(parents=True);case['output'].write_text(json.dumps(row)+'\n')
    runner.main(case['args']+['--dry-run'])
    result=json.loads(capsys.readouterr().out.splitlines()[-1])
    assert result['selected_ids']==['0001','0000'] and result['pending_ids']==['0000']
    assert not case['calls']
