"""AP627: displayed-output contract; oracle is independently declared in cents."""
from copy import deepcopy
from decimal import Decimal
from html.parser import HTMLParser
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/chain_unknown_usage_accounting_offline.ipynb'
UNKNOWN = '<NA>'


def declarations():
    """No production traces, fixture generator or accounting helper as oracle."""
    specs = [(c, m, None) for c in ('C0', 'C1', 'C2') for m in ('full', 'zero')]
    specs += [(c, m, None) for c in ('C0', 'C1') for m in
              ('cost_missing', 'usage_missing', 'prior_provider_unknown')]
    specs += [('C2', m, s) for s in ('analyze', 'solve', 'verify')
              for m in ('cost_missing', 'usage_missing')]
    specs += [('C2', m, 'solve') for m in ('retry_full', 'retry_first_cost_missing',
              'retry_first_usage_missing', 'prior_provider_unknown')]
    trace, ledger, summary = [], [], []
    for config, mode, affected_step in specs:
        case = f'{config}/{mode}' + (f'/{affected_step}' if affected_step else '')
        schedule = ([("solve_zero_shot" if config == 'C0' else 'solve_cot', 1)]
                    if config != 'C2' else [('analyze', 1), ('solve', 1), ('verify', 1)])
        if affected_step == 'solve' and (mode.startswith('retry') or mode == 'prior_provider_unknown'):
            schedule += [('solve', 2), ('verify', 2)]
        costs, tokens, declared = [], [], []
        for i, (step, attempt) in enumerate(schedule):
            cents = 0 if mode == 'zero' else i + 1
            affected = mode not in ('full', 'zero', 'retry_full') and attempt == 1 and step == (affected_step or schedule[0][0])
            missing_usage = affected and 'usage_missing' in mode
            missing_cost = affected and ('cost_missing' in mode or missing_usage)
            hidden = affected and mode == 'prior_provider_unknown'
            base = dict(case=case, config=config, step=step, attempt=str(attempt))
            if hidden:
                ledger.append(dict(base, provider_attempt='prior_hidden', declared_cost_cents=UNKNOWN))
                declared.append(None)
            ledger.append(dict(base, provider_attempt='current', declared_cost_cents=UNKNOWN if missing_cost else str(cents)))
            declared.append(None if missing_cost else cents)
            cost = None if missing_cost or hidden else cents
            token = [None, None, None] if missing_usage else [7, 3, 0]
            costs.append(cost)
            tokens.append(token)
            trace.append(dict(base, tier='pro', input_tokens=value(token[0]),
                              output_tokens=value(token[1]), thinking_tokens=value(token[2]),
                              cost_usd=money(cost), cost_state='unknown' if cost is None else 'known',
                              usage_state='unknown' if missing_usage else 'known',
                              basis='synthetic/declared', review_status='not_reviewed'))
        known = [c for c in costs if c is not None]
        total = None if None in declared else sum(declared)
        summary.append(dict(case=case, config=config, calls=str(len(schedule)),
                            verify_loops=str(0 if config != 'C2' else 2 if len(schedule) == 5 else 1),
                            known_cost_calls=str(len(known)), unknown_cost_calls=str(len(costs)-len(known)),
                            trace_known_subtotal_usd=money(sum(known) if known else None),
                            total_usd=money(total), total_state='unknown' if total is None else 'known',
                            **{key: value(None if any(t[j] is None for t in tokens) else sum(t[j] for t in tokens))
                               for j, key in enumerate(('input_tokens', 'output_tokens', 'thinking_tokens'))},
                            basis='synthetic/declared', review_status='not_reviewed'))
    return summary, trace, ledger


def value(v):
    return UNKNOWN if v is None else str(v)


def money(cents):
    return UNKNOWN if cents is None else str(Decimal(cents) / Decimal(100))


class Rows(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.rows, self.row, self.cell = [], None, None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        if tag in ('th', 'td'):
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('th', 'td') and self.cell is not None:
            self.row.append(''.join(self.cell).strip())
            self.cell = None
        if tag == 'tr':
            self.rows.append(self.row)


def records(html):
    rows = Rows(html).rows
    assert rows and all(len(r) == len(rows[0]) for r in rows)
    return [dict(zip(rows[0][1:], r[1:])) for r in rows[1:]]


def compare(actual, expected):
    assert len(actual) == len(expected)
    for got, want in zip(actual, expected):
        assert got.keys() == want.keys()
        for key, v in want.items():
            if key.endswith('_usd') and v != UNKNOWN:
                assert got[key] != UNKNOWN
                assert Decimal(got[key]) == Decimal(v), (key, got, want)
            else:
                assert got[key] == v, (key, got, want)


def check_tables(htmls, full=False):
    assert len(htmls) == (5 if full else 4)
    provenance = records(htmls[0])
    assert len(provenance) == 3 and all(set(r) == {'source_sha256'} for r in provenance)
    summary, trace, ledger = declarations()
    assert (len(summary), len(trace), len(ledger)) == (22, 54, 57)
    assert sum(r['total_state'] == 'known' for r in summary) == 7
    assert sum(r['total_usd'] != UNKNOWN and Decimal(r['total_usd']) == 0 for r in summary) == 3
    compare(records(htmls[1]), summary)
    compare(records(htmls[2]), trace)
    compare(records(htmls[3]), [r for r in ledger if r['case'] == 'C2/prior_provider_unknown/solve'])
    if full:
        compare(records(htmls[4]), ledger)


GUARD = '''
import socket, json
def _blocked(*a, **k): raise AssertionError('AP627 offline: network forbidden')
for _n in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    if hasattr(socket.socket, _n): setattr(socket.socket, _n, _blocked)
for _n in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _n, _blocked)
import IPython.display as _display_module
_display_original = _display_module.display
_figures = []
def _capture(*objects, **kw):
    for obj in objects:
        if hasattr(obj, 'axes') and hasattr(obj, 'savefig'):
            _figures.append([dict(xlabel=ax.get_xlabel(), title=ax.get_title(),
                labels=[t.get_text() for t in ax.get_yticklabels()],
                legend=[t.get_text() for t in ax.get_legend().get_texts()],
                lines=[dict(x=list(l.get_xdata()), y=list(l.get_ydata()), marker=l.get_marker()) for l in ax.lines],
                texts=[[t.get_position()[1], t.get_text()] for t in ax.texts],
                bars=[[p.get_y()+p.get_height()/2, p.get_x(), p.get_width()] for p in ax.patches]) for ax in obj.axes])
    return _display_original(*objects, **kw)
_display_module.display = _capture
'''


@pytest.fixture(scope='module')
def rendered(tmp_path_factory):
    work = tmp_path_factory.mktemp('ap627')
    for name in ('src', 'notebooks', 'tests'):
        (work / name).symlink_to(ROOT / name, target_is_directory=True)
    original = NOTEBOOK.read_bytes()
    nb = nbformat.reads(original.decode(), as_version=4)
    nb.nbformat_minor = max(nb.nbformat_minor, 5)
    for c in nb.cells:
        if c.cell_type == 'code':
            c.outputs, c.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell("display(ledger)\nprint('AP627=' + json.dumps(_figures, default=float))"))
    try:
        NotebookClient(nb, timeout=120, kernel_name='python3', resources={'metadata': {'path': str(work)}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == original
    nbformat.write(nb, work / 'executed.ipynb')
    outputs = [o for c in nb.cells if c.cell_type == 'code' for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert all(c.execution_count is not None for c in nb.cells if c.cell_type == 'code')
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    text = ''.join(o.get('text', '') for o in nb.cells[-1].outputs)
    return [o.data['text/html'] for o in outputs if 'text/html' in o.get('data', {})], json.loads(text.split('AP627=', 1)[1])


def check_artists(figures):
    assert len(figures) == 1 and len(figures[0]) == 2
    money_ax, calls_ax = figures[0]
    summary, _, _ = declarations()
    assert 'USD per fixture' in money_ax['xlabel']
    assert 'Chain calls per fixture' in calls_ax['xlabel']
    assert money_ax['labels'] == [r['case'] for r in summary]
    assert money_ax['title'] == 'Trace known subtotal is not a total'
    assert money_ax['legend'] == ['Trace known subtotal (if any)', 'Complete total only']
    known = [(i, r) for i, r in enumerate(summary) if r['total_state'] == 'known']
    assert len(money_ax['lines']) == len(known) == 7
    for line, (i, row) in zip(money_ax['lines'], known):
        assert line['y'] == [i] and line['marker'] == 'D'
        assert line['x'] == pytest.approx([float(row['total_usd'])], abs=1e-14, rel=0)
    assert money_ax['texts'] == [[i, 'total unknown'] for i, r in enumerate(summary) if r['total_state'] == 'unknown']
    bars = [[i, 0, float(r['trace_known_subtotal_usd'])] for i, r in enumerate(summary) if r['trace_known_subtotal_usd'] != UNKNOWN]
    assert len(money_ax['bars']) == len(bars)
    for actual, expected in zip(money_ax['bars'], bars):
        assert actual == pytest.approx(expected, abs=1e-14, rel=0)
    assert not calls_ax['lines']
    assert calls_ax['texts'] == [[i, f"{r['known_cost_calls']}/{r['calls']}"] for i, r in enumerate(summary)]
    assert calls_ax['bars'] == [b for i, r in enumerate(summary) for b in
                              ([i, 0, int(r['known_cost_calls'])],
                               [i, int(r['known_cost_calls']), int(r['unknown_cost_calls'])])]


def test_saved_html():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    check_tables([o.data['text/html'] for c in nb.cells for o in c.get('outputs', []) if 'text/html' in o.get('data', {})])


def test_clean_kernel_html_and_full_ledger(rendered):
    check_tables(rendered[0], full=True)


def test_notebook_display_time_artists(rendered):
    check_artists(rendered[1])


@pytest.mark.parametrize('mutation', ['unknown_zero', 'subtotal_total', 'drop_first_retry'])
def test_html_negative_controls(rendered, mutation):
    check_tables(rendered[0], full=True)
    htmls = list(rendered[0])
    if mutation == 'unknown_zero':
        old, new = '<td>&lt;NA&gt;</td>', '<td>0.0</td>'
        assert old in htmls[1]
        htmls[1] = htmls[1].replace(old, new, 1)
    elif mutation == 'subtotal_total':
        old, new = '<td>0.04</td>\n      <td>&lt;NA&gt;</td>', '<td>0.04</td>\n      <td>0.04</td>'
        assert old in htmls[1]
        htmls[1] = htmls[1].replace(old, new, 1)
    else:
        # Remove a required hidden first transport attempt, not a chain round.
        start = htmls[4].rfind('<tr>', 0, htmls[4].index('<td>prior_hidden</td>'))
        end = htmls[4].index('</tr>', start) + len('</tr>')
        htmls[4] = htmls[4][:start] + htmls[4][end:]
    with pytest.raises(AssertionError):
        check_tables(htmls, full=True)


@pytest.mark.parametrize('mutation', ['unknown_zero', 'subtotal_total', 'drop_first_retry'])
def test_artist_negative_controls(rendered, mutation):
    check_artists(rendered[1])
    figures = deepcopy(rendered[1])
    money_ax, calls_ax = figures[0]
    if mutation == 'unknown_zero':
        money_ax['lines'].append(dict(x=[0], y=[6], marker='D'))
    elif mutation == 'subtotal_total':
        money_ax['lines'].append(dict(x=[.04], y=[12], marker='D'))
    else:
        calls_ax['bars'][-2][2] -= 1
    with pytest.raises(AssertionError):
        check_artists(figures)
