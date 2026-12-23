"""Presentation helpers for notebook 70; all vote/telemetry policy stays in eval."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pandas as pd

from eval.self_consistency_diagnostics import (
    LIMITATION, analyze_self_consistency_trace, self_consistency_tier_table,
)
from src.reporting import new_report_run
from src.routers.cascade import run_self_consistency_cascade


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def fixed_fixture():
    """Ordered responses, no stochastic sampling; seed is provenance only."""
    return {
        'version': 'ap157-v1', 'seed': 157, 'data_kind': 'synthetic',
        'runs': [
            dict(run_id='local', k=3, min_votes=2, responses=['42', '42', '7']),
            dict(run_id='flash', k=3, min_votes=2, responses=['1', '2', '3', '8', '8', '9']),
            dict(run_id='fallback', k=3, min_votes=2, responses=list('123456789')),
            dict(run_id='empty_missing', k=3, min_votes=2,
                 responses=['', ' ', '', '4', '5', '6', '', '', ''], missing=[0, 1, 2, 7]),
            dict(run_id='custom', k=4, min_votes=3, responses=['a', 'a', 'a', 'b']),
        ],
        'metadata': {'local': dict(latency_s=.5, cost_usd=.001),
                     'flash': dict(latency_s=1., cost_usd=.01),
                     'pro': dict(latency_s=2., cost_usd=.1)},
    }


class FixtureClient:
    """Fake callable client: no transport, credentials, or live backend."""
    def __init__(self, fixture, run):
        self.fixture, self.run, self.index = fixture, run, 0

    def __call__(self, *, tier, prompt, temperature):
        assert prompt == 'synthetic votes' and temperature == .7
        index = self.index
        self.index += 1
        meta = {} if index in self.run.get('missing', []) else deepcopy(self.fixture['metadata'][tier])
        return self.run['responses'][index], meta


def run_fixture(fixture):
    records, summaries, tables = [], [], []
    for run in fixture['runs']:
        params = {key: run[key] for key in ('k', 'min_votes')}
        trace = run_self_consistency_cascade(FixtureClient(fixture, run), 'synthetic votes',
                                             temperature=.7, **params)
        analysis = analyze_self_consistency_trace(trace, **params)
        table = self_consistency_tier_table(trace, **params)
        records.append(dict(run_id=run['run_id'], **params, result=trace))
        summaries.append(dict(run_id=run['run_id'], review_status='not_reviewed', **analysis))
        table['run_id'] = run['run_id']
        table['k'], table['min_votes'] = run['k'], run['min_votes']
        table['review_status'] = 'not_reviewed'
        # Presentation only: the shared helper has already decided acceptance.
        table['transition_reason'] = [
            analysis['acceptance_reason'] if row['is_final_tier'] else 'escalate_no_consensus'
            for row in analysis['rows']]
        tables.extend(table.to_dict('records'))
    return records, summaries, pd.DataFrame(tables, dtype=object)


def filter_tiers(table, *, run=None, tier=None):
    """Detached nested vote dictionaries too (pandas deep copy alone is insufficient)."""
    mask = pd.Series(True, index=table.index)
    if run is not None:
        mask &= table.run_id.eq(run)
    if tier is not None:
        mask &= table.tier.eq(tier)
    return deepcopy(table.loc[mask].to_dict('records'))


def plot_tiers(table):
    """One bar per invoked run/tier; no cross-run telemetry aggregation/imputation."""
    import matplotlib.pyplot as plt
    labels = [f'{r.run_id}/{r.tier}' for r in table.itertuples()]
    fig, axes = plt.subplots(1, 2, figsize=(16, 6))
    axes[0].bar(labels, table.calls_count.tolist(), label='Observed generator calls')
    for i, row in enumerate(table.to_dict('records')):
        known = row['known_cost_usd']
        if known is not None:
            axes[1].bar(i, known, color='tab:orange', label='Known subtotal' if i == 0 else None)
        else:
            axes[1].text(i, .002, 'unknown', rotation=90, ha='center', va='bottom')
        axes[1].annotate(f"?={row['unknown_cost_count']}/{row['calls_count']}",
                         (i, known if known is not None else 0),
                         xytext=(0, 5), textcoords='offset points', ha='center', fontsize=8)
    axes[1].set_xticks(range(len(labels)), labels)
    for ax, ylabel in zip(axes, ['Calls (count)', 'Synthetic cost known subtotal (USD)']):
        ax.set_xlabel('Run / invoked tier (denominator: calls in this tier)')
        ax.set_ylabel(ylabel)
        ax.set_ylim(bottom=0)
        ax.tick_params(axis='x', labelrotation=65)
        ax.legend()
    axes[0].set_title(f'{len(table)} invoked run/tier batches; not unique questions')
    axes[1].set_title('? = missing cost observations / tier calls; not zero cost')
    fig.tight_layout()
    return fig, axes


def write_artifacts(fixture, records, summaries, table, fig, root=None):
    if root is None:
        out = new_report_run('ap157-self-consistency-votes').artifact_dir
    else:
        out = Path(root)
    out.mkdir(parents=True, exist_ok=True)
    helper_paths = ['eval/self_consistency_diagnostics.py', 'src/routers/cascade.py']
    repo = Path(__file__).resolve().parents[1]
    metadata = dict(seed=fixture['seed'], sampling='fixed ordered responses; no RNG',
                    fixture_sha256=digest(fixture), n_runs=len(records), n_tier_rows=len(table),
                    review_status='not_reviewed', limitation=LIMITATION,
                    helpers={p: hashlib.sha256((repo / p).read_bytes()).hexdigest() for p in helper_paths})
    for name, value in [('fixture', fixture), ('traces', records), ('diagnostics', summaries),
                        ('tiers', table.to_dict('records')), ('metadata', metadata)]:
        (out / f'{name}.json').write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')
    table.to_csv(out / 'tiers.csv', index=False)
    fig.savefig(out / 'calls_cost.png', dpi=130)
    (out / 'report.md').write_text(
        '# AP157 — synthetic votes / transitions\n\n'
        f"Runs: {len(records)}; invoked tier rows: {len(table)}; fixture SHA256: {digest(fixture)}.\n\n"
        'Shared diagnostics supplies all vote groups, acceptance and cumulative telemetry. '
        'No telemetry aggregation or majority policy is implemented in this interface. '
        'JSON null means unknown; known subtotals are not complete totals. '
        'Unknown counts use generator calls as denominator; missing tier rows mean not invoked. '
        'Seed 157 is recorded; the ordered fixture does not sample. '
        'All samples remain not_reviewed.\n\n' + LIMITATION + '\n')
    manifest = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file() and p.name != 'manifest.json'}
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    return out, metadata
