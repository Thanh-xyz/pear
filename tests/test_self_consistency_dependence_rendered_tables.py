"""AP677: actual HTML presentation checked against an independent finite tape.

No saved output, summary, diagnostic helper, or cascade result is the oracle.
"""
from collections import Counter
from copy import deepcopy
from html.parser import HTMLParser
from itertools import combinations
from pathlib import Path
import re

import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/self_consistency_correlated_errors_offline.ipynb"
GUARD = r'''
import sys, socket, builtins
from pathlib import Path
sys.path.insert(0, str(Path.cwd().parent if Path.cwd().name == 'notebooks' else Path.cwd()))
def _denied(*a, **kw):
    raise AssertionError('AP677 forbids network, DNS, and real clients')
for _name in ('connect', 'connect_ex', 'sendto'):
    setattr(socket.socket, _name, _denied)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _denied)
_original_import = builtins.__import__
def _offline_import(name, *args, **kwargs):
    if name.split('.')[0] in ('openai', 'anthropic', 'httpx', 'requests') or name.startswith(('google.genai', 'google.generativeai')):
        _denied()
    return _original_import(name, *args, **kwargs)
builtins.__import__ = _offline_import
'''


class TableParser(HTMLParser):
    """Read rendered th/td cells, including pandas' separate index th."""

    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.rows, self.row, self.cell = [], None, None
        self.feed(text)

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


def table(htmls, signature):
    found = []
    for text in htmls:
        rows = TableParser(text).rows
        if rows and set(signature) <= set(rows[0]):
            headers = rows[0][1:]  # first th is the pandas index
            assert len(headers) == len(set(headers))
            assert all(len(row) == len(headers) + 1 for row in rows[1:])
            found.append([dict(zip(headers, row[1:])) for row in rows[1:]])
    assert len(found) == 1, signature
    return found[0]


def oracle():
    # Raw response tape pinned independently of the harness and its summaries.
    schedules = {
        'dispersed': [('42', '11', '12')] * 2 + [('10', '42', '12')] * 2
                     + [('10', '11', '42')] * 2,
        'concentrated': [('10', '10', '10')] * 4 + [('42',) * 3] * 2,
    }
    positions, pairs, metrics, resources, ledger = [], [], [], [], []
    for regime, treatment in schedules.items():
        tape = treatment + [('11', '12', '13'), ('21', '22', '23')]
        for j in range(3):
            correct = sum(v[j] == '42' for v in tape)
            positions.append(dict(regime=regime, position=j+1, correct=correct,
                                  denominator=8, accuracy=correct/8))
        for a, b in combinations(range(3), 2):
            pairs.append(dict(regime=regime, pair=f'{a+1}-{b+1}', denominator=8,
                              both_wrong=sum(v[a] != '42' and v[b] != '42' for v in tape),
                              same_wrong=sum(v[a] == v[b] != '42' for v in tape)))
        counts = Counter()
        for i, local in enumerate(tape):
            cumulative_calls, cumulative_cost, cumulative_latency = 0, 0., 0.
            stages = [('local', local, .001, 1),
                      ('flash', ('81', '82', '83') if i == 7 else ('42',)*3, .01, 2),
                      ('pro', ('91', '92', '42'), .1, 4)]
            for tier, votes, cost, latency in stages:
                cumulative_calls += 3
                cumulative_cost += 3*cost
                cumulative_latency += 3*latency
                ledger.append(dict(regime=regime, id=f'q{i}', tier=tier, calls=3,
                                   cost_usd=3*cost, latency_s=3*latency,
                                   cumulative_calls=cumulative_calls,
                                   cumulative_cost_usd=cumulative_cost,
                                   cumulative_latency_s=cumulative_latency))
                winner, votes_count = Counter(votes).most_common(1)[0]
                if votes_count >= 2:
                    counts['accepted_correct' if winner == '42' else 'accepted_wrong'] += 1
                    counts['final_correct'] += winner == '42'
                    break
                if tier == 'local':
                    counts['escalated'] += 1
                if tier == 'pro':
                    counts['fallback'] += 1
                    counts['final_correct'] += votes[-1] == '42'
        accepted = counts['accepted_correct'] + counts['accepted_wrong']
        for name in ('accepted_correct', 'accepted_wrong', 'escalated', 'fallback',
                     'wrong_given_accepted', 'final_correct'):
            count = counts['accepted_wrong'] if name == 'wrong_given_accepted' else counts[name]
            denominator = accepted if name == 'wrong_given_accepted' else 8
            metrics.append(dict(regime=regime, metric=name, count=count,
                                denominator=denominator, rate=count/denominator))
        rows = [r for r in ledger if r['regime'] == regime]
        resources.append(dict(regime=regime, n_queries=8,
                              calls_count=sum(r['calls'] for r in rows),
                              cost_usd=sum(r['cost_usd'] for r in rows),
                              latency_s=sum(r['latency_s'] for r in rows)))
    return positions, pairs, metrics, resources, ledger


@pytest.fixture(scope='module', params=['.', 'notebooks'])
def rendered(request):
    import nbformat
    from nbclient import NotebookClient

    before = NOTEBOOK.read_bytes()
    nb = nbformat.reads(before.decode(), as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
            # Exercise the existing UI's all-ID setting, on the in-memory copy.
            cell.source = cell.source.replace("selected_id, selected_regime = 'q0', None",
                                              'selected_id, selected_regime = None, None')
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    executed = NotebookClient(nb, timeout=120, kernel_name='python3',
                             resources={'metadata': {'path': str(ROOT / request.param)}}).execute()
    assert NOTEBOOK.read_bytes() == before
    codes = [c for c in executed.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in codes)
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    htmls = [o.data['text/html'] for o in outputs if 'text/html' in o.get('data', {})]
    assert len(htmls) == 8
    return htmls


def assert_rows(actual, expected, keys):
    def key(row):
        return tuple(str(row[k]) for k in keys)
    assert len(actual) == len(expected)
    assert len({key(row) for row in actual}) == len(actual)
    by_key = {key(row): row for row in actual}
    assert set(by_key) == {key(row) for row in expected}
    for row in expected:
        shown = by_key[key(row)]
        for column, value in row.items():
            if isinstance(value, (int, float)):
                assert float(shown[column]) == pytest.approx(value, abs=5e-7, rel=0)
            else:
                assert shown[column] == value


def check_html(htmls):
    expected = oracle()
    signatures = [('position', 'accuracy'), ('pair', 'same_wrong'),
                  ('metric', 'denominator'), ('calls_count', 'n_queries'),
                  ('tier', 'cumulative_calls')]
    keys = [('regime', 'position'), ('regime', 'pair'), ('regime', 'metric'),
            ('regime',), ('regime', 'id', 'tier')]
    shown = [table(htmls, s) for s in signatures]
    for actual, wanted, identity in zip(shown, expected, keys):
        assert_rows(actual, wanted, identity)
    positions, _, metrics, resources, ledger = shown
    assert {r['accuracy'] for r in positions} == {'0.25'}
    for regime, wrong in [('dispersed', 0), ('concentrated', 4)]:
        conditional = next(r for r in metrics if r['regime'] == regime and r['metric'] == 'wrong_given_accepted')
        unconditional = next(r for r in metrics if r['regime'] == regime and r['metric'] == 'accepted_wrong')
        assert int(conditional['count']) == int(unconditional['count']) == wrong
        assert int(conditional['denominator']) == 7
        assert int(unconditional['denominator']) == 8
        stages = [r for r in ledger if r['regime'] == regime]
        resource = next(r for r in resources if r['regime'] == regime)
        for total, per_stage in [('calls_count', 'calls'), ('latency_s', 'latency_s'), ('cost_usd', 'cost_usd')]:
            assert float(resource[total]) == pytest.approx(sum(float(r[per_stage]) for r in stages))
        # Accepted denominator is also the number of non-fallback terminal ledgers.
        terminal = [max((r for r in stages if r['id'] == f'q{i}'),
                        key=lambda r: int(r['cumulative_calls'])) for i in range(8)]
        assert sum(r['tier'] != 'pro' for r in terminal) == int(conditional['denominator'])
    provenance = table(htmls, ('value',))
    assert any('not billed' in r['value'] for r in provenance)


def mutate(htmls, signature, column, transform):
    """Mutate only rendered td bytes, leaving dataframes and headers untouched."""
    changed = deepcopy(htmls)
    hits = 0
    for i, text in enumerate(changed):
        rows = TableParser(text).rows
        if not rows or not set(signature) <= set(rows[0]):
            continue
        index = rows[0][1:].index(column)
        def edit_row(match):
            nonlocal hits
            raw = match.group()
            cells = list(re.finditer(r'<td\b[^>]*>.*?</td>', raw, re.S))
            if not cells:
                return raw
            values = [re.sub('<[^>]+>', '', c.group()).strip() for c in cells]
            value = transform(dict(zip(rows[0][1:], values)))
            if value is None:
                return raw
            hits += 1
            cell = cells[index]
            return raw[:cell.start()] + '<td>' + str(value) + '</td>' + raw[cell.end():]
        changed[i] = re.sub(r'<tr\b[^>]*>.*?</tr>', edit_row, text, flags=re.S)
    assert hits > 0 and changed != htmls
    return changed


def test_rendered_positions_pairs_conditional_risk_and_ledger(rendered):
    check_html(rendered)


@pytest.mark.parametrize('mutation', ['same_wrong', 'conditional_denominator', 'conditional_rate', 'calls'])
def test_html_mutations_are_detected(rendered, mutation):
    if mutation == 'same_wrong':
        bad = mutate(rendered, ('pair', 'same_wrong'), 'same_wrong', lambda r: r['both_wrong'])
    elif mutation == 'conditional_denominator':
        bad = mutate(rendered, ('metric', 'rate'), 'denominator',
                     lambda r: 8 if r['metric'] == 'wrong_given_accepted' else None)
    elif mutation == 'conditional_rate':
        bad = mutate(rendered, ('metric', 'rate'), 'rate',
                     lambda r: int(r['count'])/8 if r['metric'] == 'wrong_given_accepted' else None)
    else:
        bad = mutate(rendered, ('calls_count', 'n_queries'), 'calls_count', lambda r: int(r['calls_count'])+1)
    with pytest.raises(AssertionError):
        check_html(bad)
