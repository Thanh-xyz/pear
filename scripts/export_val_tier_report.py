"""Package the pinned AP9701 validation aggregates without reformatting CSVs."""
import hashlib
import io
import json
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path('data/processed/audits/2026-12-26/val-tier-ablation')
OUTPUT = ROOT / 'report/results/val-tier-20261226'
PIN = 'd90bc2a86f95b663b8c3defd9d68d96b77ad67c1497783f5ed30875dfc6c0f03'
N = 475
PREFIX = 'router val_excluded_total test_excluded_total '
SUFFIX = ' cost_usd cost_savings_rate cost_reason'
SCHEMA = {
    'policies.csv': (PREFIX + 'policy assigned_n pred_local pred_flash pred_pro cloud_calls '
                     'cloud_calls_per_assigned observed_correct observed_n skipped_n lower_bound '
                     'upper_bound' + SUFFIX).split(),
    'paired.csv': (PREFIX + 'assigned_n same_tier_n same_tier_skipped_n moved_flash_skipped_n '
                   'moved_flash_correct_n cloud_calls_three cloud_calls_two cloud_calls_avoided '
                   'avoided_rate_of_two delta_lower_count delta_upper_count delta_lower_bound '
                   'delta_upper_bound' + SUFFIX).split(),
}


def expect(row, **values):
    for key, value in values.items():
        if row[key] != str(value):
            raise ValueError(f"{row['router']}: inconsistent {key}")


def validate(tables, meta):
    routers = meta['routers']
    for name, columns in SCHEMA.items():
        frame = tables[name]
        if list(frame.columns) != columns or not frame.index.equals(pd.RangeIndex(len(frame))):
            raise ValueError(f'Invalid schema: {name}')
        for row in frame.to_dict('records'):
            expect(row, assigned_n=N, val_excluded_total=18, test_excluded_total=29,
                   cost_usd='null', cost_savings_rate='null', cost_reason=meta['cost_reason'])

    policies = tables['policies.csv'].set_index(['router', 'policy'], verify_integrity=True)
    pairs = tables['paired.csv'].set_index('router', verify_integrity=True)
    keys = {(r, p) for r in routers for p in ('three_tier', 'local_to_flash')}
    if set(policies.index) != keys or set(pairs.index) != set(routers):
        raise ValueError('Unexpected router or policy coverage')

    for router in routers:
        three = policies.loc[(router, 'three_tier')]
        two = policies.loc[(router, 'local_to_flash')]
        pair = pairs.loc[router]
        moved, pro, wins, skipped = map(int, three[['pred_local', 'pred_pro', 'observed_correct', 'skipped_n']])
        unknown, flash_wins = map(int, pair[['moved_flash_skipped_n', 'moved_flash_correct_n']])
        if not (0 <= pro <= N - moved and 0 <= skipped <= N - moved
                and 0 <= unknown <= wins <= unknown + N - moved - skipped
                and 0 <= flash_wins <= moved - unknown):
            raise ValueError(f'{router}: infeasible counts')

        for row, local, correct, missing in (
            (three, moved, wins, skipped), (two, 0, wins - unknown + flash_wins, skipped + unknown)
        ):
            expect(dict(row, router=router), pred_local=local, pred_flash=N-local-pro, pred_pro=pro,
                   cloud_calls=N-local, cloud_calls_per_assigned=(N-local)/N,
                   observed_correct=correct, observed_n=N-missing, skipped_n=missing,
                   lower_bound=correct/N, upper_bound=(correct+missing)/N)

        # Three minus two: shared missing outcomes cancel, unlike marginal bounds.
        lower, upper = -flash_wins, unknown - flash_wins
        expect(dict(pair, router=router), same_tier_n=N-moved, same_tier_skipped_n=skipped,
               moved_flash_skipped_n=unknown, moved_flash_correct_n=flash_wins,
               cloud_calls_three=N-moved, cloud_calls_two=N, cloud_calls_avoided=moved,
               avoided_rate_of_two=moved/N, delta_lower_count=lower, delta_upper_count=upper,
               delta_lower_bound=lower/N, delta_upper_bound=upper/N)


def export(output=OUTPUT, source=ROOT / SOURCE):
    inputs, files, tables, outputs = {}, {}, {}, {}

    def verified(name, pin):
        raw = (source / name).read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest != pin:
            raise ValueError(f'SHA-256 mismatch: {name}')
        inputs[str(SOURCE / name)] = digest
        return raw

    meta = json.loads(verified('manifest.json', PIN))
    for name in SCHEMA:
        files[name] = verified(name, meta['output_sha256'][name])
        frame = pd.read_csv(io.BytesIO(files[name]), dtype=str, keep_default_na=False)
        tables[name] = frame
        outputs[name] = dict(source=str(SOURCE / name), rows=len(frame), columns=list(frame),
                             sha256=hashlib.sha256(files[name]).hexdigest())
    validate(tables, meta)
    manifest = {
        'task_id': 'AP9804', 'source_task': meta['task_id'], 'inputs_sha256': inputs,
        'outputs': outputs, 'null_literal': 'null', 'val_n': N + 18,
        'scope': 'Assigned val only. Nominal cloud calls are not measured cost or savings.',
        **{k: meta[k] for k in ('mode', 'routers', 'seed', 'diagnostic_threshold', 'rule',
                               'val_assigned', 'val_excluded_total', 'excluded_status',
                               'test_evaluated', 'test_excluded_context', 'calls', 'accuracy',
                               'cost_usd', 'cost_savings_rate', 'cost_reason')},
    }
    files['manifest.json'] = (json.dumps(manifest, indent=2, allow_nan=False) + '\n').encode()
    if output.is_symlink():
        raise FileExistsError(output)
    output.mkdir(parents=True, exist_ok=True)
    for path in output.iterdir():
        if path.is_symlink() or path.name not in files or path.read_bytes() != files[path.name]:
            raise FileExistsError(path)
    for name, raw in files.items():
        if not (output / name).exists():
            with (output / name).open('xb') as stream:
                stream.write(raw)
    return manifest


if __name__ == '__main__':
    export()
