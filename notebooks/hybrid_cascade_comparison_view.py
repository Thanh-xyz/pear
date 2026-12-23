"""Presentation only for the paired AP147 harness; no routing decisions here."""
from copy import deepcopy

import matplotlib.pyplot as plt
import pandas as pd

from examples.hybrid_cascade_comparison_offline import (
    POLICIES, TIERS, ledger_totals, reconcile, total,
)


def build_views(payload):
    """Project executed ledgers into scalar tables and check harness accounting."""
    rows = pd.DataFrame(payload['rows'], dtype=object)
    dispatch, routers, checks = [], [], []
    row_map = {(r['id'], r['policy']): r for r in payload['rows']}
    for ledger in payload['dispatch_ledgers']:
        ident, policy = ledger['id'], ledger['policy']
        row = row_map[ident, policy]
        measured = reconcile(ledger['result'], ledger['calls'], hybrid=policy == 'hybrid')
        for key in ('calls_count', *(f'calls_{tier}' for tier in TIERS)):
            assert measured[key] == row[key]
        for index, call in enumerate(ledger['calls']):
            dispatch.append(dict(id=ident, policy=policy, call_index=index,
                                 tier=call['tier'], position=call['position'],
                                 cost_usd=call['meta'].get('cost_usd'),
                                 latency_s=call['meta'].get('latency_s')))
        checks.append(dict(id=ident, policy=policy, branch=row['branch'],
                           calls_count=len(ledger['calls']), ledger_matches=True))
    for ledger in payload['router_ledgers']:
        ident, policy, calls = ledger['id'], ledger['policy'], ledger['calls']
        row = row_map[ident, policy]
        cost = total(c['cost_usd'] for c in calls) if calls else 0.
        latency = total(c['latency_s'] for c in calls) if calls else 0.
        assert cost == row['router_cost_usd'] and latency == row['router_latency_s']
        assert total((row['model_cost_usd'], cost)) == row['total_cost_usd']
        assert total((row['model_latency_s'], latency)) == row['accounted_latency_s']
        routers.append(dict(id=ident, policy=policy, calls_count=len(calls),
                            router_cost_usd=cost, router_latency_s=latency))
    for summary in payload['policy_summaries']:
        calls = [c for ledger in payload['dispatch_ledgers']
                 if ledger['policy'] == summary['policy'] for c in ledger['calls']]
        for key, value in ledger_totals(calls).items():
            assert summary[key] == value
    return dict(rows=rows, dispatch=pd.DataFrame(dispatch, dtype=object),
                routers=pd.DataFrame(routers, dtype=object),
                reconciliation=pd.DataFrame(checks, dtype=object))


def filter_cached(frame, *, policy='all', ident='all'):
    """Filter cached scalar views, never invoke a router or cascade."""
    selected = frame
    for column, value in (('policy', policy), ('id', ident)):
        if value != 'all':
            selected = selected.loc[selected[column].eq(value)]
    return pd.DataFrame(deepcopy(selected.to_dict('records')),
                        columns=frame.columns, dtype=object)


def draw_charts(paired, summaries, rows):
    """Plot full-fixture data; return exact plotted tables for parity tests."""
    count_data = summaries[['policy', 'scenarios_count', 'calls_local', 'calls_flash', 'calls_pro']].copy()
    avoided_data = paired[['id', 'calls_avoided']].copy()
    telemetry_data = rows[['id', 'policy', 'model_cost_usd', 'router_cost_usd',
                           'total_cost_usd', 'model_latency_s', 'router_latency_s',
                           'accounted_latency_s']].copy()
    fig_calls, call_axes = plt.subplots(1, 2, figsize=(13, 4), layout='constrained')
    for index, policy in enumerate(POLICIES):
        record = count_data.loc[count_data.policy.eq(policy)].iloc[0]
        call_axes[0].bar([x + index * .36 for x in range(len(TIERS))],
                         [record[f'calls_{tier}'] for tier in TIERS], width=.36,
                         label=f'{policy}: n={record.scenarios_count} IDs')
    call_axes[0].set_xticks([x + .18 for x in range(3)], TIERS)
    call_axes[0].set(xlabel='Executed model tier (verify is a separate call)',
                     ylabel='Executed calls (count)', title='Dispatch ledger: no unexecuted calls')
    call_axes[1].bar(avoided_data.id, avoided_data.calls_avoided,
                     label=f'cascade − hybrid; n={len(paired)} paired IDs')
    call_axes[1].set(xlabel='Paired synthetic ID', ylabel='Calls avoided (count)',
                     title='Calls avoided ≠ guaranteed cost savings')
    call_axes[1].tick_params(axis='x', rotation=35)
    for ax in call_axes:
        ax.set_ylim(bottom=0)
        ax.legend()
    fig_telemetry, telemetry_axes = plt.subplots(2, 1, figsize=(14, 9), layout='constrained')
    labels = [f'{r.id}\n{r.policy}' for r in telemetry_data.itertuples()]
    for ax, model, router, complete, unit in (
        (telemetry_axes[0], 'model_latency_s', 'router_latency_s', 'accounted_latency_s', 's'),
        (telemetry_axes[1], 'model_cost_usd', 'router_cost_usd', 'total_cost_usd', 'USD'),
    ):
        known_indices = [i for i, value in enumerate(telemetry_data[model]) if value is not None]
        ax.bar([i - .18 for i in known_indices],
               [telemetry_data.iloc[i][model] for i in known_indices], width=.36,
               label=f'Model subtotal: known {len(known_indices)}/{len(rows)} policy-ID rows')
        ax.bar([i + .18 for i in range(len(rows))], telemetry_data[router].tolist(),
               width=.36, label=f'Router only: {len(rows)}/{len(rows)} known; not added twice')
        for i, value in enumerate(telemetry_data[complete]):
            if value is None:
                ax.annotate('total null', (i, 0), xytext=(0, 8),
                            textcoords='offset points', rotation=90, ha='center')
        ax.set_xticks(range(len(rows)), labels, rotation=35, ha='right')
        ax.set(xlabel='Synthetic ID / policy (5 paired IDs, 10 rows)',
               ylabel=f'Declared synthetic telemetry ({unit})',
               title=f'Model and router components; unknown omitted, NOT zero ({unit})')
        ax.set_ylim(bottom=0)
        ax.legend()
    return (fig_calls, fig_telemetry), (*call_axes, *telemetry_axes), dict(
        counts=count_data, avoided=avoided_data, telemetry=telemetry_data)
