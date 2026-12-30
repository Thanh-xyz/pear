"""Publish only the four pinned AP9961–AP9964 aggregate CSVs, byte for byte."""
import csv
import hashlib
import io
import itertools
import json
import re
from decimal import Decimal
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'data/processed/audits/2026-12-26'
OUTPUT = ROOT / 'report/results/val-diagnostics-20261226'
PINS = {
    'val-router-vs-baseline': 'bc9d05d33c0e56cedfef159c6072a9a41bc3e5c5906f4fb4861e1445d5dae6b2',
    'val-tier-agreement-bootstrap': 'a6ff1bbe0dca7cc4e62e18e25c33d2e57f667a81c632adb027a020697e5f4ce6',
    'val-route-distance': 'a1d59e95950cc3047bf1e086f1310114c13afa74e3e0f87048a2e1259788deae',
    'val-missing-slot-inventory': '5d791c2034417cf40a23f179ae12e1d4095e0f48fc163ca8d2c9fba566167ad4',
}
ROUTERS = ('R1_rule', 'R1_tree', 'R2_tfidf_binary', 'R2_tfidf_multiclass', 'R3_embed')
BASELINES = ('B0', 'B1', 'B2')
POLICIES = ROUTERS + BASELINES + ('routers_union', 'baselines_union', 'all_union')
# Assigned and solvable IDs per source, excluding the 18 unassigned validation IDs.
PANELS = {'math_vi': (131, 131), 'vigsm8k': (165, 158), 'vimathqa': (148, 145), 'vnhsge': (31, 31)}
TABLES = {
    'paired.csv': ('AP9961', 'val-router-vs-baseline',
                   'router baseline assigned_n same_tier_n same_tier_skipped_n delta_lower_count '
                   'delta_upper_count delta_lower_bound delta_upper_bound',
                   set(itertools.product(ROUTERS, BASELINES)),
                   'assigned_n (475); router minus baseline identification bounds, not CIs.'),
    'pairs.csv': ('AP9962', 'val-tier-agreement-bootstrap',
                  'router_a router_b solvable_n groups_n exact_a exact_b agreement_a agreement_b '
                  'delta_a_minus_b ci95_low ci95_high', set(itertools.combinations(ROUTERS, 2)),
                  'solvable_n (465 IDs, 465 groups); paired minimum-tier agreement, not accuracy.'),
    'distance.csv': ('AP9963', 'val-route-distance',
                     'router source assigned_n all_wrong_n solvable_denominator local_instead_of_pro_n '
                     'local_instead_of_pro_rate under_one_n under_one_rate exact_n exact_rate over_one_n '
                     'over_one_rate pro_instead_of_local_n pro_instead_of_local_rate',
                     set(itertools.product(ROUTERS, (*PANELS, 'TOTAL'))),
                     'solvable_denominator per source (TOTAL 465); ordinal tier distance only.'),
    'inventory.csv': ('AP9964', 'val-missing-slot-inventory',
                      'policy source panel_ids missing_ids missing_slots local flash pro',
                      set(itertools.product(POLICIES, (*PANELS, 'ALL'))),
                      'panel_ids per source (ALL 475); missing slots count distinct (ID, tier), not cost.'),
}


def validate_scope(task, meta):
    # AP9964 declares assigned-val scope through its pinned assumptions, not a split field.
    modes = {'AP9961': 'offline_assigned_val_only', 'AP9962': 'offline_val_diagnostic_only'}
    if (meta.get('split', None if task == 'AP9963' else 'val') != 'val'
            or meta.get('mode') != modes.get(task)
            or meta.get('task_id', task) != task
            or meta.get('test_evaluated', 0) != 0 or meta.get('selection_or_lock', False) is not False
            or meta.get('val_assigned', 475 if task == 'AP9963' else None) != 475
            or meta.get('val_excluded_upstream' if task == 'AP9962' else 'val_excluded') != 18
            or (task == 'AP9964' and not any(s.startswith('Fixed assigned-val choices only;')
                                            for s in meta.get('assumptions', [])))):
        raise ValueError(f'Invalid val scope: {task}')


def read_table(name, raw):
    # pandas.read_csv pads short rows, hiding a truncated final metric.
    columns = TABLES[name][2].split()
    reader = csv.reader(io.StringIO(raw.decode('utf-8'), newline=''), strict=True)
    rows = []
    try:
        if next(reader, None) != columns:
            raise ValueError(f'Invalid schema: {name}')
        for row in reader:
            if len(row) != len(columns):
                raise ValueError(f'Invalid schema width: {name}:{reader.line_num}')
            rows.append(row)
    except csv.Error as exc:
        raise ValueError(f'Invalid CSV: {name}:{reader.line_num}') from exc
    return pd.DataFrame(rows, columns=columns, dtype=str)


def valid_metric(field, value, assigned, solvable):
    if not isinstance(value, str):
        return False
    if field.endswith(('_rate', '_bound')) or field.startswith(('agreement_', 'ci95_', 'delta_a_')):
        lower = 0 if field.endswith('_rate') or field.startswith('agreement_') else -1
        return bool(re.fullmatch(r'-?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]{1,3})?', value)
                    and lower <= Decimal(value) <= 1)
    if not re.fullmatch(r'-?[0-9]{1,4}', value):
        return False
    if field in ('delta_lower_count', 'delta_upper_count'):
        return -assigned <= int(value) <= assigned
    limit = assigned
    if field == 'missing_slots':
        limit = 3 * assigned
    elif field.startswith('exact_') or field.endswith(('_one_n', '_local_n', '_pro_n')):
        limit = solvable
    return 0 <= int(value) <= limit


def validate(name, frame):
    _, _, schema, expected, _ = TABLES[name]
    if list(frame) != schema.split() or not frame.index.equals(pd.RangeIndex(len(frame))):
        raise ValueError(f'Invalid schema: {name}')
    keys = list(frame.iloc[:, :2].itertuples(index=False, name=None))
    if len(keys) != len(expected) or set(keys) != expected:
        raise ValueError(f'Invalid keys: {name}')
    for row in frame.to_dict('records'):
        assigned, solvable = PANELS.get(row.get('source'), (475, 465))
        for field, count in [('assigned_n', assigned), ('panel_ids', assigned),
                             ('all_wrong_n', assigned - solvable), ('solvable_denominator', solvable),
                             ('solvable_n', solvable), ('groups_n', solvable)]:
            if field in row and row[field] != str(count):
                raise ValueError(f'Invalid denominator: {name} {field}')
        for field in frame.columns[2:]:
            if not valid_metric(field, row[field], assigned, solvable):
                raise ValueError(f'Invalid metric: {name} {field}')


def export(output=OUTPUT, source=SOURCE):
    files, inputs, outputs = {}, {}, {}

    def verified(path, expected):
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest != expected:
            raise ValueError(f'SHA-256 mismatch: {path}')
        inputs[str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path)] = digest
        return raw

    for name, (task, folder, schema, _, denominator) in TABLES.items():
        directory = source / folder
        meta = json.loads(verified(directory / 'manifest.json', PINS[folder]))
        validate_scope(task, meta)
        digest = meta['output_sha256'][name]
        files[name] = verified(directory / name, digest)
        frame = read_table(name, files[name])
        validate(name, frame)
        path = directory / name
        outputs[name] = dict(source_task=task, source=str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path),
                             sha256=digest, rows=len(frame), keys=schema.split()[:2], columns=list(frame),
                             denominator=denominator)

    manifest = dict(task_id='AP9972', split='val', scope='Assigned val only', val_assigned=475,
                    val_excluded=18, val_solvable=465, test_evaluated=0, selection_or_lock=False,
                    cost_usd=None, inputs_sha256=inputs, outputs=outputs)
    files['manifest.json'] = (json.dumps(manifest, indent=2) + '\n').encode()
    if output.is_symlink():
        raise FileExistsError(output)
    output.mkdir(parents=True, exist_ok=True)
    for path in output.iterdir():
        if (path.is_symlink() or not path.is_file() or path.name not in files
                or path.read_bytes() != files[path.name]):
            raise FileExistsError(path)
    for name, raw in files.items():
        if not (output / name).exists():
            with (output / name).open('xb') as stream:
                stream.write(raw)
    return manifest


if __name__ == '__main__':
    export()
