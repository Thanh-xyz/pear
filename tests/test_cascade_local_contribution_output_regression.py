"""AP629: independent schedule oracle versus rendered HTML and real artists.

No expected values are obtained from run_example, totals, delta_table or plots.
"""
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
import ast

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/cascade_local_contribution_offline.ipynb'
CONFIGS = ('three_tier', 'two_tier')
TIERS = ('local', 'flash', 'pro')
# Address-locked votes, gold, and visited tiers, manually transcribed from the
# fixed experimental contract, not inferred from runtime consensus.
SCHEDULE = {
    'local_correct': ('4', ('4', '4', '5'), ('4', '4', '6'), ('4', '4', '4'), ('local',)),
    'local_wrong': ('6', ('7', '7', '6'), ('6', '6', '7'), ('6', '6', '6'), ('local',)),
    'local_disagrees_flash': ('8', ('1', '2', '3'), ('8', '8', '9'), ('8', '8', '8'), ('local', 'flash')),
    'local_disagrees_pro': ('10', ('1', '2', '3'), ('4', '5', '6'), ('10', '10', '11'), TIERS),
    'unknown_telemetry': ('12', ('1', '2', '3'), ('12', '12', '13'), ('12', '12', '12'), ('local', 'flash')),
}


def oracle():
    ledger, rows, pairs, summaries = [], [], [], []

    def aggregate(calls):
        result = {'calls_count': len(calls), 'calls_by_tier': {
            t: sum(c['tier'] == t for c in calls) for t in TIERS}}
        for field, known, missing in (
            ('cost_usd', 'known_cost_usd', 'unknown_cost_count'),
            ('latency_s', 'known_latency_s', 'unknown_latency_count'),
        ):
            values = [c[field] for c in calls]
            result[missing] = values.count(None)
            result[known] = sum(v for v in values if v is not None)
            result[field] = None if result[missing] else result[known]
        return result

    for ident, (gold, local, flash, pro, visited) in SCHEDULE.items():
        arms = {}
        for config in CONFIGS:
            tiers = visited if config == 'three_tier' else (
                ('flash', 'pro') if ident == 'local_disagrees_pro' else ('flash',))
            calls = []
            for tier in tiers:
                for vote, response in enumerate(dict(local=local, flash=flash, pro=pro)[tier]):
                    cost, latency = dict(local=(.001, 1.), flash=(.01, 2.), pro=(.1, 4.))[tier]
                    if ident == 'unknown_telemetry' and (tier, vote) in {('local', 0), ('flash', 1)}:
                        cost = latency = None
                    calls.append(dict(id=ident, config=config, tier=tier, vote=vote,
                                      response=response, cost_usd=cost, latency_s=latency))
            ledger.extend(calls)
            # Final answers declared explicitly: wrong local consensus stays wrong.
            answer = '7' if (ident, config) == ('local_wrong', 'three_tier') else gold
            arms[config] = dict(id=ident, config=config, final_tier=tiers[-1],
                                answer=answer, synthetic_gold=gold, correct=answer == gold,
                                **aggregate(calls))
            rows.append(arms[config])
        a, b = (arms[c] for c in CONFIGS)
        pair = {'id': ident}
        for field in ('final_tier', 'correct', 'calls_by_tier', 'calls_count', 'cost_usd', 'latency_s'):
            pair['three_tier_' + field], pair['two_tier_' + field] = a[field], b[field]
            if field in ('calls_count', 'cost_usd', 'latency_s'):
                pair['delta_two_minus_three_' + field] = (
                    None if a[field] is None or b[field] is None else b[field] - a[field])
        pairs.append(pair)
    for config in CONFIGS:
        summaries.append(dict(config=config, scenarios_count=5,
                              **aggregate([c for c in ledger if c['config'] == config])))
    deltas = [dict(id=p['id'], **{
        'delta_two_minus_three_' + f: p['delta_two_minus_three_' + f]
        for f in ('cost_usd', 'latency_s')},
        delta_two_minus_three_correctness=int(p['two_tier_correct']) - int(p['three_tier_correct']))
        for p in pairs]
    return dict(ledger=ledger, rows=rows, pairs=pairs, summaries=summaries, deltas=deltas)


class TableParser(HTMLParser):
    """Read actual pandas HTML cells, preserving literal None and string IDs."""
    def __init__(self):
        super().__init__()
        self.lines, self.row, self.parts = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        if tag in ('th', 'td'):
            self.parts = []

    def handle_data(self, data):
        if self.parts is not None:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag in ('th', 'td') and self.parts is not None:
            self.row.append(''.join(self.parts).strip())
            self.parts = None
        if tag == 'tr':
            self.lines.append(self.row)
            self.row = None


def html_tables(cell):
    result = []
    for output in cell.get('outputs', []):
        html = output.get('data', {}).get('text/html')
        if html:
            parser = TableParser()
            parser.feed(html)
            header, *body = parser.lines
            assert len(header) == len(set(header)), 'duplicate HTML columns'
            assert all(len(r) == len(header) for r in body), 'truncated HTML'
            result.append([dict(zip(header[1:], r[1:])) for r in body])
    return result


def assert_table(actual, expected, keys):
    def keyed(records):
        indexed = {tuple(str(r[k]) for k in keys): r for r in records}
        assert len(indexed) == len(records), 'duplicate display key'
        return indexed
    a, e = keyed(actual), keyed(expected)
    assert a.keys() == e.keys(), 'missing/extra display key'
    for key, row in e.items():
        for field, value in row.items():
            observed = a[key][field]
            if value is None:
                assert observed in ('None', 'unknown', 'NaN', 'nan'), (key, field, observed)
            elif isinstance(value, bool):
                assert observed == str(value), (key, field)
            elif isinstance(value, (int, float)):
                assert float(observed) == pytest.approx(value), (key, field)
            elif isinstance(value, dict):
                assert ast.literal_eval(observed) == value, (key, field)
            else:
                assert observed == str(value), (key, field)


def count_rows(calls, configs=CONFIGS):
    counts = Counter((c['config'], c['tier'], c['vote']) for c in calls)
    return [dict(config=c, tier=t, vote=v, calls_count=counts[c, t, v])
            for c in configs for t in TIERS for v in range(3)]


def check_outputs(nb):
    expected = oracle()
    cell = next(c for c in nb.cells if c.source.startswith('payload = run_example'))
    tables = html_tables(cell)
    assert len(tables) == 4
    assert_table(tables[1], expected['rows'], ('id', 'config'))
    assert_table(tables[2], expected['pairs'], ('id',))
    reconciled = [dict(id=r['id'], config=r['config'], calls_count=r['calls_count'],
                       ledger_matches_trace=True, ledger_matches_row=True) for r in expected['rows']]
    assert_table(tables[3], reconciled, ('id', 'config'))
    cell = next(c for c in nb.cells if c.source.startswith('counts = tier_vote_counts'))
    summary, counts, deltas = html_tables(cell)
    assert_table(summary, expected['summaries'], ('config',))
    assert_table(counts, count_rows(expected['ledger']), ('config', 'tier', 'vote'))
    assert_table(deltas, expected['deltas'], ('id',))
    cell = next(c for c in nb.cells if c.source.startswith("selected_id = 'local_wrong'"))
    sample, ledger, reconciliation, counts, deltas = html_tables(cell)
    selected = [r for r in expected['rows'] if r['id'] == 'local_wrong']
    assert_table(sample, [dict(r, review_status='not_reviewed') for r in selected], ('id', 'config'))
    calls = [r for r in expected['ledger'] if r['id'] == 'local_wrong']
    assert_table(ledger, calls, ('id', 'config', 'tier', 'vote'))
    assert_table(reconciliation, [r for r in reconciled if r['id'] == 'local_wrong'], ('id', 'config'))
    assert_table(counts, count_rows(calls), ('config', 'tier', 'vote'))
    assert_table(deltas, [r for r in expected['deltas'] if r['id'] == 'local_wrong'], ('id',))


def check_artists(axes, expected):
    """Read notebook axes themselves; never draw an oracle figure."""
    assert len(axes) == 3
    for ax, field in zip(axes, ('cost_usd', 'latency_s', 'correctness')):
        labels = [t.get_text() for t in ax.get_xticklabels()]
        assert set(labels) == {r['id'] for r in expected}
        ticks = dict(zip(labels, ax.get_xticks()))
        values = {r['id']: r['delta_two_minus_three_' + field] for r in expected}
        observed = {}
        for patch in ax.patches:
            center = patch.get_x() + patch.get_width() / 2
            ident = min(ticks, key=lambda k: abs(ticks[k] - center))
            assert abs(ticks[ident] - center) < .01
            assert ident not in observed
            observed[ident] = patch.get_height()
        assert observed.keys() == {k for k, v in values.items() if v is not None}
        for ident, height in observed.items():
            assert height == pytest.approx(values[ident])
        unknowns = [t for t in ax.texts if t.get_text() == 'unknown']
        assert len(unknowns) == sum(v is None for v in values.values())
        for text in unknowns:
            ident = min(ticks, key=lambda k: abs(ticks[k] - text.get_position()[0]))
            assert values[ident] is None
        assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()


def test_saved_html_matches_independent_oracle():
    expected = oracle()
    assert len(expected['ledger']) == 45
    assert [r['calls_count'] for r in expected['summaries']] == [27, 18]
    assert [sum(r['correct'] for r in expected['rows'] if r['config'] == c) for c in CONFIGS] == [4, 5]
    check_outputs(nbformat.read(NOTEBOOK, 4))


@pytest.mark.parametrize('mutation', ['sign', 'paired_branch', 'unknown_zero'])
def test_html_negative_controls(mutation):
    nb = nbformat.read(NOTEBOOK, 4)
    if mutation == 'sign':
        cell = next(c for c in nb.cells if c.source.startswith('counts = tier_vote_counts'))
        output = [o for o in cell.outputs if 'text/html' in o.get('data', {})][-1]
        output.data['text/html'] = output.data['text/html'].replace('<td>0.027</td>', '<td>-0.027</td>', 1)
    elif mutation == 'unknown_zero':
        cell = next(c for c in nb.cells if c.source.startswith('counts = tier_vote_counts'))
        output = [o for o in cell.outputs if 'text/html' in o.get('data', {})][0]
        output.data['text/html'] = output.data['text/html'].replace('<td>None</td>', '<td>0</td>', 1)
    else:
        cell = next(c for c in nb.cells if c.source.startswith("selected_id = 'local_wrong'"))
        output = next(o for o in cell.outputs if 'text/html' in o.get('data', {}))
        import re
        output.data['text/html'], changes = re.subn(
            r'<tr>\s*<th>\d+</th>\s*<td>local_wrong</td>\s*<td>two_tier</td>.*?</tr>',
            '', output.data['text/html'], count=1, flags=re.S)
        assert changes == 1
    with pytest.raises(AssertionError):
        check_outputs(nb)


def test_clean_kernel_rendered_tables_and_actual_artists(tmp_path):
    nb = nbformat.read(NOTEBOOK, 4)
    for c in nb.cells:
        if c.cell_type == 'code':
            c.outputs, c.execution_count = [], None
    guard = '''
import socket, sys, types
def forbidden(*a, **kw):
    raise AssertionError('AP629 offline: network/client forbidden')
socket.socket.connect = forbidden
socket.socket.connect_ex = forbidden
socket.create_connection = forbidden
socket.getaddrinfo = forbidden
poison = types.ModuleType('src.llm_client')
poison.__getattr__ = forbidden
sys.modules['src.llm_client'] = poison
'''
    nb.cells.insert(0, nbformat.v4.new_code_cell(guard))
    selector = next(c.source for c in nb.cells if c.source.startswith("selected_id = 'local_wrong'"))
    audit = f'''
import runpy
audit = runpy.run_path({str(Path(__file__).resolve())!r})
oracle = audit['oracle']()
audit['check_artists'](axes, oracle['deltas'])
audit['check_artists'](selected_axes, [r for r in oracle['deltas'] if r['id'] == 'local_wrong'])
# Mutate a real artist, prove rejection, restore even on assertion failure.
bar = selected_axes[0].patches[0]
height = bar.get_height()
bar.set_height(-height)
try:
    with audit['pytest'].raises(AssertionError):
        audit['check_artists'](selected_axes, [r for r in oracle['deltas'] if r['id'] == 'local_wrong'])
finally:
    bar.set_height(height)
display(ledger)
'''
    nb.cells.append(nbformat.v4.new_code_cell(audit))
    # Exercise actual selector code with a one-arm display, while the comparison
    # must still contain the independent two-arm +1 correctness delta.
    nb.cells.append(nbformat.v4.new_code_cell(selector.replace(
        "selected_config = 'all'", "selected_config = 'three_tier'")))
    nb.cells.append(nbformat.v4.new_code_cell('''
audit['check_artists'](selected_axes, [r for r in oracle['deltas'] if r['id'] == 'local_wrong'])
display(selected_pairs)
'''))
    executed = NotebookClient(nb, timeout=120, kernel_name='python3',
                              resources={'metadata': {'path': str(ROOT)}}).execute()
    nbformat.write(executed, tmp_path / 'executed.ipynb')
    check_outputs(executed)
    assert_table(html_tables(executed.cells[-3])[0], oracle()['ledger'], ('id', 'config', 'tier', 'vote'))
    sample, ledger, reconciliation, counts, deltas = html_tables(executed.cells[-2])
    expected = oracle()
    assert_table(sample, [dict(r, review_status='not_reviewed') for r in expected['rows']
                          if (r['id'], r['config']) == ('local_wrong', 'three_tier')], ('id', 'config'))
    assert_table(deltas, [r for r in expected['deltas'] if r['id'] == 'local_wrong'], ('id',))
    assert_table(html_tables(executed.cells[-1])[0],
                 [r for r in expected['pairs'] if r['id'] == 'local_wrong'], ('id',))


def test_html_comparison_is_keyed_not_positional():
    nb = nbformat.read(NOTEBOOK, 4)
    cell = next(c for c in nb.cells if c.source.startswith('payload = run_example'))
    rows = html_tables(cell)[1]
    assert_table(list(reversed(rows)), oracle()['rows'], ('id', 'config'))
