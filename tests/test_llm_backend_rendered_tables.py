"""AP658: reconcile actual HTML cells, not namespace objects or JSON markers.

The source notebook is never written. The shared AP273 fresh-kernel fixture
blocks application sockets and the default model client before Run All.
"""
from copy import deepcopy
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
import socket

import nbformat
import pandas as pd
import pytest

from test_llm_backend_disagreement_notebook import executed  # noqa: F401


NOTEBOOK = Path(__file__).resolve().parents[1] / 'notebooks/llm_backend_disagreement_offline.ipynb'


class TableParser(HTMLParser):
    """Read visible th/td text without pandas' automatic NA/bool coercion."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.row = None
        self.cell = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        elif tag in ('th', 'td'):
            self.cell = []

    def handle_data(self, text):
        if self.cell is not None:
            self.cell.append(text)

    def handle_endtag(self, tag):
        if tag in ('th', 'td') and self.cell is not None:
            self.row.append(''.join(self.cell).strip())
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def tables_from_html(htmls):
    tables = {}
    for html in htmls:
        rows = TableParser(html).rows
        assert rows, 'HTML has no rendered rows'
        headers = rows[0][1:]  # discard displayed pandas row index only
        for key in ('id', 'metric', 'backend'):
            if key in headers:
                assert key not in tables, f'duplicate rendered {key} table'
                assert all(len(r) == len(rows[0]) for r in rows[1:])
                tables[key] = pd.DataFrame([r[1:] for r in rows[1:]], columns=headers)
    assert set(tables) == {'id', 'metric', 'backend'}
    return tables


def html_outputs(nb):
    assert not any(o.output_type == 'error' for c in nb.cells
                   for o in c.get('outputs', []))
    return [''.join(o['data']['text/html']) for c in nb.cells
            for o in c.get('outputs', []) if 'text/html' in o.get('data', {})]


@pytest.fixture(scope='module')
def oracle():
    # Exercise the established runtime/parser with scheduled clients only.
    from examples.llm_judge_backend_disagreement_offline import run_experiment
    import src.routers.llm_router as runtime

    def denied(*args, **kwargs):
        raise AssertionError('network/default client forbidden')

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(runtime, '_default_client_factory', denied)
        for method in ('connect', 'connect_ex'):
            patch.setattr(socket.socket, method, denied)
        patch.setattr(socket, 'create_connection', denied)
        patch.setattr(socket, 'getaddrinfo', denied)
        return run_experiment()


@pytest.fixture(scope='module')
def rendered(executed):
    before = sha256(NOTEBOOK.read_bytes()).hexdigest()
    saved = nbformat.read(NOTEBOOK, as_version=4)
    result = {'saved': html_outputs(saved), 'clean_kernel': html_outputs(executed)}
    assert before == sha256(NOTEBOOK.read_bytes()).hexdigest()
    return result


def assert_visible(actual, expected):
    if expected is None:
        assert actual == 'None', f'unknown became {actual!r}'
    elif isinstance(expected, bool):
        assert actual == str(expected)
    elif isinstance(expected, (int, float)):
        # pandas HTML displays six decimal places; no tolerance on integer counts.
        assert float(actual) == pytest.approx(expected, abs=5.1e-7, rel=0)
    else:
        assert actual == str(expected)


def reconcile(htmls, oracle):
    tables = tables_from_html(htmls)
    pairs = tables['id'].set_index('id', verify_integrity=True)
    assert set(pairs.index) == {r['id'] for r in oracle['paired']}
    assert set(pairs.review_status) == {'not_reviewed'}
    assert set(pairs.correctness) == {'not_observed'}
    for pair in oracle['paired']:
        for side, backend in (('left', 'local'), ('right', 'flash')):
            fields = {c.removeprefix(backend + '_') for c in pairs.columns
                      if c.startswith(backend + '_')}
            assert fields == {'difficulty', 'tier', 'parse_error', 'fallback', 'cost_usd', 'latency_s'}
            for field in fields:
                assert_visible(pairs.loc[pair['id'], f'{backend}_{field}'], pair[side][field])

    # Recompute membership from rendered ID rows, not helper summary denominators.
    valid = pairs[(pairs.local_difficulty != 'None') & (pairs.flash_difficulty != 'None')]
    for backend in ('local', 'flash'):
        for _, row in pairs.iterrows():
            missing = row[f'{backend}_difficulty'] == 'None'
            assert row[f'{backend}_fallback'] == str(missing)
            assert row[f'{backend}_parse_error'] == str(missing)
    both = pairs[(pairs.local_fallback == 'True') & (pairs.flash_fallback == 'True')]
    assert not set(both.index) & set(valid.index)
    n, nv = len(pairs), len(valid)
    expected_metrics = {
        'tier_disagreement_all': ((pairs.local_tier != pairs.flash_tier).sum(), n),
        'tier_disagreement_valid': ((valid.local_tier != valid.flash_tier).sum(), nv),
        'difficulty_agreement_valid': ((valid.local_difficulty == valid.flash_difficulty).sum(), nv),
        'excluded_invalid': (n - nv, n),
        'both_fallback_not_valid_agreement': (len(both), n),
    }
    metrics = tables['metric'].set_index('metric', verify_integrity=True)
    assert set(metrics.index) == set(expected_metrics)
    for name, (numerator, denominator) in expected_metrics.items():
        row = metrics.loc[name]
        assert row.n_pairs == str(numerator)
        assert row.denominator_pairs == str(denominator)
        assert_visible(row.rate_unitless, numerator / denominator)

    overhead = tables['backend'].set_index('backend', verify_integrity=True)
    assert set(overhead.index) == {'local', 'flash'}
    for backend, summary in oracle['overhead_by_backend'].items():
        row = overhead.loc[backend]
        assert set(overhead.columns) == (set(summary) - {'difficulty_counts'}) | {
            'synthetic_only', 'metadata_latency_known_calls', 'correctness'}
        for field, expected in summary.items():
            if field != 'difficulty_counts':
                assert_visible(row[field], expected)
        cost = pairs[f'{backend}_cost_usd']
        latency = pairs[f'{backend}_latency_s']
        known_cost = pd.to_numeric(cost[cost != 'None'])
        known_latency = pd.to_numeric(latency[latency != 'None'])
        assert row.n_calls == str(n)
        assert row.unknown_cost_calls == str((cost == 'None').sum())
        assert row.metadata_latency_known_calls == str(len(known_latency))
        assert row.n_parse_errors == str((pairs[f'{backend}_parse_error'] == 'True').sum())
        assert_visible(row.known_router_cost_usd, known_cost.sum())
        assert_visible(row.mean_router_latency_s, known_latency.mean())
        assert_visible(row.p50_router_latency_s, known_latency.quantile(.5))
        assert_visible(row.p95_router_latency_s, known_latency.quantile(.95))
        assert row.total_router_cost_usd == 'None'
        assert row.synthetic_only == 'True' and row.correctness == 'not_observed'
    return n, nv


@pytest.mark.parametrize('output', ['saved', 'clean_kernel'])
def test_actual_rendered_tables(rendered, oracle, output):
    assert reconcile(rendered[output], oracle) == (6, 4)


def mutate_cell(htmls, table_key, row_key, column, replacement):
    """Change a single real HTML td; leave all other outputs untouched."""
    import re
    changed = deepcopy(htmls)
    for i, html in enumerate(changed):
        parsed = TableParser(html).rows
        headers = parsed[0][1:]
        if table_key not in headers:
            continue
        target = headers.index(column)

        def change_row(match):
            text = match.group()
            cells = re.findall(r'<td>(.*?)</td>', text, flags=re.S)
            if cells and cells[headers.index(table_key)] == row_key:
                count = -1

                def replace_cell(cell):
                    nonlocal count
                    count += 1
                    return f'<td>{replacement}</td>' if count == target else cell.group()

                return re.sub(r'<td>.*?</td>', replace_cell, text, flags=re.S)
            return text

        changed[i] = re.sub(r'<tr\b[^>]*>.*?</tr>', change_row, html, flags=re.S)
    assert changed != htmls, 'negative control did not mutate HTML'
    return changed


@pytest.mark.parametrize('output', ['saved', 'clean_kernel'])
@pytest.mark.parametrize('key,identity,column,replacement', [
    ('metric', 'difficulty_agreement_valid', 'denominator_pairs', '6'),
    ('id', 'both-parse', 'local_fallback', 'False'),
    ('id', 'unknown', 'local_cost_usd', '0'),
    ('id', 'unknown', 'flash_latency_s', '0'),
    ('backend', 'local', 'metadata_latency_known_calls', '6'),
    ('backend', 'flash', 'total_router_cost_usd', '0'),
])
def test_html_corruption_is_rejected(rendered, oracle, output, key, identity, column, replacement):
    corrupted = mutate_cell(rendered[output], key, identity, column, replacement)
    with pytest.raises(AssertionError):
        reconcile(corrupted, oracle)
