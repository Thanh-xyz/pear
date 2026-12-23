"""AP614: displayed HTML and figure populations, replayed in a clean offline kernel."""
from copy import deepcopy
from html.parser import HTMLParser
from itertools import combinations
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/88_llm_repeatability_offline.ipynb'
UNKNOWN = {'None', 'NaN', 'nan', 'N/A'}
COUNTERS = ('all_pairs_denominator', 'valid_rating_pairs_denominator',
            'excluded_invalid_rating_pairs', 'difficulty_agreements_valid',
            'routing_agreements_all', 'both_fallback_pairs')


class TableParser(HTMLParser):
    """Keep index cells and skip multi-row headers using explicit tbody scope."""
    def __init__(self):
        super().__init__()
        self.headers, self.rows = [], []
        self.body = False
        self.row = self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == 'tbody':
            self.body = True
        elif tag == 'tr':
            self.row = []
        elif tag in ('th', 'td'):
            self.cell = ''

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag in ('th', 'td') and self.cell is not None:
            self.row.append(self.cell.strip())
            self.cell = None
        elif tag == 'tr':
            (self.rows if self.body else self.headers).append(self.row)
        elif tag == 'tbody':
            self.body = False


def tables(nb):
    result = []
    for cell in nb.cells:
        for output in cell.get('outputs', []):
            html = output.get('data', {}).get('text/html')
            if html:
                parser = TableParser()
                parser.feed(html)
                result.append(parser)
    assert len(result) == 8
    return result


def indexed(table):
    header = table.headers[0]
    assert len(header) == len(set(header))
    assert all(len(row) == len(header) for row in table.rows)
    result = {row[0]: dict(zip(header[1:], row[1:])) for row in table.rows}
    assert len(result) == len(table.rows)
    return result


def fixture_counts():
    # Independent oracle from locked raw records, not agreement()/comparison/view.
    from examples.llm_judge_repeatability_offline import SCHEDULE
    counts = {}
    for identity, schedule in SCHEDULE.items():
        import json
        ratings = [json.loads(r['text'])['difficulty'] if r['text'] != 'not JSON'
                   else None for r in schedule]
        tiers = [2 if d is None else 0 if d <= 2 else 1 if d == 3 else 2
                 for d in ratings]
        pairs = list(combinations(range(3), 2))
        valid = [(a, b) for a, b in pairs if ratings[a] is not None
                 and ratings[b] is not None]
        counts[identity] = dict(zip(COUNTERS, (
            len(pairs), len(valid), len(pairs) - len(valid),
            sum(ratings[a] == ratings[b] for a, b in valid),
            sum(tiers[a] == tiers[b] for a, b in pairs),
            sum(ratings[a] is None and ratings[b] is None for a, b in pairs))))
    return counts


def assert_agreement(pooled, by_id):
    expected = fixture_counts()
    assert set(by_id) == set(expected)
    for identity, counters in expected.items():
        row = by_id[identity]
        for key, value in counters.items():
            assert int(row[key]) == value, (identity, key)
        for rate, num, den in (
            ('difficulty_agreement_rate_valid', 'difficulty_agreements_valid',
             'valid_rating_pairs_denominator'),
            ('routing_agreement_rate_all', 'routing_agreements_all', 'all_pairs_denominator'),
        ):
            if counters[den]:
                assert float(row[rate]) == pytest.approx(counters[num] / counters[den], abs=5e-7)
            else:
                assert row[rate] in UNKNOWN
    for key in COUNTERS:
        assert int(pooled[key]['pooled_value']) == sum(r[key] for r in expected.values())
    assert float(pooled['difficulty_agreement_rate_valid']['pooled_value']) == pytest.approx(8/13, abs=5e-7)
    assert float(pooled['routing_agreement_rate_all']['pooled_value']) == pytest.approx(15/18, abs=5e-7)
    assert by_id['all-parse']['difficulty_agreement_rate_valid'] in UNKNOWN
    assert by_id['all-parse']['routing_agreements_all'] == '3'


def assert_overhead(rows):
    from examples.llm_judge_repeatability_offline import SCHEDULE
    rows = {r['measurement']: r for r in rows.values()}
    assert set(rows) == {'input_tokens', 'output_tokens', 'thinking_tokens', 'cost_usd'}
    for field, row in rows.items():
        values = [r[field] for schedule in SCHEDULE.values() for r in schedule
                  if r[field] is not None]
        assert int(row['known_count']) == len(values)
        assert int(row['unknown_count']) == 18 - len(values)
        assert int(row['calls_denominator']) == 18
        assert float(row['coverage']) == pytest.approx(len(values)/18, abs=5e-7)
        assert row['strict_total'] in UNKNOWN
        if values:
            assert float(row['known_subtotal']) == pytest.approx(sum(values))
        else:
            assert row['known_subtotal'] in UNKNOWN
        assert row['unit'] == ('synthetic USD' if field == 'cost_usd' else 'tokens')
    assert float(rows['cost_usd']['known_subtotal']) == pytest.approx(.09)


def assert_figure(capture):
    expected = fixture_counts()
    ids = sorted(expected)
    assert capture['ticks'] == ids
    heights, labels, positions = [], [], []
    for offset, num, den in ((-.19, 'difficulty_agreements_valid', 'valid_rating_pairs_denominator'),
                             (.19, 'routing_agreements_all', 'all_pairs_denominator')):
        for i, identity in enumerate(ids):
            n, d = expected[identity][num], expected[identity][den]
            heights.append(n/d if d else 0)
            labels.append(f'{n}/{d}' if d else 'N/A (0 valid pairs)')
            positions.append(i + offset)
    assert capture['heights'] == pytest.approx(heights)
    assert capture['positions'] == pytest.approx(positions)
    assert capture['annotations'] == labels
    assert capture['annotation_positions'] == pytest.approx(positions)
    assert capture['ylim'] == [0, 1.28]
    assert capture['xlabel'] and capture['ylabel']
    assert capture['legend'] == ['Difficulty agreement / valid rating pairs',
                                 'Routing agreement / all repeat pairs']


@pytest.fixture(scope='module')
def replay():
    before = NOTEBOOK.read_bytes()
    saved = nbformat.reads(before.decode(), as_version=4)
    clean = deepcopy(saved)
    for cell in clean.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    guard = '''
import sys, socket
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
get_ipython().run_line_magic('matplotlib', 'inline')
import matplotlib.pyplot as plt
from unittest.mock import patch
import src.routers.llm_router as _runtime
_attempts = []
def _blocked(*args, **kwargs):
    _attempts.append('forbidden IO')
    raise AssertionError('AP614 offline boundary')
_patches = [patch.object(socket, n, _blocked) for n in
    ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex')]
_patches += [patch.object(socket.socket, n, _blocked) for n in
    ('connect', 'connect_ex', 'sendto')]
_patches += [patch.object(_runtime, '_default_client_factory', _blocked)]
for _p in _patches:
    _p.start()
for _probe in (lambda: socket.create_connection(('example.invalid', 443)),
               lambda: socket.getaddrinfo('example.invalid', 443),
               lambda: _runtime._default_client_factory('pro')):
    try:
        _probe()
    except AssertionError:
        pass
    else:
        raise AssertionError('guard failed open')
assert len(_attempts) == 3
_attempts.clear()
_exports = []
_original_show = plt.show
def _capture_show(*args, **kwargs):
    for number in plt.get_fignums():
        ax = plt.figure(number).axes[0]
        _exports.append(dict(
            heights=[p.get_height() for p in ax.patches],
            positions=[p.get_x()+p.get_width()/2 for p in ax.patches],
            annotations=[t.get_text() for t in ax.texts],
            annotation_positions=[t.xy[0] for t in ax.texts],
            ticks=[t.get_text() for t in ax.get_xticklabels()],
            ylim=list(ax.get_ylim()), xlabel=ax.get_xlabel(), ylabel=ax.get_ylabel(),
            legend=[t.get_text() for t in ax.get_legend().get_texts()]))
    return _original_show(*args, **kwargs)
plt.show = _capture_show
'''
    clean.cells.insert(0, nbformat.v4.new_code_cell(guard))
    clean.cells.append(nbformat.v4.new_code_cell('''
from IPython.display import JSON, display
assert not _attempts
display(JSON({'AP614_exports': _exports}))
'''))
    try:
        executed = NotebookClient(clean, timeout=120, kernel_name='python3',
                                  resources={'metadata': {'path': str(ROOT)}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == before
    outputs = [o for c in executed.cells for o in c.get('outputs', [])]
    captures = [o.data['application/json']['AP614_exports'] for o in outputs
                if 'AP614_exports' in o.get('data', {}).get('application/json', {})]
    assert len(captures) == len(captures[0]) == 1
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    return saved, executed, captures[0][0]


@pytest.mark.parametrize('version', [0, 1], ids=['saved', 'clean-kernel'])
def test_displayed_html(replay, version):
    manifest, records, pivot, pooled, by_id, overhead, calls, selected = tables(replay[version])
    assert_agreement(indexed(pooled), indexed(by_id))
    assert_overhead(indexed(overhead))
    provenance = indexed(manifest)
    assert provenance['real_price_usd']['value'] in UNKNOWN
    assert provenance['real_model_repeatability']['value'] in UNKNOWN
    assert len(records.rows) == 18 and len(selected.rows) == 3
    assert all(r['review_status'] == 'not_reviewed' for r in indexed(records).values())
    assert list(indexed(calls).values()) == [dict(n_calls='18', fallback_count='4',
                                                fallback_denominator='18', parse_error_count='4')]


def test_figure_at_display(replay):
    assert_figure(replay[2])


@pytest.mark.parametrize('target', ['pooled', 'by_id', 'strict_total'])
def test_html_negative_controls(replay, target):
    rendered = tables(replay[1])
    pooled, by_id, overhead = map(indexed, rendered[3:6])
    if target == 'strict_total':
        overhead['3']['strict_total'] = '0'
        with pytest.raises(AssertionError):
            assert_overhead(overhead)
    else:
        if target == 'pooled':
            pooled['valid_rating_pairs_denominator']['pooled_value'] = '18'
        else:
            by_id['partial-parse']['valid_rating_pairs_denominator'] = '3'
        with pytest.raises(AssertionError):
            assert_agreement(pooled, by_id)


@pytest.mark.parametrize('field,value', [('heights', 1), ('annotations', '3/3'),
                                        ('annotations', '0/0')])
def test_figure_negative_controls(replay, field, value):
    capture = deepcopy(replay[2])
    capture[field][0] = value
    with pytest.raises(AssertionError):
        assert_figure(capture)
