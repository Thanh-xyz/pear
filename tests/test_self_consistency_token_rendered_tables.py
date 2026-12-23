"""Lock the visible HTML, not the notebook's application/json side channel.

The source notebook is read-only. Fresh outputs are executed in memory; the
notebook installs its socket guard before importing the public offline replay.
"""
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

from examples.self_consistency_token_budget_offline import replay, run_example


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/self_consistency_token_budget_offline.ipynb'
KEY = ('question_id', 'schedule', 'mode')
UNKNOWN = {'None', 'NaN', 'nan', '<NA>'}


class TableParser(HTMLParser):
    """Preserve text cells (including string IDs/answers and unknown markers)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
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
            self.rows.append(self.row)
            self.row = None


def html_tables(book):
    tables = []
    for cell in book.cells:
        for output in cell.get('outputs', []):
            html = output.get('data', {}).get('text/html')
            if html is not None:
                parser = TableParser()
                parser.feed(html)
                header, *rows = parser.rows
                assert header[0] == ''
                assert len(set(header)) == len(header)
                assert all(len(row) == len(header) for row in rows)
                tables.append([dict(zip(header, row)) for row in rows])
    assert len(tables) == 6, 'provenance, runs, ledger, summary, witnesses, witness ledger'
    return tables


@pytest.fixture(scope='module', params=['saved', 'fresh'])
def book(request):
    source = NOTEBOOK.read_bytes()
    notebook = nbformat.reads(source.decode(), as_version=4)
    nbformat.validate(notebook)
    if request.param == 'fresh':
        for cell in notebook.cells:
            if cell.cell_type == 'code':
                cell.outputs = []
                cell.execution_count = None
        NotebookClient(notebook, timeout=120, kernel_name='python3',
                       resources={'metadata': {'path': str(ROOT / 'notebooks')}}).execute()
    code = [cell for cell in notebook.cells if cell.cell_type == 'code']
    assert [cell.execution_count for cell in code] == list(range(1, len(code) + 1))
    assert not any(out.output_type == 'error' for cell in code for out in cell.outputs)
    assert NOTEBOOK.read_bytes() == source
    return notebook


def assert_cell(actual, expected, name):
    if expected is None:
        assert actual in UNKNOWN, (name, actual, 'expected unknown')
    elif isinstance(expected, bool):
        assert actual == str(expected), (name, actual, expected)
    elif isinstance(expected, (float, int)):
        assert actual not in UNKNOWN, (name, 'unexpected unknown')
        # Pandas displays these ratios at six decimal places; cost/token checks
        # retain strict precision so a single token or cost change cannot hide.
        tolerance = 5.01e-7 if name in {
            'coverage', 'synthetic_accuracy_covered', 'synthetic_correct_fraction_all'
        } else 1e-12
        assert float(actual) == pytest.approx(expected, rel=0, abs=tolerance), name
    else:
        assert actual == expected, (name, actual, expected)


def assert_records(actual, expected, keys):
    def index(rows):
        indexed = {tuple(str(row[key]) for key in keys): row for row in rows}
        assert len(indexed) == len(rows), 'duplicate displayed identity'
        return indexed
    observed, oracle = index(actual), index(expected)
    assert observed.keys() == oracle.keys(), 'missing/extra displayed identities'
    for identity, row in observed.items():
        assert set(row) - {''} == set(oracle[identity]), identity
        for name, expected_value in oracle[identity].items():
            assert_cell(row[name], expected_value, name)


def expected_tables():
    experiment = run_example()
    runs = [{key: value for key, value in row.items()
             if key not in {'ledger', 'token_budget'}} | {'review_status': 'not_reviewed'}
            for row in experiment['rows']]
    ledger = [{key: row[key] for key in KEY} | entry
              for row in experiment['rows'] for entry in row['ledger']]
    # Suffix is a poison pill: witnesses must never request a third call.
    def prefix(entries):
        yield from entries
        pytest.fail('witness consumed unobserved suffix')
    witnesses, witness_ledger = [], []
    for name, usage in [('overshoot', [8, 27]), ('unknown_usage', [10, None])]:
        result = replay(prefix([{'response': '42', 'output_tokens': n} for n in usage]),
                        token_budget=30, price=2)
        witnesses.append({'witness': name} | {k: v for k, v in result.items() if k != 'ledger'})
        witness_ledger.extend({'witness': name} | entry for entry in result['ledger'])
    return runs, ledger, experiment['summaries'], witnesses, witness_ledger


def assert_visible_contract(tables):
    provenance, runs, ledger, summary, witnesses, witness_ledger = tables
    for actual, expected, keys in zip(
        tables[1:], expected_tables(),
        [KEY, (*KEY, 'call'), ('schedule', 'mode'), ('witness',), ('witness', 'call')]
    ):
        assert_records(actual, expected, keys)
    p = {row['']: row['value'] for row in provenance}
    for name in ['provider_price_usd_per_million', 'real_cost_usd', 'real_latency_s', 'seed']:
        assert_cell(p[name], None, name)
    assert_cell(p['assumed_output_usd_per_million'], 2, 'assumed price')
    assert p['review_status'] == 'not_reviewed'
    assert p['network_block_verified'] == 'True'
    assert p['scope'] == 'synthetic'

    # Recompute from parsed visible prefixes, independently of JSON or totals
    # supplied by replay. Never include the uncalled 900-token suffix.
    for row in runs + witnesses:
        keys = KEY if 'question_id' in row else ('witness',)
        entries = [entry for entry in (ledger if 'question_id' in row else witness_ledger)
                   if all(entry[k] == row[k] for k in keys)]
        entries.sort(key=lambda entry: int(entry['call']))
        assert [int(entry['call']) for entry in entries] == list(range(1, len(entries) + 1))
        assert_cell(row['calls'], len(entries), 'calls')
        known, missing = 0, 0
        for entry in entries:
            assert_cell(entry['observed_tokens_before_dispatch'],
                        None if missing else known, 'observed_tokens_before_dispatch')
            usage = None if entry['output_tokens'] in UNKNOWN else int(entry['output_tokens'])
            missing += usage is None
            known += usage or 0
            assert_cell(entry['cumulative_output_tokens'],
                        None if missing else known, 'cumulative_output_tokens')
            assert_cell(entry['assumed_output_cost_usd'],
                        None if usage is None else usage * 2 / 1_000_000,
                        'assumed_output_cost_usd')
        assert_cell(row['known_output_tokens'], known, 'known_output_tokens')
        assert_cell(row['unknown_token_calls'], missing, 'unknown_token_calls')
        assert_cell(row['output_tokens'], None if missing else known, 'output_tokens')
        assert_cell(row['assumed_output_cost_usd'],
                    None if missing else known * 2 / 1_000_000, 'assumed_output_cost_usd')
    over, unknown = witnesses
    assert (over['output_tokens'], over['overshoot_tokens']) == ('35', '5')
    assert unknown['output_tokens'] in UNKNOWN and unknown['assumed_output_cost_usd'] in UNKNOWN
    for total in summary:
        group = [row for row in runs if all(row[k] == total[k] for k in ('schedule', 'mode'))]
        assert len(group) == 3
        for name in ['calls', 'output_tokens', 'assumed_output_cost_usd']:
            assert_cell(total[name], sum(float(row[name]) for row in group), name)
        covered = sum(row['answer'] not in UNKNOWN for row in group)
        correct = sum(row['synthetic_correct'] == 'True' for row in group)
        for name, value in dict(questions=len(group), covered=covered,
                                coverage=covered / len(group), synthetic_correct=correct,
                                synthetic_accuracy_covered=correct / covered if covered else None,
                                synthetic_correct_fraction_all=correct / len(group)).items():
            assert_cell(total[name], value, name)


def test_saved_and_fresh_visible_html_contract(book):
    assert_visible_contract(html_tables(book))


@pytest.mark.parametrize('table_index,column,old,new', [
    (1, 'output_tokens', '30', '31'),
    (1, 'stop_reason', 'call_cap', 'token_threshold'),
    (2, 'output_tokens', '10', '11'),
    (3, 'output_tokens', '90', '91'),
    (4, 'output_tokens', 'None', '0'),
    (4, 'stop_reason', 'unknown_usage', 'call_cap'),
    (4, 'overshoot_tokens', '5', '0'),
    (5, 'output_tokens', 'None', '0'),
    (5, 'assumed_output_cost_usd', 'None', '0'),
])
def test_single_html_cell_mutations_are_rejected(book, table_index, column, old, new):
    mutated = deepcopy(book)
    outputs = [out for cell in mutated.cells for out in cell.get('outputs', [])
               if 'text/html' in out.get('data', {})]
    output = outputs[table_index]
    parser = TableParser()
    parser.feed(output.data['text/html'])
    header, *rows = parser.rows
    position = header.index(column)
    row = next(row for row in rows if row[position] == old)
    row[position] = new
    # Mutate only the HTML MIME output; leave JSON and all other outputs intact.
    output.data['text/html'] = '<table><tr>' + ''.join(
        f'<th>{name}</th>' for name in header) + '</tr>' + ''.join(
            '<tr>' + ''.join(f'<td>{value}</td>' for value in record) + '</tr>'
            for record in rows) + '</table>'
    with pytest.raises(AssertionError):
        assert_visible_contract(html_tables(mutated))
