"""Export AP9404–AP9407 aggregates only. Run with no arguments from the repo."""

import hashlib
import json
import re
from pathlib import Path

import pandas as pd

if __package__:
    from . import export_report_results as exporter
else:
    import export_report_results as exporter


ROOT = Path(__file__).resolve().parents[1]
AUDITS = Path('data/processed/audits/2026-12-26')
OUTPUT = Path('report/results/val-ablation-20261226')
INPUTS = {
    'calibration': 'val-local-calibration/summary.json',
    'audit': 'val-train-size/audit.json',
    'ablation_train_size': 'val-train-size/curve.csv',
    'train_size_by_seed': 'val-train-size/by_seed.csv',
    'ablation_features': 'val-feature-ablation/metrics.json',
    'ablation_loso': 'val-loso/summary.json',
}
FRACTIONS = ('0.1', '0.25', '0.5', '1.0')
SEEDS = ('42', '43', '44', '45', '46')
METHODS = ('raw', 'platt', 'isotonic')
VARIANTS = ('embedding_only', 'embedding_manual', 'embedding_manual_source')
SOURCES = ('math_vi', 'vigsm8k', 'vimathqa', 'vnhsge')
CAL = 'ece brier auc n n_val coverage assigned_coverage'.split()
FEATURE = 'diagnostic_only n_features n_train n_eval seed auc_local delta_vs_embedding delta_ci95_low delta_ci95_high'.split()
CURVE = 'mean_auc_local ci_low ci_high'.split()
FITS = 'n_train n_groups train_ids_sha256 train_groups_sha256 n_val val_ids_sha256 auc_local ci_low ci_high'.split()
METRICS = ('full_auc', 'loso_auc', 'delta_loso_minus_full')
SUBSETS = ('train_source', 'loso_train', 'purged', 'val', 'excluded')
LOSO = [f'{s}.{k}' for s in SUBSETS for k in ('rows', 'groups')]
LOSO += [f'{m}.{k}' for m in METRICS for k in ('value', 'reason', 'ci95', 'valid_bootstraps', 'requested_bootstraps')]


def require(condition, field):
    if not condition:
        raise ValueError(f'Unexpected val artifact schema or scope: {field}')


def number(value):
    # Do not round-trip through binary floats, including for JSON intervals.
    require(isinstance(value, str) and re.fullmatch(r'-?\d+(?:\.\d+)?(?:[Ee][+-]?\d+)?', value), 'number')
    return value


def numeric(record, fields):
    require(set(record) == set(fields), 'metric columns')
    for key, value in record.items():
        if key.endswith('_sha256'):
            require(re.fullmatch('[a-f0-9]{64}', value), key)
        elif key == 'diagnostic_only':
            require(isinstance(value, bool), key)
        elif value is not None and value != '':
            number(value)
    return record


def loso_row(row):
    require(set(row) == {'source', *SUBSETS, *METRICS}, 'LOSO columns')
    result = {'source': row['source']}
    for subset in SUBSETS:
        for key in ('rows', 'groups'):
            result[f'{subset}.{key}'] = number(row[subset][key])
    for name in METRICS:
        metric = row[name]
        reason, ci = metric['reason'], metric['ci95']
        require(reason is None or re.fullmatch('[a-z_]+', reason), 'LOSO reason')
        require(ci is None or (isinstance(ci, list) and len(ci) == 2), 'LOSO interval')
        for v in ci or []:
            if v is not None:
                number(v)
        numeric({k: v for k, v in metric.items() if k not in ('reason', 'ci95')},
                ('value', 'valid_bootstraps', 'requested_bootstraps'))
        result.update(exporter._flatten({name: metric}))
    return result


def export_val_ablation(root=ROOT):
    """Build a deterministic package under a fixed name, never the shared results dir."""
    try:
        return _export(root)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError('Malformed val artifact schema') from exc


def _export(root):
    root = Path(root).resolve()
    output = root / OUTPUT
    require(output.resolve() == output, 'output directory symlink')
    inputs, reasons, data = {}, {}, {}
    for name, relative in INPUTS.items():
        path = AUDITS / relative
        require((root / path).resolve() == root / path, 'input symlink')
        inputs[name] = {'path': str(path), 'sha256': None}
        try:
            raw = (root / path).read_bytes()
        except FileNotFoundError:
            reasons[name] = 'missing_input'
            continue
        inputs[name]['sha256'] = hashlib.sha256(raw).hexdigest()
        if not raw.strip():
            reasons[name] = 'empty_input'
        elif path.suffix == '.csv':
            data[name] = exporter._read_frame(path, raw)
        else:
            obj = json.loads(raw, object_pairs_hook=exporter._unique_object, parse_constant=exporter._nonfinite,
                             parse_int=exporter._JsonNumber, parse_float=exporter._JsonNumber)
            target = 'correct_local=True' if name == 'ablation_features' else 'correct_local'
            require(obj['target'] == target and obj.get('split', 'val') == 'val'
                    and obj.get('test_evaluated', False) is False, name)
            data[name] = obj

    tables, files = {}, {}

    def table(name, task, keys, expected, columns, records, context, note, dependency=''):
        indexed = {}
        for row in records:
            key = tuple(row[k] for k in keys)
            require(key in expected and key not in indexed, f'{name} configuration')
            indexed[key] = row
        rows = []
        for key in expected:
            reason = reasons.get(name) or dependency or ('' if key in indexed else 'missing_configuration')
            # A CSV without its validation audit cannot establish the measurement split.
            row = dict(zip(keys, key)) if reason else indexed[key]
            rows.append({**row, **context, 'split': 'val', 'source_path': inputs[name]['path'],
                         'input_sha256': inputs[name]['sha256'], 'export_status': 'pending' if reason else 'available',
                         'export_reason': reason})
        frame = pd.DataFrame(rows, columns=[*keys, *columns, *context, 'split', *exporter.PROVENANCE])
        filename = name + '.csv'
        payload = frame.to_csv(index=False, lineterminator='\n').encode()
        files[filename] = payload
        tables[name] = dict(task=task, path=filename, rows=len(rows), pending=int((frame.export_status == 'pending').sum()),
                            sha256=hashlib.sha256(payload).hexdigest(), scope=note,
                            inputs=[name, 'audit'] if task == 'AP9405' else [name])

    cal = data.get('calibration')
    methods = []
    if cal:
        panels = cal['panels']
        require((panels['assigned_val']['n'], panels['excluded_val']['n']) == ('475', '18'), 'calibration panel')
        for method, scores in cal['metrics'].items():
            require((scores['n'], scores['n_val']) == ('475', '493'), 'coverage denominator')
            methods.append(dict(method=method, **numeric(scores, CAL)))
    table('calibration', 'AP9404', ['method'], [(m,) for m in METHODS], CAL, methods,
          {'seed': number(cal['seed']) if cal else None, 'bins': number(cal['bins']) if cal else None,
           'n_splits': number(cal['n_splits']) if cal else None},
          'BGE-M3 logistic C=1; Platt/isotonic group OOF on assigned val, coverage n/n_val.')

    audit = data.get('audit')
    if audit:
        require((audit['assigned_n'], audit['excluded_n']) == ('475', '18') and audit['apgr'] is None,
                'learning curve panel/APGR')
        require(tuple(audit['seeds']) == SEEDS and tuple(audit['fractions']) == FRACTIONS, 'curve grid')
    for name, keys, grid, fields in (
        ('ablation_train_size', ['fraction'], [(f,) for f in FRACTIONS], CURVE),
        ('train_size_by_seed', ['fraction', 'seed'], [(f, s) for s in SEEDS for f in FRACTIONS], FITS),
    ):
        records = []
        if name in data:
            frame = data[name]
            require(set(frame) == set(keys + fields), name)
            if audit:
                require(audit['output_sha256'][Path(INPUTS[name]).name] == inputs[name]['sha256'], name + ' hash')
            for row in frame.to_dict('records'):
                numeric(row, keys + fields)
                if 'seed' in row:
                    require(row['n_val'] == '475' and (not audit or row['val_ids_sha256'] == audit['val_ids_sha256']),
                            'fit panel')
                records.append(row)
        context = {'bootstrap_seed': number(audit['bootstrap']['seed']) if audit else None,
                   'audit_sha256': inputs['audit']['sha256']}
        if name == 'ablation_train_size':
            context.update(seeds=exporter._json_cell(audit['seeds']) if audit else None,
                           assigned_n=audit['assigned_n'] if audit else None, apgr=None)
        table(name, 'AP9405', keys, grid, fields, records, context,
              'Normalized BGE-M3 LR lbfgs; fractions of train groups; paired val group bootstrap. AUC is not APGR.',
              'missing_or_empty_audit' if not audit else '')

    feature = data.get('ablation_features')
    variants = []
    if feature:
        require(feature['excluded'] == '18', 'feature panel')
        for record in feature['results']:
            require(record['n_eval'] == '475' and record['seed'] == feature['seed'], 'feature denominator/seed')
            numeric({k: v for k, v in record.items() if k != 'variant'}, FEATURE)
            variants.append(record)
    table('ablation_features', 'AP9406', ['variant'], [(v,) for v in VARIANTS], FEATURE, variants,
          {'bootstrap_seed': number(feature['bootstrap']['seed']) if feature else None},
          'Train-standardized blocks, logistic lbfgs; source diagnostic only. Deltas vs embedding_only here only.')

    loso = data.get('ablation_loso')
    sources = []
    if loso:
        require(loso['task'] == 'AP9407' and (loso['assigned_val']['rows'], loso['excluded']['rows']) == ('475', '18'),
                'LOSO panel')
        sources = [loso_row(row) for row in loso['sources']]
        if len(sources) == len(SOURCES):
            for col, count in [('val.rows', 475), ('excluded.rows', 18)]:
                require(sum(int(r[col]) for r in sources) == count, col)
    table('ablation_loso', 'AP9407', ['source'], [(s,) for s in SOURCES], LOSO, sources,
          {'seed': number(loso['seed']) if loso else None,
           'full_train.rows': number(loso['full_train']['rows']) if loso else None},
          'Fit-only StandardScaler, logistic liblinear. Full-train control and LOSO scored on same source val rows.')

    manifest = dict(split='val', expected_panel={'assigned': 475, 'excluded': 18}, inputs=inputs, tables=tables,
                    scope='Assigned val only; no imputation, train-CV, test, threshold selection or shared baseline. '
                          'Original units; blank metric cells are null. Pending rows are not measurements.')
    files['manifest.json'] = (json.dumps(manifest, indent=2, sort_keys=True) + '\n').encode()
    output.mkdir(parents=True, exist_ok=True)
    for filename in files:
        dest = output / filename
        require(not dest.is_symlink() and (not dest.exists() or dest.stat().st_nlink == 1), 'linked output')
    for filename, payload in files.items():
        (output / filename).write_bytes(payload)
    return manifest


if __name__ == '__main__':
    for name, info in export_val_ablation()['tables'].items():
        print(f"{name}: {info['rows']} rows, {info['pending']} pending")
