"""AP260 synthetic review presentation; audit rules live in eval, not here."""
from copy import deepcopy
from hashlib import sha256
import json

import matplotlib.pyplot as plt
import pandas as pd
from IPython.display import display

from eval.llm_example_overlap import validate_example_overlap


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                             separators=(',', ':')).encode('utf-8')).hexdigest()


examples = [dict(id=f'00{i}', question=f'Synthetic exercise {i}: $x+{i+1}$', difficulty=d)
            for i, d in enumerate((1, 2, 3, 3, 4, 5))]
records = [dict(e, split='train', group_id=f'g{i}') for i, e in enumerate(examples)]
snapshot_sha256 = digest(records)
snapshot = dict(snapshot_id='AP260-synthetic-v1', sha256=snapshot_sha256)
base = dict(records=records, examples=examples,
            evaluation_records=[dict(id='010', question='Synthetic unseen $y-7$', group_id='other')],
            snapshot=snapshot)
scenarios = {name: deepcopy(base) for name in (
    'clean', 'id', 'question', 'group', 'combined', 'invalid_evaluation',
    'invalid_provenance', 'empty_scope', 'unknown_groups')}
scenarios['id']['evaluation_records'][0]['id'] = '000'
scenarios['question']['evaluation_records'][0]['question'] = records[0]['question']
scenarios['group']['evaluation_records'][0]['group_id'] = 'g0'
scenarios['combined']['evaluation_records'] = [dict(records[0]), dict(records[0], id='011')]
scenarios['invalid_evaluation']['evaluation_records'][0]['id'] = None
scenarios['invalid_provenance']['snapshot']['sha256'] = 'bad'
scenarios['empty_scope']['evaluation_records'] = []
for row in scenarios['unknown_groups']['records'] + scenarios['unknown_groups']['evaluation_records']:
    row.pop('group_id')
# Each valid provenance digest identifies these exact canonical synthetic bytes.
scenarios['unknown_groups']['snapshot']['sha256'] = digest(scenarios['unknown_groups']['records'])
fixture_sha256 = digest(scenarios)
before = deepcopy(scenarios)
cached = {name: validate_example_overlap(**payload) for name, payload in scenarios.items()}
assert scenarios == before
assert snapshot_sha256 == digest(records)

summary_rows, finding_rows, provenance_rows = [], [], []
for name, report in cached.items():
    payload = scenarios[name]
    eval_index = {r['id']: r for r in payload['evaluation_records'] if isinstance(r.get('id'), str)}
    example_index = {r['id']: r for r in payload['records']}
    summary_rows.append(dict(
        scenario=name, status=report['status'], overlap_checked=report['overlap_checked'],
        n_examples=report['n_examples'], n_evaluation_records=report['n_evaluation_records'],
        n_findings=report['n_findings'],
        n_known_example_ids=len({f['example_id'] for f in report['findings'] if 'example_id' in f}),
        n_known_evaluation_ids=len({f['evaluation_id'] for f in report['findings'] if 'evaluation_id' in f}),
        group_coverage=report['group_coverage'], fixture_sha256=digest(payload),
        review_status='not_reviewed'))
    for f in report['findings']:
        er = example_index.get(f.get('example_id'), {})
        vr = eval_index.get(f.get('evaluation_id'), {})
        finding_rows.append(dict(
            scenario=name, **f, example_question=er.get('question'),
            evaluation_question=vr.get('question'), example_group=er.get('group_id'),
            evaluation_group=vr.get('group_id'), review_status='not_reviewed'))
    for f in report['provenance']['findings']:
        provenance_rows.append(dict(scenario=name, **f, review_status='not_reviewed'))
summary = pd.DataFrame(summary_rows)
finding_table = pd.DataFrame(finding_rows)
provenance_findings = pd.DataFrame(provenance_rows)


def filter_cached(*, finding_kind=None, record_id=None, scenario=None):
    """Exact filters; read only materialized findings, never invoke the validator."""
    frame = finding_table
    mask = pd.Series(True, index=frame.index)
    if finding_kind is not None:
        mask &= frame['code'].eq(finding_kind)
    if record_id is not None:
        mask &= frame['example_id'].eq(record_id) | frame['evaluation_id'].eq(record_id)
    if scenario is not None:
        mask &= frame['scenario'].eq(scenario)
    return frame.loc[mask].copy(deep=True)


# Preserve exact hashes, group coverage and IDs in the rendered review tables.
pd.set_option('display.max_colwidth', None)
pd.set_option('display.max_columns', None)
pd.set_option('display.max_rows', None)
display(pd.DataFrame([dict(fixture_sha256=fixture_sha256, snapshot_sha256=snapshot_sha256,
                           scope='synthetic only; 9 scenarios; six train examples each',
                           review_status='not_reviewed')]))
display(summary)
display(finding_table)
display(provenance_findings)
counts = finding_table.groupby('code', sort=True).size()
fig, ax = plt.subplots(figsize=(10, 4.8))
counts.plot.bar(ax=ax, label='Findings (not unique IDs)', color='#3569a8')
ax.set(xlabel='Validator finding code (signal type)', ylabel='Findings (count)',
       title=f'Synthetic scope: {len(cached)} scenarios, {len(finding_table)} findings; no real evaluation')
ax.set_ylim(bottom=0)
ax.yaxis.get_major_locator().set_params(integer=True)
ax.tick_params(axis='x', labelrotation=20)
ax.legend()
fig.tight_layout()
plt.show()
