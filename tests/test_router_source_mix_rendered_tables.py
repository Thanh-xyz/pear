"""AP678: independent tiny-fixture oracle for actual notebook HTML outputs."""
from copy import deepcopy
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
import math
import re

import nbformat
from nbclient import NotebookClient
import pytest

from examples.router_source_mix_sensitivity_offline import SOURCE_MIXES, make_fixture

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/router_source_mix_offline.ipynb'
GUARD = '''
import socket, sys, importlib.abc
def denied(*args, **kwargs):
    raise AssertionError('AP678: network/live client forbidden')
socket.socket.connect = denied
socket.socket.connect_ex = denied
socket.create_connection = denied
socket.getaddrinfo = denied
class NoLiveClients(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'openai', 'anthropic', 'httpx', 'requests', 'aiohttp'} or fullname.startswith(('src.chains', 'src.models', 'src.routers', 'google.genai', 'google.generativeai')):
            denied()
sys.meta_path.insert(0, NoLiveClients())
# Prove the guard is active inside the fresh kernel (not in the pytest parent).
for operation in (lambda: socket.create_connection(('example.com', 443)), lambda: __import__('openai')):
    try:
        operation()
    except AssertionError:
        pass
    else:
        raise AssertionError('offline guard inactive')
'''


class Table(HTMLParser):
    """Parse pandas table cells without depending on CSS IDs or row indices."""
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.headers, self.rows = [], []
        self.section = self.cell = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag in ('thead', 'tbody'):
            self.section = tag
        elif tag == 'tr':
            self.row = []
        elif tag in ('th', 'td'):
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('th', 'td'):
            self.row.append(''.join(self.cell).strip())
            self.cell = None
        elif tag == 'tr':
            if self.section == 'thead':
                self.headers = self.row
            elif self.section == 'tbody':
                self.rows.append(self.row)
        elif tag in ('thead', 'tbody'):
            self.section = None

    def records(self):
        assert self.headers and len(set(self.headers)) == len(self.headers)
        assert all(len(row) == len(self.headers) for row in self.rows)
        return [dict(zip(self.headers[1:], row[1:])) for row in self.rows]


@pytest.fixture(scope='module')
def rendered_html():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    executed = NotebookClient(nb, timeout=120, kernel_name='python3',
        resources={'metadata': {'path': str(ROOT)}}).execute()
    code = [c for c in executed.cells if c.cell_type == 'code']
    assert [c.execution_count for c in code] == [1, 2, 3, 4]
    outputs = [o for c in code for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    html = [o.data['text/html'] for o in outputs if 'text/html' in o.get('data', {})]
    assert len(html) == 4
    return html


def indexed(rows, keys):
    result = {tuple(row[k] for k in keys): row for row in rows}
    assert len(result) == len(rows), 'duplicate rendered identity'
    return result


def independent_counts(rows):
    """Numeric fixture codes only; deliberately no production audit helper."""
    valid = [r for r in rows if r['label'] in (0, 1, 2, 3)
             and r['predicted_tier'] in (0, 1, 2)]
    counts = dict(n_ids=len({r['id'] for r in rows}), n_total=len(rows),
        n_valid=len(valid), unknown_excluded=len(rows) - len(valid),
        unknown_label_count=sum(r['label'] not in (0, 1, 2, 3) for r in rows),
        unknown_prediction_count=sum(r['predicted_tier'] not in (0, 1, 2) for r in rows))
    for route, predicate in (
        ('under_route', lambda p, y: p < y),
        ('over_route', lambda p, y: p > y),
    ):
        counts[route] = sum(r['label'] != 3 and predicate(r['predicted_tier'], r['label'])
                            for r in valid)
        counts[route + '_rate'] = counts[route] / len(valid)
    return counts


def validate_tables(html):
    assert len(html) == 4
    tables = [Table(h) for h in html]
    fixture = make_fixture()
    records = fixture.to_dict('records')
    provenance = {r[0]: r[1] for r in tables[0].rows}
    expected_provenance = dict(
        fixture_sha256=sha256(fixture.to_json(orient='records', force_ascii=False,
                            double_precision=15).encode()).hexdigest(),
        seed='not applicable: deterministic', n_unique_ids=fixture.id.nunique(),
        n_observation_rows=len(fixture), n_human_reviewed=0,
        review_status='not_reviewed', synthetic_only=True)
    assert provenance.keys() == expected_provenance.keys()
    for key, value in expected_provenance.items():
        shown = provenance[key]
        if shown.endswith('...'):
            assert len(shown) >= 40 and str(value).startswith(shown[:-3])
        else:
            assert shown == str(value), key
    assert int(provenance['n_unique_ids']) == 46
    assert int(provenance['n_observation_rows']) == 92
    sources = sorted(fixture.source.unique())
    routers = sorted(fixture.router.unique())
    expected = {}
    for router in routers:
        for source in sources:
            expected[router, source] = independent_counts([
                r for r in records if r['router'] == router and r['source'] == source])
    shown_sources = indexed(tables[1].records(), ('router', 'source'))
    assert shown_sources.keys() == expected.keys()
    for key, counts in expected.items():
        shown = shown_sources[key]
        assert set(shown) == {'router', 'source', *counts}
        for column, value in counts.items():
            assert float(shown[column]) == pytest.approx(value, abs=0.0000005), (key, column)
    shown_weights = indexed(tables[2].records(), ('router', 'scenario', 'source'))
    normalized = {}
    expected_weight_keys = set()
    for router in routers:
        for scenario, weights in SOURCE_MIXES.items():
            total = sum(weights.values())
            normalized[scenario] = {s: w / total for s, w in weights.items()}
            for source, raw in weights.items():
                key = router, scenario, source
                expected_weight_keys.add(key)
                shown = shown_weights[key]
                assert set(shown) == {'router', 'scenario', 'source', 'raw_weight', 'normalized_weight'}
                assert float(shown['raw_weight']) == raw
                assert float(shown['normalized_weight']) == pytest.approx(raw / total, abs=0.0000005)
    assert shown_weights.keys() == expected_weight_keys
    aggregate = indexed(tables[3].records(), ('router', 'scenario'))
    assert aggregate.keys() == {(r, s) for r in routers for s in ('pooled', *SOURCE_MIXES)}
    for (router, scenario), shown in aggregate.items():
        assert set(shown) == {'router', 'scenario', 'status', 'under_route_rate', 'over_route_rate'}
        assert shown['status'] == ('observed synthetic mix' if scenario == 'pooled' else 'ok')
        for route in ('under_route', 'over_route'):
            if scenario == 'pooled':
                denominator = sum(expected[router, s]['n_valid'] for s in sources)
                assert denominator == 40
                value = sum(expected[router, s][route] for s in sources) / denominator
            else:
                value = math.fsum(normalized[scenario][s] * expected[router, s][route + '_rate']
                                  for s in sources)
            assert float(shown[route + '_rate']) == pytest.approx(value, abs=0.0000005)
    # Same IDs and source rates: only the assumed composition reverses the ranking.
    assert {r['id'] for r in records if r['router'] == routers[0]} == {
        r['id'] for r in records if r['router'] == routers[1]}
    assert float(aggregate['router_A', 'A_heavy']['under_route_rate']) < float(aggregate['router_B', 'A_heavy']['under_route_rate'])
    assert float(aggregate['router_A', 'B_heavy']['under_route_rate']) > float(aggregate['router_B', 'B_heavy']['under_route_rate'])


def test_actual_rendered_tables(rendered_html):
    validate_tables(rendered_html)


def mutate_cell(html, table_index, identity, column, replacement):
    """Change one real HTML cell while preserving all table structure."""
    mutated = deepcopy(html)
    table = Table(html[table_index])
    columns = table.headers[1:]
    found = []
    def replace_row(match):
        row = match.group()
        cells = re.findall(r'<td\b[^>]*>(.*?)</td>', row, flags=re.S)
        values = dict(zip(columns, (re.sub('<[^>]+>', '', c).strip() for c in cells)))
        if not all(values.get(k) == v for k, v in identity.items()):
            return row
        found.append(True)
        index = columns.index(column)
        count = -1
        def replace_td(cell):
            nonlocal count
            count += 1
            return re.sub(r'(?<=>).*?(?=</td>)', str(replacement), cell.group(), flags=re.S) if count == index else cell.group()
        return re.sub(r'<td\b[^>]*>.*?</td>', replace_td, row, flags=re.S)
    mutated[table_index] = re.sub(r'<tr\b[^>]*>.*?</tr>', replace_row, html[table_index], flags=re.S)
    assert len(found) == 1 and mutated != html
    return mutated


@pytest.mark.parametrize('mutation', ['weight', 'pooled_equal_average', 'valid_denominator'])
def test_html_mutations_are_detected(rendered_html, mutation):
    # A broken baseline must never make a negative control pass vacuously.
    validate_tables(rendered_html)
    if mutation == 'weight':
        bad = mutate_cell(rendered_html, 2, dict(router='router_A', scenario='A_heavy', source='synthetic_A'), 'normalized_weight', '0.7')
    elif mutation == 'pooled_equal_average':
        rows = make_fixture().to_dict('records')
        rates = [independent_counts([r for r in rows if r['router'] == 'router_A' and r['source'] == s])['under_route_rate']
                 for s in sorted({r['source'] for r in rows})]
        bad = mutate_cell(rendered_html, 3, dict(router='router_A', scenario='pooled'), 'under_route_rate', f'{sum(rates) / len(rates):.6f}')
    else:
        bad = mutate_cell(rendered_html, 1, dict(router='router_A', source='synthetic_B'), 'n_valid', '22')
    with pytest.raises(AssertionError):
        validate_tables(bad)


def test_scope_does_not_infer_correctness_loss():
    text = '\n'.join(c.source for c in nbformat.read(NOTEBOOK, as_version=4).cells if c.cell_type == 'markdown')
    for phrase in ('not deployment estimates or correctness loss', 'not measured answer-quality loss',
                   'not real test evaluation', 'not_reviewed'):
        assert phrase in text
