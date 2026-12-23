"""AP621: independent six-ID oracle, actual fresh-kernel HTML/display artists."""
import copy
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/chain_stopping_selection_offline.ipynb'
# Specification, not imported from the harness, view or notebook namespace.
IDS = ['easy-a', 'easy-b', 'hard-rescue', 'hard-stuck-a',
       'hard-stuck-b', 'hard-unknown']
HARD = IDS[2:]
SUMMARY = dict(n=6, correctness_pairs=5, correctness_unknown_pairs=1,
               accuracy_delta=.2, total_latency_delta_s=12.)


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
        elif tag == 'tr' and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def records(html):
    rows = Rows(html).rows
    assert rows and all(len(r) == len(rows[0]) for r in rows)
    return [dict(zip(rows[0][1:], r[1:])) for r in rows[1:]]


def check_rows(actual, expected):
    assert len(actual) == len(expected)
    for a, e in zip(actual, expected):
        for key, value in e.items():
            if value is None:
                assert a[key] in ('None', 'NaN', 'nan', '<NA>')
            elif isinstance(value, bool):
                assert a[key] == str(value)
            elif isinstance(value, list):
                # Pandas HTML formats list cells without quotes and truncates
                # at the default max_colwidth=50 (one padding character
                # plus three dots); do not alter notebook display.
                rendered = '[' + ', '.join(value) + ']'
                assert a[key] == (rendered[:46] + '...' if len(rendered) > 50 else rendered)
            elif isinstance(value, (float, int)):
                assert float(a[key]) == pytest.approx(value, abs=5.1e-7)
            else:
                assert a[key] == str(value)


def check_html(htmls):
    assert len(htmls) == 5
    observed, reached, steps, paired, hist = map(records, htmls)
    groups = [(0, 1, IDS, 5, 2/5, 4), (1, 1, IDS[:2], 2, 1., 4),
              (1, 2, HARD, 3, 1/3, 7)]
    check_rows(observed, [dict(budget=b, verify_loops=l, ids=ids, n=len(ids),
        correctness_known=k, correctness_unknown=len(ids)-k,
        correctness_coverage=k/len(ids), accuracy=acc, latency_known=len(ids),
        total_latency_s=t*len(ids), mean_latency_s=t, cost_usd=None)
        for b, l, ids, k, acc, t in groups])
    check_rows(reached, [dict(budget=b, round=r, ids=ids, n_observed=len(ids),
        n_initial=6, coverage=len(ids)/6, easy=sum(i.startswith('easy') for i in ids),
        hard=sum(i.startswith('hard') for i in ids))
        for b, r, ids in [(0, 1, IDS), (1, 1, IDS), (1, 2, HARD)]])
    expected_steps = []
    for b in (0, 1):
        for r in range(b+2):
            for step in (['analyze'] if r == 0 else ['solve', 'verify']):
                ids = HARD if r == 2 else IDS
                t = 2 if step == 'solve' else 1
                expected_steps.append(dict(budget=b, round=r, step=step, ids=ids,
                    n_calls=len(ids), latency_known=len(ids), latency_unknown=0,
                    mean_latency_s=t, p50_known_latency_s=t, p95_known_latency_s=t,
                    cost_usd=None))
    check_rows(steps, expected_steps)
    check_rows(paired, [dict(id=i, correct_0=None if i == 'hard-unknown' else i in IDS[:2],
        correct_1=None if i == 'hard-unknown' else i in IDS[:3],
        correct_delta=None if i == 'hard-unknown' else int(i == 'hard-rescue'),
        latency_0_s=4, latency_1_s=4 if i in IDS[:2] else 7,
        latency_delta_s=0 if i in IDS[:2] else 3) for i in IDS])
    check_rows(hist, [dict(budget=b, verify_loops=l, n=len(ids), ids=ids)
                      for b, l, ids, *_ in groups])


def check_dicts(dicts):
    assert dicts == [SUMMARY, dict(trace_calls=44, reported_calls=44,
        verify_calls=16, cost_usd=None), dict(oracle_trace_unchanged=True,
        missing_ids_retained=6, review_status='not_reviewed')]


def check_artists(figures):
    assert len(figures) == 1 and len(figures[0]) == 4
    selected, reached, steps, hist = figures[0]
    assert [p[2] for p in selected['bars']] == [4, 4, 7]
    assert selected['ticks'] == ['retry=0, loops=1\nn=6', 'retry=1, loops=1\nn=2',
                                 'retry=1, loops=2\nn=4']
    assert [p[2:] for p in reached['bars']] == [[2, 0], [2, 0], [0, 0],
                                                               [4, 2], [4, 2], [4, 0]]
    assert reached['ticks'] == ['retry=0, round=1\nn=6/6',
                                'retry=1, round=1\nn=6/6', 'retry=1, round=2\nn=4/6']
    assert steps['lines'] == [[[1, 2], [2., 2.]], [[1, 2], [1., 1.]]]
    for actual, expected in zip(hist['bars'], [[.85, .3, 6, 0],
                                              [1.15, .3, 2, 0], [2.15, .3, 4, 0]]):
        assert actual == pytest.approx(expected)
    assert len(hist['bars']) == 3
    assert hist['legend'] == ['retry budget=0, N=6', 'retry budget=1, N=6']
    for a in figures[0]:
        assert a['xlabel'] and a['ylabel'] and a['title'] and a['legend']
        assert a['bottom'] == 0
    assert 'synthetic' in selected['ylabel'] and 'synthetic' in steps['ylabel']


GUARD = '''
import socket, json
def _deny(*a, **k):
    raise AssertionError('AP621 forbids network and default model client')
for _n in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    if hasattr(socket.socket, _n): setattr(socket.socket, _n, _deny)
for _n in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _n, _deny)
import src.chains.chain as _chain
_chain._default_client_factory = _deny
import IPython.display as _display
from matplotlib.figure import Figure as _Figure
_original_display = _display.display
_figures, _dicts = [], []
def _capture(*objects, **kwargs):
    for obj in objects:
        if isinstance(obj, dict): _dicts.append(obj.copy())
        if isinstance(obj, _Figure):
            _figures.append([dict(title=a.get_title(), xlabel=a.get_xlabel(),
                ylabel=a.get_ylabel(), bottom=float(a.get_ylim()[0]),
                ticks=[t.get_text() for t in a.get_xticklabels()],
                legend=[t.get_text() for t in a.get_legend().get_texts()],
                bars=[[float(p.get_x()+p.get_width()/2), float(p.get_width()),
                       float(p.get_height()), float(p.get_y())] for p in a.patches],
                lines=[[list(map(float,l.get_xdata())), list(map(float,l.get_ydata()))]
                       for l in a.lines]) for a in obj.axes])
    return _original_display(*objects, **kwargs)
_display.display = _capture
'''

EXPORT = '''
print('AP621_PAYLOAD=' + json.dumps(dict(figures=_figures, dicts=_dicts,
    runs=result['runs'], missing_rows=missing['result']['rows'],
    missing_pairs=missing['result']['paired'], missing_steps=missing['steps'].to_dict('records'),
    missing_summary=missing['result']['paired_summary'])))
'''


@pytest.fixture(scope='module')
def presentation():
    original = NOTEBOOK.read_bytes()
    nb = nbformat.reads(original.decode(), as_version=4)
    for c in nb.cells:
        if c.cell_type == 'code':
            c.outputs, c.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell(EXPORT))
    try:
        NotebookClient(nb, timeout=120, kernel_name='python3', resources={
            'metadata': {'path': str(ROOT)}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == original
    outputs = [o for c in nb.cells if c.cell_type == 'code' for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    htmls = [o.data['text/html'] for o in outputs if 'text/html' in o.get('data', {})]
    text = ''.join(o.get('text', '') for o in nb.cells[-1].outputs)
    payload = json.loads(text.split('AP621_PAYLOAD=', 1)[1])
    target = os.environ.get('AP621_ARTIFACT_DIR')
    if target:
        target = Path(target)
        target.mkdir(parents=True, exist_ok=True)
        nbformat.write(nb, target/'executed.ipynb')
        (target/'presentation.json').write_text(json.dumps(dict(
            notebook_sha256=hashlib.sha256(original).hexdigest(),
            html=htmls, payload=payload), indent=2))
    return htmls, payload


def test_actual_display_html_and_paired_denominator(presentation):
    check_html(presentation[0])
    check_dicts(presentation[1]['dicts'])


def test_actual_display_artists(presentation):
    check_artists(presentation[1]['figures'])


def test_independent_trace_accounting_and_unknown_usage(presentation):
    runs = presentation[1]['runs']
    assert [(r['id'], r['budget']) for r in runs] == [(i, b) for i in IDS for b in (0, 1)]
    calls = verifies = 0
    for run in runs:
        r = run['result']
        loops = 2 if run['budget'] == 1 and run['id'] in HARD else 1
        schedule = ['analyze'] + ['solve', 'verify']*loops
        assert r['verify_loops'] == loops
        assert r['total_calls'] == len(r['traces']) == len(run['ledger']) == len(schedule)
        assert [s['step'] for s in r['traces']] == schedule
        assert [s['step'] for s in run['ledger']] == schedule
        assert r['latency_s'] == 1 + 3*loops
        for s in [r] + r['traces']:
            for key in ('input_tokens', 'output_tokens', 'thinking_tokens', 'cost_usd'):
                assert s[key] is None
        calls += len(schedule)
        verifies += loops
    assert (calls, verifies) == (44, 16)


def test_missing_latency_empty_oracle_keep_all_ids(presentation):
    p = presentation[1]
    assert [(r['id'], r['budget']) for r in p['missing_rows']] == [(i, b) for i in IDS for b in (0, 1)]
    assert [r['id'] for r in p['missing_pairs']] == IDS
    assert all(r['correct'] is None for r in p['missing_rows'])
    assert all(r['correct_delta'] is None for r in p['missing_pairs'])
    assert [r['latency_s'] for r in p['missing_rows'][:2]] == [None, None]
    assert p['missing_summary'] == dict(n=6, correctness_pairs=0,
        correctness_unknown_pairs=6, accuracy_delta=None, total_latency_delta_s=None)
    missing = [s for s in p['missing_steps'] if s['latency_unknown']]
    assert len(missing) == 2
    assert all(s['step'] == 'analyze' and s['n_calls'] == 6 and
               s['latency_known'] == 5 and s['latency_unknown'] == 1 and
               s['mean_latency_s'] != s['mean_latency_s'] and
               s['p50_known_latency_s'] == s['p95_known_latency_s'] == 1 for s in missing)


def test_reached_html_mutation_rejected(presentation):
    htmls = list(presentation[0])
    assert '<td>6</td>' in htmls[1]
    htmls[1] = htmls[1].replace('<td>6</td>', '<td>4</td>', 1)
    with pytest.raises(AssertionError):
        check_html(htmls)


@pytest.mark.parametrize('field,value', [('correctness_pairs', 6), ('accuracy_delta', 1/6)])
def test_paired_denominator_mutation_rejected(presentation, field, value):
    dicts = copy.deepcopy(presentation[1]['dicts'])
    dicts[0][field] = value
    with pytest.raises(AssertionError):
        check_dicts(dicts)


def test_histogram_artist_mutation_rejected(presentation):
    figures = copy.deepcopy(presentation[1]['figures'])
    figures[0][3]['bars'][0][2] -= 1
    with pytest.raises(AssertionError):
        check_artists(figures)
