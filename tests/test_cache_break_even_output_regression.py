"""AP647: reconcile actual display boundaries in a fresh, offline kernel.

Only the in-memory notebook is instrumented; no notebook or production output
is rewritten. Wall-clock execution time is not a cache latency measurement.
"""
import copy
import hashlib
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/cache_overhead_break_even_offline.ipynb'
MARKER = 'AP647_CAPTURE='


def _split(frame):
    return json.loads(frame.to_json(orient='split'))


@pytest.fixture(scope='module')
def captured(tmp_path_factory):
    scratch = tmp_path_factory.mktemp('ap647-kernel')
    before = hashlib.sha256(NOTEBOOK.read_bytes()).hexdigest()
    nb = nbformat.read(NOTEBOOK, 4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    setup = r'''
import json, socket
from contextlib import ExitStack
from unittest.mock import patch
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import IPython.display as ipdisplay
from pathlib import Path
import sys
sys.path.insert(0, str(AP389_REPO_ROOT))
def denied(*args, **kwargs):
    raise AssertionError('AP647 network/default client forbidden')
guards = ExitStack()
for name in ('connect', 'connect_ex', 'sendto', 'sendmsg', 'bind', 'listen'):
    guards.enter_context(patch.object(socket.socket, name, denied))
for name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex'):
    guards.enter_context(patch.object(socket, name, denied))
guards.enter_context(patch('src.chains.chain._default_client_factory', denied))
guards.enter_context(patch('src.llm_client.get_client', denied))
tables = {}
original_display = ipdisplay.display
def capture_display(*objects, **kwargs):
    for obj in objects:
        for name in ('durations', 'counts', 'component_ms', 'summary'):
            if obj is globals().get(name):
                tables[name] = json.loads(obj.to_json(orient='split'))
                break
        else:
            if hasattr(obj, 'columns') and 'answers_match_gold' in obj.columns:
                tables['paired_requests'] = json.loads(obj.to_json(orient='split'))
    return original_display(*objects, **kwargs)
ipdisplay.display = capture_display
original_show = plt.show
plots = []
def capture_show(*args, **kwargs):
    for number in plt.get_fignums():
        figure = plt.figure(number)
        plots.append([{
            'heights': [[float(bar.get_height()) for bar in c] for c in ax.containers],
            'bottoms': [[float(bar.get_y()) for bar in c] for c in ax.containers],
            'xlabel': ax.get_xlabel(), 'ylabel': ax.get_ylabel(),
            'ylim': list(ax.get_ylim()),
            'legend': [t.get_text() for t in ax.get_legend().get_texts()],
        } for ax in figure.axes])
    return original_show(*args, **kwargs)
plt.show = capture_show
'''
    nb.cells.insert(0, nbformat.v4.new_code_cell(
        f'AP389_REPO_ROOT = {str(ROOT)!r}\n' + setup))
    nb.cells.append(nbformat.v4.new_code_cell(
        "print('AP647_CAPTURE=' + json.dumps({'tables': tables, 'plots': plots, "
        "'result': result, 'events': json.loads(events.to_json(orient='records')), "
        "'requests': requests.to_dict(orient='records')}, allow_nan=False))\n"
        "plt.close('all')\nguards.close()"))
    NotebookClient(nb, timeout=180, kernel_name='python3',
                   resources={'metadata': {'path': str(scratch)}}).execute()
    assert hashlib.sha256(NOTEBOOK.read_bytes()).hexdigest() == before
    assert not list(scratch.iterdir()), 'No implicit notebook artifacts'
    assert not any(o.output_type == 'error' for c in nb.cells
                   if c.cell_type == 'code' for o in c.outputs)
    lines = [line for c in nb.cells if c.cell_type == 'code' for o in c.outputs
             if o.output_type == 'stream' for line in o.text.splitlines()
             if line.startswith(MARKER)]
    assert len(lines) == 1
    return json.loads(lines[0][len(MARKER):])


def _reconcile(capture):
    from examples import cache_overhead_break_even_offline as harness

    result, tables = capture['result'], capture['tables']
    components = ['encoder', 'lookup', 'router', 'generation', 'put']
    costs = harness.ASSUMED_MS
    assert result['assumed_event_ms'] == costs
    assert tables['durations'] == _split(pd.DataFrame([
        {'event': k, 'assumed_exclusive_ms_per_event': costs[k]} for k in components]))
    events = pd.DataFrame(capture['events'])
    requests = pd.DataFrame(capture['requests'])
    expected_events, expected_requests, summaries = [], [], []
    assert len(result['paired']) == 2
    for pair, (schedule, keys), totals in zip(result['paired'], harness.SCHEDULES.items(),
                                           [(525, 851, -326), (2100, 1001, 1099)]):
        assert pair['schedule'] == schedule
        n = len(keys)
        assert pair['requests'] == n
        serial = {}
        for mode in ('off', 'on'):
            run = pair[mode]
            ledger, records = run['event_ledger'], run['records']
            assert len(records) == n
            for position, (key, record) in enumerate(zip(keys, records)):
                assert record['request_id'] == position
                assert record['question_id'] == key
                assert record['answer'] == record['gold'] == harness.FIXTURE[key][1]
                es = [e for e in ledger if e['request_id'] == position]
                assert record['counts'] == {k: sum(e['event'] == k for e in es)
                                            for k in components if any(e['event'] == k for e in es)}
                assert sum(e['assumed_exclusive_ms'] for e in es) == record['assumed_serial_ms']
            assert all(e['request_id'] in range(n) and e['event'] in components for e in ledger)
            assert all(e['assumed_exclusive_ms'] == costs[e['event']] for e in ledger)
            counts = {k: sum(e['event'] == k for e in ledger) for k in components}
            assert run['counts'] == counts
            if mode == 'on':
                misses = sum(r['match'] == 'miss' for r in records)
                semantic = sum(r['match'] == 'semantic' for r in records)
                assert counts['encoder'] == 2 * misses + semantic - 1
                assert counts['lookup'] == n
                assert counts['put'] == counts['generation'] == counts['router'] == misses
            serial[mode] = sum(counts[k] * costs[k] for k in components)
            assert serial[mode] == run['assumed_serial_ms']
            assert all(run[k] is None for k in ('real_cost_usd', 'real_token_usage', 'measured_end_to_end_ms'))
            expected_events.extend({'schedule': schedule, 'mode': mode, **e} for e in ledger)
            expected_requests.extend({'schedule': schedule, 'mode': mode, **r} for r in records)
        assert (serial['off'], serial['on'], serial['off'] - serial['on']) == totals
        on = pair['on']['records']
        hits = sum(r['match'] in ('exact', 'semantic') for r in on)
        semantic = sum(r['match'] == 'semantic' for r in on)
        q, hit_rate = semantic / hits, hits / n
        # Independently solve saved = 0 for H/N; do not call break_even().
        e, l, r, g, p = (costs[k] for k in components)
        threshold = (l + 2 * e + p - e / n) / (g + r + 2 * e - e * q + p)
        assert pair['hit_rate'] == hit_rate
        assert pair['semantic_fraction_of_hits'] == q
        assert q != hit_rate  # hits denominator is not requests
        assert pair['break_even_hit_rate'] == pytest.approx(threshold)
        saved = hits * (g + r) - n * l - (2 * (n - hits) + semantic - 1) * e - (n - hits) * p
        assert saved == pair['formula_time_saved_ms'] == pair['assumed_time_saved_ms'] == totals[2]
        assert pair['real_cost_savings_usd'] is None
        summaries.append(dict(schedule=schedule, requests=n, generations_avoided=hits,
                              hit_rate=hit_rate, semantic_fraction_of_hits=q,
                              break_even_hit_rate=threshold, off_ms=serial['off'],
                              on_ms=serial['on'], saved_ms=saved))
    # DataFrame union adds a missing tier column to non-generation events.
    assert capture['events'] == [{'tier': None, **e} for e in expected_events]
    assert capture['requests'] == expected_requests
    assert result['provider_price_usd'] is None
    counts = events.groupby(['schedule', 'mode', 'event'], sort=False).size().unstack(fill_value=0).reindex(columns=components, fill_value=0)
    milliseconds = events.groupby(['schedule', 'mode', 'event'], sort=False).assumed_exclusive_ms.sum().unstack(fill_value=0).reindex(columns=components, fill_value=0)
    assert tables['counts'] == _split(counts)
    assert tables['component_ms'] == _split(milliseconds)
    summary = pd.DataFrame(summaries)
    assert tables['summary'] == _split(summary)
    paired = requests[requests['mode'] == 'off'].merge(requests[requests['mode'] == 'on'], on=['schedule', 'request_id'], suffixes=('_off', '_on'), validate='one_to_one')
    paired['answers_match_gold'] = (paired.answer_off == paired.gold_off) & (paired.answer_on == paired.gold_on) & (paired.answer_off == paired.answer_on)
    assert len(paired) == 25 and paired.answers_match_gold.all()
    assert (paired.question_id_off == paired.question_id_on).all()
    columns = ['schedule', 'request_id', 'question_id_off', 'answer_off', 'answer_on', 'gold_on', 'match_on', 'assumed_serial_ms_off', 'assumed_serial_ms_on', 'answers_match_gold']
    assert tables['paired_requests'] == _split(paired[columns])
    assert len(capture['plots']) == 1
    left, right = capture['plots'][0]
    ordered = milliseconds.reindex(pd.MultiIndex.from_tuples([(s, m) for s in summary.schedule for m in ('off', 'on')]))
    bottom = [0.] * 4
    assert len(left['heights']) == len(components)
    for i, component in enumerate(components):
        heights = ordered[component].tolist()
        assert left['heights'][i] == pytest.approx(heights)
        # Pandas stacks strictly positive values on the positive cumulative
        # total, but puts zero-height bars on its (here empty) negative stack.
        expected_bottom = [b if h > 0 else 0. for b, h in zip(bottom, heights)]
        assert left['bottoms'][i] == pytest.approx(expected_bottom)
        bottom = [b + h for b, h in zip(bottom, left['heights'][i])]
    assert bottom == [525, 851, 2100, 1001]
    assert len(right['heights']) == 2
    for heights, column in zip(right['heights'], ('hit_rate', 'break_even_hit_rate')):
        assert heights == pytest.approx(summary[column].tolist())
    for axis in (left, right):
        assert axis['xlabel'] and axis['ylabel'] and axis['legend']
        assert axis['ylim'][0] == 0
    assert 'ms' in left['ylabel'] and right['ylim'] == [0, 1]
    assert left['legend'] == components


def test_clean_kernel_display_reconciliation(captured):
    _reconcile(captured)


@pytest.mark.parametrize('mutation', [
    'event_duration', 'duration_units', 'zero_bar_baseline', 'positive_bar_baseline',
])
def test_negative_controls_reject_duration_or_unit_drift(captured, mutation):
    changed = copy.deepcopy(captured)
    if mutation == 'event_duration':
        changed['result']['paired'][0]['on']['event_ledger'][0]['assumed_exclusive_ms'] += 1
    elif mutation == 'duration_units':
        changed['tables']['durations']['columns'][1] = 'assumed_exclusive_seconds_per_event'
    else:
        # The put component has empty off bars and positive on bars. Reject
        # baseline drift in both cases rather than skipping empty rectangles.
        position = 0 if mutation == 'zero_bar_baseline' else 1
        changed['plots'][0][0]['bottoms'][4][position] += 1
    with pytest.raises(AssertionError):
        _reconcile(changed)
