"""AP630: independent response schedule -> rendered HTML/PNG artist contract."""
from collections import Counter
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/cascade_cross_tier_dependence_offline.ipynb'
REGIMES = ('complementary', 'overlapping')


def oracle():
    """Hand-declared potential tapes; dispatch by a separate two-vote rule.

    Never reads the harness, fixture, presentation helper, or inspected tables.
    Counterfactual tapes contribute to potential correctness only.
    """
    good, bad, split = ('42', '42', '99'), ('99', '99', '42'), ('42', '11', '12')
    flash = {
        'complementary': [bad, bad, ('11', '12', '42'), ('11', '12', '42')] + [good] * 4,
        'overlapping': [good] * 4 + [bad] * 2 + [('11', '12', '42')] * 2,
    }
    def consensus(tape):
        return next((a for a in tape if tape.count(a) >= 2), None)
    result = {}
    for regime in REGIMES:
        calls, items, escalated = [], [], []
        for i in range(8):
            ident = f'q{i:02d}'
            tapes = [('local', good if i < 2 else bad if i < 4 else split),
                     ('flash', flash[regime][i]), ('pro', good)]
            for tier, tape in tapes:
                cost, seconds = {'local': (.001, 1.), 'flash': (.01, 2.), 'pro': (.1, 4.)}[tier]
                calls.extend(dict(regime=regime, id=ident, tier=tier, vote=str(j),
                                  response=a, cost_usd=cost, latency_s=seconds)
                             for j, a in enumerate(tape))
                if tier == 'flash':
                    escalated.append(consensus(tape) == '42')
                answer = consensus(tape)
                if answer is not None:
                    break
            items.append(dict(regime=regime, id=ident, gold='42', answer=answer,
                              final_tier=tier, correct=str(answer == '42'),
                              flash_dispatched=str(i >= 4),
                              pro_dispatched=str(tier == 'pro'), review_status='not_reviewed'))
        rate = lambda n, d: f'{n}/{d} = {n/d:.1%}' if d else 'unknown (0/0)'
        pro = [r for r in items if r['final_tier'] == 'pro']
        correct = sum(r['correct'] == 'True' for r in items)
        result[regime] = dict(calls=calls, items=items,
            flash_potential=rate(sum(consensus(t) == '42' for t in flash[regime]), 8),
            flash_given_escalated=rate(sum(escalated), len(escalated)),
            pro_given_escalated=rate(sum(r['correct'] == 'True' for r in pro), len(pro)),
            final_correct=rate(correct, 8), calls_count=len(calls),
            cost_usd=sum(c['cost_usd'] for c in calls),
            latency_s=sum(c['latency_s'] for c in calls),
            heights=[sum(escalated)/len(escalated), correct/8,
                     sum(c['cost_usd'] for c in calls), sum(c['latency_s'] for c in calls)])
    # Lock the oracle itself against accidental edits, independently of the SUT.
    assert [result[r]['calls_count'] for r in REGIMES] == [36, 42]
    assert [[Counter(c['tier'] for c in result[r]['calls'])[t] for t in ('local', 'flash', 'pro')]
            for r in REGIMES] == [[24, 12, 0], [24, 12, 6]]
    assert result['complementary']['heights'] == pytest.approx([1., .75, .144, 48.])
    assert result['overlapping']['heights'] == pytest.approx([0., .5, .744, 72.])
    return result


class HTMLRows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.cell = [], None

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


def outputs(nb):
    return [o for c in nb.cells if c.cell_type == 'code' for o in c.outputs]


def table(htmls, column):
    matches = []
    for html in htmls:
        p = HTMLRows()
        p.feed(html)
        if column in p.rows[0]:
            matches.append(p.rows)
    assert len(matches) == 1, column
    return matches[0]


def check_html(htmls, expected):
    summary = table(htmls, 'flash_given_escalated')
    records = [dict(zip(summary[0][1:], row[1:])) for row in summary[1:]]
    assert [r['regime'] for r in records] == list(REGIMES)
    for record in records:
        ref = expected[record['regime']]
        for key in ('flash_potential', 'flash_given_escalated', 'pro_given_escalated', 'final_correct'):
            assert record[key] == ref[key], key
        for key in ('calls_count', 'cost_usd', 'latency_s'):
            assert float(record[key]) == pytest.approx(ref[key]), key
    counts = table(htmls, 'observed calls by tier (calls)')
    assert counts[0][1:] == ['local', 'flash', 'pro']
    assert len(counts[2:]) == 2
    for row, regime in zip(counts[2:], REGIMES):
        assert row[0] == regime
        tally = Counter(c['tier'] for c in expected[regime]['calls'])
        assert list(map(int, row[1:])) == [tally[t] for t in ('local', 'flash', 'pro')]
    marginal = table(htmls, 'potential_correct')
    flash = [dict(zip(marginal[0][1:], r[1:])) for r in marginal[1:] if r[2] == 'flash']
    assert [r['regime'] for r in flash] == list(REGIMES)
    assert [r['potential_correct'] for r in flash] == ['4/8 = 50.0%'] * 2
    selected = table(htmls, 'review_status')
    actual_items = [dict(zip(selected[0][1:], r[1:])) for r in selected[1:]]
    assert actual_items == [expected[r]['items'][4] for r in REGIMES]
    ledger = table(htmls, 'response')
    actual_calls = [dict(zip(ledger[0][1:], r[1:])) for r in ledger[1:]]
    wanted = [c for r in REGIMES for c in expected[r]['calls'] if c['id'] == 'q04']
    assert len(actual_calls) == len(wanted) == 12
    for got, want in zip(actual_calls, wanted):
        for key, value in want.items():
            assert (float(got[key]) == pytest.approx(value) if isinstance(value, float)
                    else got[key] == value), key


PROBE = '''
import socket, sys, types
def denied(*a, **kw):
    raise AssertionError('AP630: live network/client forbidden')
socket.socket.connect = denied
socket.socket.connect_ex = denied
socket.create_connection = denied
socket.getaddrinfo = denied
poison = types.ModuleType('src.llm_client')
poison.__getattr__ = denied
sys.modules['src.llm_client'] = poison
from matplotlib.backend_bases import FigureCanvasBase
from IPython.display import display as capture_display
original_print = FigureCanvasBase.print_figure
def capture(self, *a, **kw):
    result = original_print(self, *a, **kw)
    if kw.get('format') == 'png':
        capture_display({'application/json': {'AP630': [dict(
            heights=[float(p.get_height()) for p in ax.patches],
            labels=[t.get_text() for t in ax.texts],
            ticks=[t.get_text() for t in ax.get_xticklabels()],
            xlabel=ax.get_xlabel(), ylabel=ax.get_ylabel(),
            legend=[t.get_text() for t in ax.get_legend().texts],
            bottom=float(ax.get_ylim()[0])) for ax in self.figure.axes]}}, raw=True)
    return result
FigureCanvasBase.print_figure = capture
'''


@pytest.fixture(scope='module')
def rendered(tmp_path_factory):
    before = NOTEBOOK.read_bytes()
    saved = nbformat.reads(before.decode(), as_version=4)
    fresh = deepcopy(saved)
    for cell in fresh.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    # Only an in-memory copy is edited; kernel artifacts live under pytest tmp.
    fresh.cells[1].source = fresh.cells[1].source.replace(
        "Path.cwd() if (Path.cwd() / 'examples').is_dir() else Path.cwd().parent", repr(str(ROOT)))
    fresh.cells.insert(0, nbformat.v4.new_code_cell(PROBE))
    try:
        fresh = NotebookClient(fresh, timeout=120, kernel_name='python3',
            resources={'metadata': {'path': str(tmp_path_factory.mktemp('ap630'))}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == before
    assert not any(o.output_type == 'error' for o in outputs(fresh))
    return saved, fresh


@pytest.mark.parametrize('version', [0, 1], ids=['saved', 'fresh-kernel'])
def test_rendered_html(rendered, version):
    check_html([o.data['text/html'] for o in outputs(rendered[version])
                if 'text/html' in o.get('data', {})], oracle())


def test_png_boundary_artists(rendered):
    out = outputs(rendered[1])
    pngs = [o for o in out if 'image/png' in o.get('data', {})]
    captures = [o.data['application/json']['AP630'] for o in out
                if 'AP630' in o.get('data', {}).get('application/json', {})]
    assert len(pngs) == len(captures) == 1
    assert len(captures[0]) == 4
    expected = oracle()
    labels = [['4/4 = 100.0%', '0/4 = 0.0%'], ['6/8 = 75.0%', '4/8 = 50.0%'],
              ['0.144', '0.744'], ['48.000', '72.000']]
    ylabels = ['Flash correct / escalated IDs (fraction; n=4 each)',
               'Final correct / all IDs (fraction; n=8 each)',
               'Synthetic total cost (USD / regime)',
               'Synthetic cumulative serial latency (s / regime)']
    for i, ax in enumerate(captures[0]):
        assert ax['heights'] == pytest.approx([expected[r]['heights'][i] for r in REGIMES])
        assert ax['labels'] == labels[i]
        assert ax['ticks'] == list(REGIMES)
        assert ax['xlabel'] == 'Synthetic regime'
        assert ax['ylabel'] == ylabels[i] and ax['legend'] == [ylabels[i]]
        assert ax['bottom'] == 0


@pytest.mark.parametrize('mutation', ['denominator', 'unknown', 'undispatched'])
@pytest.mark.parametrize('version', [0, 1], ids=['saved', 'fresh-kernel'])
def test_negative_controls(rendered, version, mutation):
    htmls = [o.data['text/html'] for o in outputs(rendered[version])
             if 'text/html' in o.get('data', {})]
    if mutation == 'denominator':
        htmls = [h.replace('4/4 = 100.0%', '4/8 = 50.0%').replace('0/4 = 0.0%', '0/8 = 0.0%') for h in htmls]
    elif mutation == 'unknown':
        htmls = [h.replace('unknown (0/0)', '0/0 = 0.0%') for h in htmls]
    else:
        # Fabricate an undispatched q04 Pro call in the selected HTML ledger.
        htmls = [h.replace('</tbody>', '<tr><th>999</th><td>complementary</td><td>q04</td><td>pro</td><td>0</td><td>42</td><td>0.100</td><td>4.0</td></tr></tbody>')
                 if '<th>response</th>' in h else h for h in htmls]
    with pytest.raises(AssertionError):
        check_html(htmls, oracle())
