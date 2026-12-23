"""AP625: independent permutations versus real display HTML and bar artists.

Expected answers never come from run_example(), its table, or production helpers.
"""
import ast
import copy
import hashlib
from html.parser import HTMLParser
from itertools import permutations
import json
import os
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/self_consistency_tie_order_offline.ipynb'
SPECS = (
    ('unique_majority_k3', ('11', '11', '22')),
    ('unique_majority_k4', ('11', '11', '11', '22')),
    ('threshold_tie_k4', ('11', '11', '22', '22')),
    ('below_threshold_k3', ('11', '22', '33')),
)


def oracle():
    rows = {}
    for scenario, votes in SPECS:
        for index, order in enumerate(sorted(set(permutations(votes)))):
            # Count directly and break a maximum-count tie by first appearance.
            counts = {v: order.count(v) for v in order}
            winner = max(counts, key=counts.get)
            local = winner if counts[winner] >= 2 else None
            escalated = local is None
            key = f'{scenario}:{index}'
            rows[key] = dict(row_id=key, scenario=scenario, order=order,
                             local_consensus=local, answer=local or '99',
                             final_tier='flash' if escalated else 'local',
                             calls_count=len(order) * (2 if escalated else 1),
                             tier_transitions=int(escalated), review_status='not_reviewed')
    assert len(rows) == 19
    return rows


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
        elif tag == 'tr' and self.row:
            self.rows.append(self.row)
            self.row = None


def records(html):
    rows = Rows(html).rows
    header = next(r for r in rows if 'row_id' in r or 'distinct_orders' in r)
    start = rows.index(header) + 1
    # Summary has its scenario index name in a separate header row.
    return [dict(zip(header, r)) for r in rows[start:] if len(r) == len(header)
            and r[0] != 'scenario']


def check_summary(html):
    actual = records(html)
    assert len(actual) == 4
    expected = oracle()
    for r, (scenario, _) in zip(actual, SPECS, strict=True):
        assert r[''] == scenario
        group = [v for v in expected.values() if v['scenario'] == scenario]
        calls = [v['calls_count'] for v in group]
        values = dict(distinct_orders=len(group),
                      distinct_answers=len({v['answer'] for v in group}),
                      escalated_orders=sum(v['final_tier'] != 'local' for v in group),
                      tier_transitions_total=sum(v['tier_transitions'] for v in group),
                      calls_count_min=min(calls), calls_count_max=max(calls),
                      calls_count_total=sum(calls))
        assert {k: int(r[k]) for k in values} == values


def check_witness(html, trace_html, keys):
    expected = oracle()
    rows, traces = records(html), records(trace_html)
    assert [r['row_id'] for r in rows] == keys
    assert len(traces) == sum(expected[k]['calls_count'] for k in keys)
    assert set(r['row_id'] for r in traces) == set(keys)
    for row in rows:
        e = expected[row['row_id']]
        for field in ('scenario', 'answer', 'final_tier', 'review_status'):
            assert row[field] == e[field]
        # Pandas displays tuple members without string quotes in HTML.
        # Compare their displayed values, preserving order and multiplicity.
        assert tuple(str(v) for v in ast.literal_eval(row['order'])) == e['order']
        assert row['local_consensus'] == str(e['local_consensus'])
        for field in ('calls_count', 'tier_transitions'):
            assert int(row[field]) == e[field]
        steps = [r for r in traces if r['row_id'] == e['row_id']]
        responses = list(e['order']) + (['99'] * len(e['order']) if e['final_tier'] == 'flash' else [])
        tiers = ['local'] * len(e['order']) + (['flash'] * len(e['order']) if e['final_tier'] == 'flash' else [])
        assert [int(s['call_index']) for s in steps] == list(range(1, len(responses) + 1))
        assert [s['response'] for s in steps] == responses
        assert [s['tier'] for s in steps] == tiers


def check_artists(figures):
    assert len(figures) == 1 and len(figures[0]) == 2
    left, right = figures[0]
    names = [s for s, _ in SPECS]
    assert left['labels'] == [f'{s}\n(n={n})' for s, n in zip(names, (3, 4, 6, 6))]
    assert right['labels'] == names
    assert left['legend'] == ['11', '22', '99']
    assert right['legend'] == ['Minimum', 'Maximum']
    assert left['ylim'] == right['ylim'] == [0, 7]
    assert left['title'] == 'Selected answer by exhaustive vote order'
    assert right['title'] == 'Generation calls per distinct order'
    assert left['ylabel'] == 'Distinct orders (count)'
    assert right['ylabel'] == 'Synthetic calls / order (count)'
    assert len(left['bars']) == 12 and len(right['bars']) == 8
    expected = oracle()
    bottoms = [0] * 4
    for ai, answer in enumerate(('11', '22', '99')):
        for i, scenario in enumerate(names):
            n = sum(v['answer'] == answer and v['scenario'] == scenario for v in expected.values())
            x, y, w, h = left['bars'][ai * 4 + i]
            # Pandas anchors zero-height stacked rectangles at zero; only
            # nonempty segments start at the accumulated stack height.
            baseline = bottoms[i] if n else 0
            assert [x, y, w, h] == pytest.approx([i - .25, baseline, .5, n])
            bottoms[i] += n
    assert bottoms == [3, 4, 6, 6]
    for j in range(2):
        for i, count in enumerate((3, 4, 4, 6)):
            assert right['bars'][j * 4 + i] == pytest.approx([i - .25 + j * .25, 0, .25, count])


GUARD = '''
import socket, builtins, json
def _ap625_block(*args, **kwargs):
    raise AssertionError('AP625 forbids network or live clients')
for _n in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    if hasattr(socket.socket, _n): setattr(socket.socket, _n, _ap625_block)
for _n in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _n, _ap625_block)
_ap625_import = builtins.__import__
def _ap625_offline(name, *args, **kwargs):
    if name == 'src.llm_client' or name.split('.')[0] in {'openai', 'anthropic', 'requests', 'httpx', 'transformers', 'torch', 'huggingface_hub'}:
        _ap625_block()
    return _ap625_import(name, *args, **kwargs)
builtins.__import__ = _ap625_offline
import matplotlib.pyplot as _plt
_ap625_figures = []
_ap625_show = _plt.show
def _ap625_capture(*args, **kwargs):
    for number in _plt.get_fignums():
        _ap625_figures.append([dict(
            title=a.get_title(), ylabel=a.get_ylabel(), ylim=list(a.get_ylim()),
            labels=[t.get_text() for t in a.get_xticklabels()],
            legend=[t.get_text() for t in a.get_legend().get_texts()],
            bars=[[p.get_x(), p.get_y(), p.get_width(), p.get_height()] for p in a.patches])
            for a in _plt.figure(number).axes])
    return _ap625_show(*args, **kwargs)
_plt.show = _ap625_capture
'''


@pytest.fixture(scope='module')
def presentation():
    original = NOTEBOOK.read_bytes()
    nb = nbformat.reads(original.decode(), as_version=4)
    for c in nb.cells:
        if c.cell_type == 'code':
            c.outputs, c.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    # Exercise and display all single-row filters, not just the default tie view.
    nb.cells.append(nbformat.v4.new_code_cell(
        'for _key in ' + repr(list(oracle())) + ':\n'
        '    _w, _t = inspect_orders(_key.rsplit(":", 1)[0], _key)\n'
        '    display(_w)\n    display(_t)\n'
        "print('AP625_ARTISTS=' + json.dumps(_ap625_figures, default=float))"))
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
    figures = json.loads(text.split('AP625_ARTISTS=', 1)[1])
    assert len(htmls) == 42
    target = os.environ.get('AP625_ARTIFACT_DIR')
    if target:
        directory = Path(target)
        directory.mkdir(parents=True, exist_ok=True)
        nbformat.write(nb, directory / 'executed.ipynb')
        (directory / 'presentation.json').write_text(json.dumps(dict(
            source_sha256=hashlib.sha256(original).hexdigest(), html=htmls, figures=figures), indent=2))
    return htmls, figures


def test_displayed_summary_and_all_witness_trace_joins(presentation):
    htmls, _ = presentation
    check_summary(htmls[1])
    check_witness(htmls[2], htmls[3], [k for k in oracle() if k.startswith('threshold_tie_k4:')])
    for i, key in enumerate(oracle()):
        check_witness(htmls[4 + i * 2], htmls[5 + i * 2], [key])


def test_display_time_stacked_answers_and_generation_calls(presentation):
    check_artists(presentation[1])


@pytest.mark.parametrize('old,new', [('>11<', '>88<'), ('>local<', '>pro<'),
                                       ('>4<', '>9<'), ('threshold_tie_k4:0', 'threshold_tie_k4:5')])
def test_witness_mutations_rejected(presentation, old, new):
    htmls, _ = presentation
    assert old in htmls[2]
    mutated = htmls[2].replace(old, new, 1)
    with pytest.raises(AssertionError):
        check_witness(mutated, htmls[3], [k for k in oracle() if k.startswith('threshold_tie_k4:')])


def test_trace_join_mutation_rejected(presentation):
    htmls, _ = presentation
    with pytest.raises(AssertionError):
        check_witness(htmls[2], htmls[3].replace('threshold_tie_k4:0', 'threshold_tie_k4:5', 1),
                      [k for k in oracle() if k.startswith('threshold_tie_k4:')])


@pytest.mark.parametrize('panel', [0, 1])
def test_bar_mutation_rejected(presentation, panel):
    figures = copy.deepcopy(presentation[1])
    figures[0][panel]['bars'][0][3] += 1
    with pytest.raises(AssertionError):
        check_artists(figures)
