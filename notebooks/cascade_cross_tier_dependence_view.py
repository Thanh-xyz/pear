"""Presentation only for the frozen AP312 synthetic replay (no routing rules)."""
import pandas as pd

FIXTURE_SHA256 = '5276ca562182f9c84d6fb464726126ee815a336d39020b802eff5dafbea9e4f8'


def rate_text(value):
    n, d = value['count'], value['denominator']
    return f'{n}/{d} = {value["rate"]:.1%}' if d else 'unknown (0/0)'


def tables(payload):
    assert payload['fixture_sha256'] == FIXTURE_SHA256, 'Synthetic fixture changed'
    marginal_rows, vote_rows, summary_rows, item_rows, calls = [], [], [], [], []
    for regime, tiers in payload['potential_marginals'].items():
        for tier, stats in tiers.items():
            marginal_rows.append(dict(regime=regime, tier=tier,
                potential_consensus=rate_text(stats['consensus']),
                potential_correct=rate_text(stats['consensus_correct']),
                potential_vote_shapes=str(sorted(stats['vote_shapes'].items()))))
            for position, value in enumerate(stats['vote_correct_by_position'], 1):
                vote_rows.append(dict(regime=regime, tier=tier, position=position,
                    potential_vote_correct=rate_text(value)))
    for row in payload['rows']:
        item_rows.append(dict(regime=row['regime'], id=row['id'], gold=row['gold'],
            answer=row['result']['answer'], final_tier=row['result']['final_tier'],
            correct=row['correct'], flash_dispatched=row['flash_dispatched'],
            pro_dispatched=row['pro_dispatched'], review_status='not_reviewed'))
        calls.extend(dict(regime=row['regime'], **call) for call in row['ledger'])
    ledger = pd.DataFrame(calls)
    for summary in payload['summaries']:
        regime = summary['regime']
        observed = ledger.loc[ledger.regime.eq(regime)]
        summary_rows.append(dict(regime=regime,
            flash_potential=rate_text(summary['flash_correct_all_potential']),
            flash_given_escalated=rate_text(summary['flash_correct_given_escalated']),
            pro_given_escalated=rate_text(summary['pro_correct_given_escalated']),
            final_correct=rate_text(summary['final_correct']),
            final_accuracy=summary['final_correct']['rate'],
            flash_conditional_accuracy=summary['flash_correct_given_escalated']['rate'],
            calls_count=len(observed), cost_usd=observed.cost_usd.sum(),
            latency_s=observed.latency_s.sum()))
    return (pd.DataFrame(marginal_rows), pd.DataFrame(vote_rows),
            pd.DataFrame(summary_rows), pd.DataFrame(item_rows), ledger)


def filter_table(frame, ident='all', regime='all'):
    selected = frame
    if ident != 'all':
        selected = selected.loc[selected.id.eq(ident)]
    if regime != 'all':
        selected = selected.loc[selected.regime.eq(regime)]
    return selected.copy()


def plot_comparison(summary):
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 4, figsize=(16, 4), layout='constrained')
    for ax, field, label in zip(axes,
            ('flash_conditional_accuracy', 'final_accuracy', 'cost_usd', 'latency_s'),
            ('Flash correct / escalated IDs (fraction; n=4 each)',
             'Final correct / all IDs (fraction; n=8 each)',
             'Synthetic total cost (USD / regime)',
             'Synthetic cumulative serial latency (s / regime)')):
        bars = ax.bar(summary.regime, summary[field], label=label, color=['#2878B5', '#D47720'])
        ax.set_xlabel('Synthetic regime')
        ax.set_ylabel(label)
        ax.set_ylim(bottom=0, top=1.15 if 'accuracy' in field else None)
        ax.tick_params(axis='x', rotation=18)
        ax.legend(loc='upper left', bbox_to_anchor=(0, 1.22), fontsize=7)
        labels = ([r.flash_given_escalated for r in summary.itertuples()] if field == 'flash_conditional_accuracy'
                  else [r.final_correct for r in summary.itertuples()] if field == 'final_accuracy'
                  else [f'{v:.3f}' for v in summary[field]])
        ax.bar_label(bars, labels=labels, fontsize=8)
    fig.suptitle('AP384: synthetic dependence control — marginal Flash correctness fixed at 4/8')
    return fig, axes
