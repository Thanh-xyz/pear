"""Read-only next-packet admission audit, shared by CLI and Notebook33.

No live option: incomplete real evidence remains blocked, and descriptive UTF8
sizes never stand in for native input tokens. This audit does not create claims.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd

from src.next_run_launcher import verify_packet
from src.quota_admission import build_prompt_inventory, validate_admission

ROOT = Path(__file__).resolve().parents[1]
PACKET = ROOT / 'data/processed/audits/2026-12-06/133014-213053-next32-grader-v3-refresh/packet-v4/packet.json'
PACKET_SHA256 = 'b9b54a6edfd7e4ed955fdfcd072a06a3b27ef361051d3cca4d657888ff610494'


def build_audit(packet_path, proof_path, *, expected_sha256=PACKET_SHA256, now=None):
    packet_path, proof_path = Path(packet_path), Path(proof_path)
    packet = verify_packet(packet_path, expected_sha256)
    timestamp = now or datetime.now(timezone.utc).isoformat()
    validation = validate_admission(packet_path, proof_path, now=timestamp)
    proof = json.loads(proof_path.read_text())
    data = next(p['path'] for p in packet['input_pins'] if p['role'] == 'dataset')
    frame = pd.read_json(data, lines=True, dtype={'id': str, 'gold': str})
    ids = packet['scopes']['pro']['selected_ids']
    selected = frame.set_index('id').loc[ids].reset_index()
    whole = set(frame[frame.group_id.isin(selected.group_id)].id) == set(ids)
    assert selected.split.eq('train').all() and whole
    inventory = build_prompt_inventory(packet)
    assert inventory['flash'] == inventory['pro']
    rows = selected[['id','group_id','source','split']].merge(pd.DataFrame(inventory['pro']), on='id', validate='one_to_one').to_dict('records')
    for row in rows:
        row.update(exact_input_tokens=None, response_review_status='not_reviewed')
    roots = {'runtime_absent': not Path(packet['runtime_root']).exists(),
             'response_root_absent': not Path(packet['responses_root']).exists(),
             'all_four_claims_absent': len(packet['required_claims']) == 4 and all(not Path(p).exists() for p in packet['required_claims'])}
    assert all(roots.values())
    code = {str(p):sha256((ROOT/p).read_bytes()).hexdigest() for p in map(Path, ('src/next_run_launcher.py','src/quota_admission.py','scripts/launch_next_response_packet.py','scripts/audit_next_admission.py'))}
    return {'status':validation['status'], 'admitted':validation['admitted'],
            'checked_at':timestamp, 'seed':packet['summary']['seed'],
            'packet_sha256':expected_sha256, 'proof_file_sha256':sha256(proof_path.read_bytes()).hexdigest(),
            'dataset_sha256':packet['dataset_sha256'], 'profile_sha256':packet['profile_sha256'],
            'pin_rows_checked':len(packet['input_pins']), 'unique_pin_paths':len({p['path'] for p in packet['input_pins']}),
            'scope':{'rows':len(rows), 'whole_groups':int(selected.group_id.nunique()), 'whole_groups_preserved':whole,
                     'source_counts':{str(k):int(v) for k,v in selected.source.value_counts().sort_index().items()},
                     'prior_id_overlap':len(set(ids)&set(packet['covered_train_ids']))},
            'budgets':packet['budgets'], 'total_caps':{k:packet[k] for k in ('total_generation_cap','total_native_http_cap','total_http_cap','total_output_token_cap','total_modeled_reserve_ceiling_usd')},
            'roots':roots,'input_inventory':rows,'content_utf8_bytes':sum(r['content_utf8_bytes'] for r in rows),
            'quota_validation':validation,'missing_requirements':proof.get('missing_requirements',[]),
            'code_sha256':code,'counters':{'project_http':0,'new_generations':0,'new_responses':0,'runtime_claims_created':0,
                                          'reviewed_train_ids':70,'remaining_train':1938,'remaining_val':493,'remaining_test':494,
                                          'remaining_account_quota':None,'current_billed_usd':None},
            'boundaries':['Real evidence incomplete; synthetic test cases never grant real admission',
                          'UTF8 content sizes are descriptive, not native token counts',
                          'No new 28-ID packet, restart, original packet or receipt mutation',
                          'Legacy train40 remains 204/cap203 HTTP FAIL1'],
            'automatic_resume':False}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--packet', type=Path, default=PACKET)
    parser.add_argument('--packet-sha256',default=PACKET_SHA256)
    parser.add_argument('--proof', type=Path, required=True)
    parser.add_argument('--now',required=True,help='Explicit timezone-aware audit time for reproducibility')
    parser.add_argument('--output', type=Path, required=True)
    args=parser.parse_args(argv)
    result=build_audit(args.packet,args.proof,expected_sha256=args.packet_sha256,now=args.now)
    with args.output.open('x') as stream:
        stream.write(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:result[k] for k in ('status','admitted','scope','content_utf8_bytes','counters')}))
    return 0

if __name__=='__main__':
    raise SystemExit(main())
