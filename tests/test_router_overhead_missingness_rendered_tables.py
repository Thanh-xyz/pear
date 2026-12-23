"""AP686: validate real clean-kernel HTML, not just the helper payload."""
import base64
from copy import deepcopy
from html.parser import HTMLParser
import json
import math
import os
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCHEDULES = ('missing_in_parse', 'missing_in_fallback')


class Table(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        if tag in ('th', 'td'):
            self.cell = ''

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag in ('th', 'td'):
            self.row.append(self.cell.strip())
            self.cell = None
        if tag == 'tr':
            self.rows.append(self.row)


def records(html):
    rows = Table(html).rows
    return [dict(zip(rows[0], r, strict=True)) for r in rows[1:]]


@pytest.fixture(scope='module')
def rendered():
    nb = nbformat.read(ROOT / 'notebooks/router_overhead_missingness_offline.ipynb', 4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    # Probe executes inside the same new kernel, after all notebook cells.
    nb.cells.append(nbformat.v4.new_code_cell('''
from IPython.display import JSON
with offline_guard():
    import socket
    try:
        socket.create_connection(('example.invalid', 443))
    except AssertionError:
        guard_verified = True
    else:
        raise AssertionError('offline guard failed')
display(JSON({'ledger': json.loads(rows.to_json(orient='records')),
              'guard_verified': guard_verified,
              'figure': [{'heights': [p.get_height() for p in ax.patches],
                          'xlabel': ax.get_xlabel(), 'ylabel': ax.get_ylabel(),
                          'ylim': list(ax.get_ylim()),
                          'legend': [t.get_text() for t in ax.get_legend().get_texts()]}
                         for ax in fig.axes]}))
'''))
    NotebookClient(nb, timeout=120, kernel_name='python3',
                   resources={'metadata': {'path': str(ROOT)}}).execute()
    tables = [o['data']['text/html'] for c in nb.cells for o in c.get('outputs', [])
              if 'text/html' in o.get('data', {})]
    probe = next(o['data']['application/json'] for o in nb.cells[-1].outputs
                 if 'application/json' in o.get('data', {}))
    assert len(tables) == 4
    assert probe['guard_verified'] is True
    artifact = os.environ.get('AP686_ARTIFACT_DIR')
    if artifact:
        dest = Path(artifact)
        dest.mkdir(parents=True, exist_ok=True)
        nbformat.write(nb, dest / 'executed.ipynb')
        for name, html in zip(('summary', 'strata', 'ledger', 'filtered'), tables, strict=True):
            (dest / f'{name}.html').write_text(html)
        (dest / 'figure_data.json').write_text(json.dumps(probe, indent=2))
        pngs = [o['data']['image/png'] for c in nb.cells for o in c.get('outputs', [])
                if 'image/png' in o.get('data', {})]
        assert len(pngs) == 1
        (dest / 'figure.png').write_bytes(base64.b64decode(pngs[0]))
    return tables, probe


def number(row, key, expected):
    assert float(row[key]) == pytest.approx(expected)


def validate(tables, probe):
    summary, strata, ledger, filtered = map(records, tables)
    assert len(summary) == 2 and len(strata) == 4 and len(ledger) == 16
    assert {r['schedule'] for r in summary} == set(SCHEDULES)
    # Reconcile displayed ledger with telemetry actually held in the kernel.
    for shown, raw in zip(ledger, probe['ledger'], strict=True):
        for key in shown:
            if raw[key] is None:
                assert shown[key] == 'unknown'
            elif isinstance(raw[key], (int, float)):
                number(shown, key, raw[key])
            else:
                assert shown[key] == raw[key]
    for schedule, subtotal in zip(SCHEDULES, (1.07, .80), strict=True):
        part = [r for r in ledger if r['schedule'] == schedule]
        assert len(part) == 8
        assert {r['id'] for r in part} == {f'{p}{i}' for p in 'SF' for i in range(1, 5)}
        assert {r['id'] for r in part if r['status'] == 'fallback'} == {f'F{i}' for i in range(1, 5)}
        assert all(r['tier'] == ('2' if r['status'] == 'fallback' else '0') for r in part)
        for field in ('cost_usd', 'latency_s'):
            assert sum(r[field] != 'unknown' for r in part) == 6
        known = [float(r['cost_usd']) for r in part if r['cost_usd'] != 'unknown']
        assert math.fsum(known) == pytest.approx(subtotal)
        s = next(r for r in summary if r['schedule'] == schedule)
        for key, expected in {'n_calls': 8, 'n_parse_errors': 4, 'known_cost_calls': 6,
                              'known_latency_calls': 6, 'unknown_cost_calls': 2,
                              'known_cost_coverage_pct': 75,
                              'known_router_cost_usd': subtotal,
                              'known_only_mean_cost_usd': subtotal/6,
                              'mean_router_latency_s': subtotal*10/6}.items():
            number(s, key, expected)
        assert s['total_router_cost_usd'] == 'unknown'
        for status in ('parse_success', 'fallback'):
            group = [r for r in part if r['status'] == status]
            st = next(r for r in strata if r['schedule'] == schedule and r['status'] == status)
            costs = [float(r['cost_usd']) for r in group if r['cost_usd'] != 'unknown']
            lat = [float(r['latency_s']) for r in group if r['latency_s'] != 'unknown']
            for key, expected in {'n_calls': 4, 'known_cost_calls': len(costs),
                                  'known_latency_calls': len(lat), 'known_cost_usd': sum(costs),
                                  'known_only_mean_cost_usd': sum(costs)/len(costs),
                                  'known_only_mean_latency_s': sum(lat)/len(lat),
                                  'coverage_pct': 100*len(costs)/4}.items():
                number(st, key, expected)
    expected = [{k: r[k] for k in ('id', 'cost_usd', 'review_status')} for r in ledger
                if r['schedule'] == SCHEDULES[1] and r['status'] == 'fallback']
    assert filtered == expected
    decisions = [{r['id']: r['tier'] for r in ledger if r['schedule'] == s} for s in SCHEDULES]
    assert decisions[0] == decisions[1]
    assert all(r['review_status'] == 'not_reviewed' for r in ledger)


def test_clean_kernel_html_and_figure(rendered):
    tables, probe = rendered
    validate(tables, probe)
    axes = probe['figure']
    assert len(axes) == 2
    assert axes[0]['heights'] == pytest.approx([50, 100, 100, 50])
    assert axes[1]['heights'] == pytest.approx([1.07/6, .8/6])
    for ax in axes:
        assert ax['xlabel'] and ax['ylabel'] and ax['legend'] and ax['ylim'][0] == 0


@pytest.mark.parametrize('mutation', ['zero_unknown', 'swap_subtotals', 'denominator'])
def test_html_only_mutations_are_rejected(rendered, mutation):
    tables, probe = rendered
    bad = deepcopy(tables)
    if mutation == 'zero_unknown':
        bad[0] = bad[0].replace('unknown', '0')
    elif mutation == 'swap_subtotals':
        bad[0] = bad[0].replace('>1.07<', '>SWAP<').replace('>0.8<', '>1.07<').replace('>SWAP<', '>0.8<')
    else:
        bad[0] = bad[0].replace('>6<', '>8<')
    assert bad != tables
    with pytest.raises(AssertionError):
        validate(bad, probe)  # untouched kernel/helper payload cannot mask HTML corruption
