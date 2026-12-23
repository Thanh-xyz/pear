"""Presentation/accounting for AP118 manifests; never executes inference itself."""
from collections import Counter
import json

import pandas as pd


def tour_tables(tours):
    """Fail closed before rendering if manifest counters disagree with turns."""
    assert [tour['mode'] for tour in tours] == ['full', 'hint']
    rows, summaries = [], []
    for tour in tours:
        turns = tour['turns']
        assert [t['id'] for t in turns] == [f'{i:02d}' for i in range(1, 11)]
        assert Counter(t['synthetic_difficulty'] for t in turns) == {
            'easy': 3, 'medium': 4, 'hard': 3}
        assert tour['initial_store_requests'] == 0
        assert tour['total_requests'] == len(turns) == 10
        assert tour['cache_hits'] == sum(t['cached'] for t in turns)
        assert tour['generator_calls'] == sum(t['generator_calls_delta'] for t in turns)
        assert turns[0]['question_sha256'] == turns[-1]['question_sha256']
        assert turns[0]['cached'] is False and turns[0]['generator_calls_delta'] > 0
        assert turns[-1]['cached'] is True and turns[-1]['generator_calls_delta'] == 0
        for turn in turns:
            assert turn['mode'] == tour['mode'] and turn['requested_model'] == 'auto'
            assert type(turn['cached']) is bool
            assert type(turn['generator_calls_delta']) is int
            assert turn['generator_calls_delta'] >= 0
            assert (turn['generator_calls_delta'] == 0) == turn['cached']
            assert turn['cost_usd'] is None and turn['latency_ms'] is None
            assert all(set(step) <= {'step', 'tier'} for step in turn['trace'])
            rows.append({
                'mode': turn['mode'], 'id': turn['id'],
                'synthetic_difficulty': turn['synthetic_difficulty'],
                'tier': turn['tier'], 'cached': turn['cached'],
                'generator_calls_delta': turn['generator_calls_delta'],
                'question_sha256': turn['question_sha256'],
                'trace_step_tier': json.dumps(turn['trace'], ensure_ascii=False),
                'cost_usd': 'unknown', 'latency_ms': 'unknown',
                'review_status': 'not_reviewed',
            })
        summaries.append({
            'mode': tour['mode'], 'requests_count': len(turns),
            'cache_hits_count': tour['cache_hits'],
            'hit_fraction_of_requests': f"{tour['cache_hits']}/{len(turns)}",
            'generator_calls_count': tour['generator_calls'],
            'cost_usd': 'unknown', 'latency_ms': 'unknown',
        })
    return pd.DataFrame(rows), pd.DataFrame(summaries)


def table_html(frame, table_id):
    return frame.to_html(index=False, escape=True, table_id=table_id)
