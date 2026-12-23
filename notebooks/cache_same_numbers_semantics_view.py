"""Presentation only: materialize helper observations once, then filter copies."""
from copy import deepcopy

import pandas as pd

from examples.cache_same_numbers_semantics_offline import fixture_cases, run_example


def build_view():
    fixture = fixture_cases()
    report = run_example(fixture)
    entries = {e['entry_id']: e['text'] for e in fixture['entries']}
    queries = {q['query_id']: q for q in fixture['queries']}
    records = []
    for observation in report['observations']:
        query = queries[observation['query_id']]
        records.append({
            **deepcopy(observation),
            'original_text': entries[query['base_entry_id']],
            'variant_text': query['text'],
            'base_entry_id': query['base_entry_id'],
            'fixture_equivalent_to_base': query['base_entry_id'] in query['relevant_entry_ids'],
            'actual_hit': observation['returned_entry_id'] is not None,
            'review_status': 'not_reviewed',
        })
    return fixture, report, pd.DataFrame(records)


def select_cases(table, *, guard=None, kind=None, query_id=None):
    selected = table
    for column, value in [('require_same_numbers', guard), ('kind', kind),
                          ('query_id', query_id)]:
        if value is not None:
            selected = selected.loc[selected[column].eq(value)]
    # Deep detach list-valued oracle/signature columns as well as pandas blocks.
    return pd.DataFrame(deepcopy(selected.to_dict('records')), columns=table.columns)


def hit_rates(table):
    return (table.groupby(['kind', 'require_same_numbers'], sort=False)
            .agg(n_pairs=('query_id', 'size'), actual_hits=('actual_hit', 'sum'))
            .assign(hit_rate=lambda frame: frame.actual_hits / frame.n_pairs)
            .reset_index())


def plot_hit_rates(rates):
    import matplotlib.pyplot as plt

    kinds = list(dict.fromkeys(rates['kind']))
    fig, ax = plt.subplots(figsize=(12, 5), layout='constrained')
    for guard, shift in [(False, -0.2), (True, 0.2)]:
        rows = rates.loc[rates.require_same_numbers.eq(guard)].set_index('kind').loc[kinds]
        bars = ax.bar([i + shift for i in range(len(kinds))], rows.hit_rate,
                      width=0.4, label=f'Number guard {"ON" if guard else "OFF"}')
        ax.bar_label(bars, labels=[f'{int(h)}/{int(n)}' for h, n in
                                   zip(rows.actual_hits, rows.n_pairs)], padding=3)
    ax.set_xticks(range(len(kinds)), kinds, rotation=22, ha='right')
    ax.set_ylim(0, 1.18)
    ax.set_ylabel('Actual hit rate [0–1], unitless')
    ax.set_xlabel('Pair type; labels = actual hits / n_pairs (denominator per guard)')
    ax.set_title('Synthetic fixture: a hit is NOT evidence of semantic correctness')
    ax.legend()
    return fig, ax
