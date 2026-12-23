"""AP642: reconcile displayed HTML and display-time bars with barrier ledgers."""
import copy
from html.parser import HTMLParser
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/cache_stampede_accounting_offline.ipynb'


class Rows(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        elif tag in ('th', 'td'):
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('th', 'td') and self.cell is not None:
            self.row.append(''.join(self.cell).strip())
            self.cell = None
        elif tag == 'tr':
            self.rows.append(self.row)
            self.row = None


def records(html):
    rows = Rows(html).rows
    assert rows and all(len(row) == len(rows[0]) for row in rows)
    assert len(set(rows[0])) == len(rows[0])
    return [dict(zip(rows[0][1:], row[1:])) for row in rows[1:]]


def keyed(rows, *keys):
    result = {tuple(row[k] for k in keys): row for row in rows}
    assert len(result) == len(rows), 'duplicate display key'
    return result


def check(tables, figures, replay, n):
    assert len(tables) == 5
    requests, calls, summaries, barriers, phases = tables
    req = keyed(requests, 'schedule', 'request_id')
    call = keyed(calls, 'schedule', 'request_id')
    summary = keyed(summaries, 'schedule')
    phase = keyed(phases, 'schedule', 'phase')
    assert set(req) == {(s, str(i)) for s in ('sequential', 'concurrent') for i in range(n + 1)}
    expected_call_keys = {('sequential', '0')} | {('concurrent', str(i)) for i in range(n)}
    assert set(call) == expected_call_keys
    assert set(summary) == {('sequential',), ('concurrent',)}
    assert set(phase) == {(s, p) for s in ('sequential', 'concurrent')
                          for p in ('initial_batch', 'warm_after_publish')}
    assert barriers == [dict(schedule='concurrent', cache_entries='0', misses=str(n),
                             generate_calls=str(n), store_requests='0')]
    assert replay['runs']['concurrent']['before_release'] == dict(
        cache_entries=0, misses=n, generate_calls=n, store_requests=0)
    for schedule in ('sequential', 'concurrent'):
        run = replay['runs'][schedule]
        generated = n if schedule == 'concurrent' else 1
        cost = n * (n + 1) / 200 if schedule == 'concurrent' else .01
        hits = n + 1 - generated
        raw_req = {str(r['request_id']): r for r in run['responses']}
        raw_calls = {str(r['request_id']): r for r in run['generate_log']}
        assert set(raw_req) == {str(i) for i in range(n + 1)}
        assert set(raw_calls) == {str(i) for i in range(generated)}
        assert run['initial'] == dict(cache_entries=0, store_requests=0)
        assert run['calls_before_followup'] == run['generate_calls'] == generated
        assert run['final_cache_entries'] == 1
        for i in range(n + 1):
            rid = str(i)
            row = req[schedule, rid]
            miss = i < generated
            price = (i + 1) / 100 if miss else 0
            assert row['phase'] == ('initial_batch' if i < n else 'warm_after_publish')
            assert row['cache_hit'] == str(not miss)
            assert row['cache_miss'] == str(miss)
            assert int(row['generate_calls']) == int(miss)
            assert row['review_status'] == 'not_reviewed'
            assert raw_req[rid]['cached'] is (not miss)
            for field in ('response_cost_usd', 'call_cost_usd'):
                assert float(row[field]) == pytest.approx(price)
            assert raw_req[rid]['cost_usd'] == pytest.approx(price)
            if miss:
                assert float(call[schedule, rid]['cost_usd']) == pytest.approx(price)
                assert raw_calls[rid]['cost_usd'] == pytest.approx(price)
        row = summary[schedule,]
        for field, expected in dict(requests=n + 1, generate_calls=generated,
                cache_misses=generated, cache_hits=hits, hit_rate_denominator=n + 1,
                initial_cache_entries=0, final_cache_entries=1, persisted_requests=n + 1,
                unknown_cost_requests=0).items():
            assert int(row[field]) == expected
        assert float(row['cache_hit_rate']) == pytest.approx(hits / (n + 1), abs=5.1e-7)
        for field in ('call_cost_usd', 'response_cost_usd', 'persisted_cost_usd', 'stats_cost_usd'):
            assert float(row[field]) == pytest.approx(cost)
        assert run['persisted_requests'] == run['stats']['total_requests'] == n + 1
        assert run['stats']['cache_hits'] == hits
        assert run['stats']['cache_hit_rate'] == hits / (n + 1)
        assert run['persisted_cost_usd'] == pytest.approx(cost)
        assert run['stats']['total_cost_usd'] == pytest.approx(cost)
        for p, size, gens, phits, price in (
                ('initial_batch', n, generated, n - generated, cost),
                ('warm_after_publish', 1, 0, 1, 0)):
            r = phase[schedule, p]
            assert [int(r[k]) for k in ('requests', 'generate_calls', 'cache_hits')] == [size, gens, phits]
            assert float(r['declared_cost_usd']) == pytest.approx(price)
    assert len(figures) == 1 and len(figures[0]) == 2
    for idx, axis in enumerate(figures[0]):
        assert axis['ticks'] == ['sequential', 'concurrent']
        assert axis['xlabel'] == 'Schedule (independent cold cache/store)'
        assert axis['ylabel'] == ('Generation calls (count)' if idx == 0 else 'Declared synthetic generation cost (USD)')
        assert axis['title'] == ('Duplicate work despite one final cache entry' if idx == 0 else 'Call-ledger costs, not provider prices')
        assert axis['bottom'] == 0
        assert axis['legend'] == [f'initial_batch (requests/schedule = {n})', 'warm_after_publish (requests/schedule = 1)']
        values = [1, n, 0, 0] if idx == 0 else [.01, n * (n + 1) / 200, 0, 0]
        assert len(axis['bars']) == 4
        for bar, center, height in zip(axis['bars'], [-.18, .82, .18, 1.18], values):
            assert bar == pytest.approx([center, .36, height])
        assert axis['annotations'] == [format(v, '.2g') for v in values]


@pytest.fixture(scope='module', params=[2, 4])
def presentation(request, tmp_path_factory):
    temp = tmp_path_factory.mktemp(f'AP642-{request.param}')
    original = NOTEBOOK.read_bytes()
    nb = nbformat.reads(original.decode(), 4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
            cell.source = cell.source.replace('REQUEST_COUNT = 3', f'REQUEST_COUNT = {request.param}')
    guard = '''
import sys, json, tempfile
from pathlib import Path
sys.path.insert(0, ROOT_PATH)
tempfile.tempdir = TEMP_PATH
from examples import cache_stampede_offline as _h
_replay_original = _h.run_replay
_observations, _figures = [], []
def _replay(**kwargs):
    result = _replay_original(root=TEMP_PATH, **kwargs)
    _observations.append(json.loads(json.dumps(result)))
    return result
_h.run_replay = _replay
_offline = _h.offline_only()
_offline.__enter__()
import IPython.display as _d
from matplotlib.figure import Figure
_display_original = _d.display
def _display(*objects, **kwargs):
    for obj in objects:
        if isinstance(obj, Figure):
            _figures.append([dict(title=a.get_title(), xlabel=a.get_xlabel(),
                ylabel=a.get_ylabel(), bottom=a.get_ylim()[0],
                ticks=[t.get_text() for t in a.get_xticklabels()],
                legend=[t.get_text() for t in a.get_legend().get_texts()],
                bars=[[p.get_x()+p.get_width()/2, p.get_width(), p.get_height()] for p in a.patches],
                annotations=[t.get_text() for t in a.texts]) for a in obj.axes])
    return _display_original(*objects, **kwargs)
_d.display = _display
'''.replace('ROOT_PATH', repr(str(ROOT))).replace('TEMP_PATH', repr(str(temp)))
    nb.cells.insert(0, nbformat.v4.new_code_cell(guard))
    nb.cells.append(nbformat.v4.new_code_cell(
        "print('AP642_CAPTURE=' + json.dumps([_observations, _figures], default=float))"))
    try:
        NotebookClient(nb, timeout=120, kernel_name='python3', resources={
            'metadata': {'path': str(ROOT)}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == original
    codes = [c for c in nb.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in codes)
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    htmls = [o.data['text/html'] for o in outputs if 'text/html' in o.get('data', {})]
    captured = ''.join(o.get('text', '') for o in nb.cells[-1].outputs)
    observations, figures = json.loads(captured.split('AP642_CAPTURE=', 1)[1])
    assert len(observations) == 1
    assert not list(temp.rglob('*.sqlite3'))
    return [records(h) for h in htmls], figures, observations[0], request.param


def test_displayed_tables_and_figure_reconcile_with_barrier(presentation):
    check(*presentation)


@pytest.mark.parametrize('mutation', ['omit_warm', 'entry_is_generate', 'swap_schedule_cost'])
def test_display_mutations_are_rejected(presentation, mutation):
    tables, figures, replay, n = copy.deepcopy(presentation)
    if mutation == 'omit_warm':
        tables[0] = [r for r in tables[0] if r['phase'] != 'warm_after_publish']
    elif mutation == 'entry_is_generate':
        for r in tables[2]:
            r['generate_calls'] = r['final_cache_entries']
    else:
        tables[2][0]['stats_cost_usd'], tables[2][1]['stats_cost_usd'] = (
            tables[2][1]['stats_cost_usd'], tables[2][0]['stats_cost_usd'])
    with pytest.raises(AssertionError):
        check(tables, figures, replay, n)


def test_figure_cost_mutation_is_rejected(presentation):
    tables, figures, replay, n = copy.deepcopy(presentation)
    figures[0][1]['bars'][0][2], figures[0][1]['bars'][1][2] = (
        figures[0][1]['bars'][1][2], figures[0][1]['bars'][0][2])
    with pytest.raises(AssertionError):
        check(tables, figures, replay, n)
