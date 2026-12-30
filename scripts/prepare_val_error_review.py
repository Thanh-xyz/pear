"""Build two unreviewed validation packets from pinned AP9603 decisions."""

import io
import json
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ''):
    sys.path.insert(0, str(ROOT))

from scripts import cascade_val_panel as val

PROFILE = ROOT / 'data/processed/audits/2026-12-26/val-router-error-profile'
OUTPUT = PROFILE.parent / 'val-error-review'
PROFILE_SHA = 'f2319798433115bb8b481b2ff168193d4b428ee49efd19bd65073c2f43d156ed'
SEED = 42
TARGETS = {'over_pro': ('R1_rule', 20), 'under': ('R3_embed', 30)}
KEYS = ['id', 'source', 'group_id', 'label']
FIELDS = KEYS + ['router', 'choice', 'error_type', 'correctness_status']


def checked(path, expected):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f'SHA-256 mismatch: {path.name}')
    return raw


def join_panel(details, panel, routers):
    if not (panel.split.eq('val') & panel.status.eq('assigned')).all():
        raise ValueError('Only assigned val allowed')
    if panel.id.duplicated().any() or details.duplicated(['router', 'id']).any():
        raise ValueError('Duplicate ID or router/id')
    if set(details.router) != set(routers):
        raise ValueError('Router mismatch')
    base = panel[KEYS + ['question']].merge(pd.DataFrame({'router': routers}), how='cross')
    rows = base.merge(details[FIELDS], on=KEYS + ['router'], how='outer',
                      validate='one_to_one', indicator=True)
    if not rows._merge.eq('both').all():
        raise ValueError('Profile does not match assigned val')
    for row in rows.itertuples():
        label, choice = row.label, row.choice
        if label not in range(4) or choice not in range(3):
            raise ValueError('Invalid label or choice')
        if label == 3:
            kind = 'all_wrong'
        elif choice < label:
            kind = 'under'
        elif choice == label:
            kind = 'exact'
        else:
            kind = 'over_pro' if choice == 2 else 'over_other'
        status = 'skipped' if choice > label else 'observed'
        if (row.error_type, row.correctness_status) != (kind, status):
            raise ValueError('Inconsistent profile classification')
    return rows[FIELDS + ['question']]


def sample(rows, seed=SEED):
    pools = {kind: rows.loc[rows.router.eq(router) & rows.error_type.eq(kind)].to_dict('records')
             for kind, (router, _) in TARGETS.items()}
    # Reserve enough under IDs even when one question qualifies for both routers.
    under_ids = {r['id'] for r in pools['under']}
    allowance = max(0, len(under_ids) - TARGETS['under'][1])
    used, groups = set(), set()
    packets, stats = {}, {}
    for kind, (router, target) in TARGETS.items():
        pool = pools[kind]
        eligible = Counter(r['source'] for r in pool)
        counts = Counter()
        selected = []
        repeats = 0

        def priority(r):
            rank = sha256(f"{seed}:{kind}:{r['id']}".encode()).digest()
            return (r['group_id'] in groups, counts[r['source']], rank, r['id'])

        while len(selected) < target:
            available = [r for r in pool if r['id'] not in used]
            if not available:
                break
            if kind == 'over_pro' and allowance == 0:
                exclusive = [r for r in available if r['id'] not in under_ids]
                available = exclusive or available
            row = min(available, key=priority)
            if kind == 'over_pro' and row['id'] in under_ids:
                allowance = max(0, allowance - 1)
            used.add(row['id'])
            repeats += int(row['group_id'] in groups)
            groups.add(row['group_id'])
            counts[row['source']] += 1
            selected.append(dict(row, question_sha256=sha256(row['question'].encode()).hexdigest(),
                                 review_status='not_reviewed'))
        packets[kind] = selected
        stats[kind] = dict(router=router, target=target, eligible=len(pool), selected=len(selected),
                           eligible_by_source=dict(eligible), selected_by_source=dict(counts),
                           reused_groups=repeats, shortfall=target-len(selected))
    return packets, stats


def run(output=OUTPUT):
    manifest = PROFILE / 'manifest.json'
    profile = json.loads(checked(manifest, PROFILE_SHA))
    inputs = {str(manifest.relative_to(ROOT)): PROFILE_SHA}
    for path in (val.DATASET, val.PLAN, val.EXPORT, Path(val.__file__),
                 ROOT / 'scripts/val_router_error_profile.py'):
        key = str(path.relative_to(ROOT))
        inputs[key] = profile['input_sha256'][key]
        checked(path, inputs[key])
    for name in ('error_rates.csv', 'by_id.csv'):
        path = PROFILE / name
        inputs[str(path.relative_to(ROOT))] = profile['output_sha256'][name]
        raw = checked(path, profile['output_sha256'][name])
        if name == 'by_id.csv':
            details = pd.read_csv(io.BytesIO(raw), keep_default_na=False, dtype=str,
                                  usecols=FIELDS).astype({'label': int, 'choice': int})
    panel, excluded = val.load_cascade_val_panel()
    packets, stats = sample(join_panel(details, panel, profile['routers']))
    output.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for kind, packet in packets.items():
        path = output / f'{kind}.jsonl'
        payload = ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in packet).encode()
        path.write_bytes(payload)
        hashes[path.name] = sha256(payload).hexdigest()
    inputs['scripts/prepare_val_error_review.py'] = sha256(Path(__file__).read_bytes()).hexdigest()
    result = dict(seed=SEED, input_sha256=inputs, output_sha256=hashes, packets=stats,
                  assigned_val=len(panel), excluded_val=excluded.status.value_counts().to_dict(),
                  excluded_all_wrong=int(panel.label.eq(3).sum()), reviewed=0,
                  scope='Assigned val only; exclude label 3, exact and over_other. Test excluded '
                        'entirely (29 unresolved per brief); skipped is unknown, not incorrect.',
                  policy='Over_pro first, reserve 30 under IDs where feasible, then under. No ID '
                         'reuse. Prefer globally new groups, then least represented available source, '
                         'then SHA256(seed:kind:id), then ID. Reuse groups only if necessary; '
                         'redistribute exhausted sources; report shortages without replacement.',
                  warning='Different routers and balanced samples: do not compare rates.')
    (output / 'manifest.json').write_text(json.dumps(result, sort_keys=True, indent=2) + '\n',
                                          encoding='utf-8')
    return result


if __name__ == '__main__':
    print(json.dumps(run()['packets'], sort_keys=True))
