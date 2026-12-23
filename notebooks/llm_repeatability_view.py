"""Presentation-only cached views of the AP233 contract (no router calls)."""
from copy import deepcopy

import pandas as pd


def make_tables(result):
    records = pd.DataFrame(deepcopy(result['records']), dtype=object)
    records['review_status'] = 'not_reviewed'
    by_id = pd.DataFrame.from_dict(
        {key: {k: v for k, v in row.items() if k != 'overhead'}
         for key, row in result['by_id'].items()}, orient='index', dtype=object)
    by_id.index.name = 'id'
    overhead = pd.DataFrame([
        {'measurement': field, 'unit': unit, **deepcopy(result['overhead'][field]),
         'calls_denominator': result['overhead']['n_calls'],
         'coverage': result['overhead'][field]['known_count'] / result['overhead']['n_calls']}
        for field, unit in [('input_tokens', 'tokens'), ('output_tokens', 'tokens'),
                            ('thinking_tokens', 'tokens'), ('cost_usd', 'synthetic USD')]
    ], dtype=object)
    return records, by_id, overhead


def filter_cached(records, *, identity=None, tier=None, fallback=None):
    """Exact filters; None means all, empty string means no matching value."""
    mask = pd.Series(True, index=records.index)
    for field, value in [('id', identity), ('tier', tier), ('fallback', fallback)]:
        if value is not None:
            mask &= records[field].eq(value)
    return records.loc[mask].copy(deep=True)
