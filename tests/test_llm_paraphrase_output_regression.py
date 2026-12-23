"""AP603: semantic HTML and PNG-export regression in a fresh offline kernel."""
from copy import deepcopy
from html.parser import HTMLParser
import base64
import hashlib
from io import BytesIO
from pathlib import Path

import nbformat
from nbclient import NotebookClient
from PIL import Image
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/94_llm_paraphrase_stability_offline.ipynb'


class TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        elif tag in ('td', 'th'):
            self.cell = ''

    def handle_data(self, text):
        if self.cell is not None:
            self.cell += text

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.cell is not None:
            self.row.append(self.cell.strip())
            self.cell = None
        elif tag == 'tr':
            self.rows.append(self.row)
            self.row = None


def displayed_tables(nb):
    tables = []
    for cell in nb.cells:
        for output in cell.get('outputs', []):
            html = output.get('data', {}).get('text/html')
            if html:
                parser = TableParser()
                parser.feed(html)
                header, *body = parser.rows
                assert len(header) == len(set(header))
                assert all(len(row) == len(header) for row in body)
                tables.append([dict(zip(header[1:], row[1:])) for row in body])
    assert len(tables) == 9
    return tables


def assert_rates(rows):
    expected = [('difficulty change', 2, 3, 'valid pairs'),
                ('tier change', 1, 3, 'valid pairs'),
                ('fallback', 1, 8, 'all observations')]
    assert len(rows) == 3
    for row, (metric, numerator, denominator, population) in zip(rows, expected):
        assert row['metric'] == metric
        assert int(row['numerator']) == numerator
        assert int(row['denominator']) == denominator
        assert row['population'] == population
        assert float(row['rate']) == pytest.approx(numerator / denominator, abs=5e-7)


def assert_export(capture):
    assert capture['heights'] == pytest.approx([2/3, 1/3, 1/8])
    assert capture['annotations'] == ['2/3 valid pairs', '1/3 valid pairs',
                                       '1/8 all observations']
    assert capture['ticks'] == ['difficulty change', 'tier change', 'fallback']
    assert capture['ylim'] == [0, 1]
    assert capture['xlabel'] and capture['ylabel'] and capture['legend']


@pytest.fixture(scope='module')
def replay():
    before = NOTEBOOK.read_bytes()
    saved = nbformat.reads(before.decode(), as_version=4)
    clean = deepcopy(saved)
    for cell in clean.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    # Patches persist through *all* original cells. Probes prove fail-closed;
    # attempts are subsequently checked even if application code swallows errors.
    guard = '''
import sys, socket, hashlib
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
import matplotlib
matplotlib.use('Agg')
from matplotlib.figure import Figure
from unittest.mock import patch
import src.routers.llm_router as _runtime
_ap603_attempts = []
def _ap603_block(*args, **kwargs):
    _ap603_attempts.append('forbidden IO')
    raise AssertionError('AP603 offline boundary')
_ap603_patches = [patch.object(socket, name, _ap603_block) for name in
    ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex')]
_ap603_patches += [patch.object(socket.socket, name, _ap603_block) for name in
    ('connect', 'connect_ex', 'sendto')]
_ap603_patches += [patch.object(_runtime, '_default_client_factory', _ap603_block)]
for _p in _ap603_patches:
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
assert len(_ap603_attempts) == 3
_ap603_attempts.clear()
_ap603_exports = []
_ap603_savefig = Figure.savefig
def _ap603_capture(self, target, *args, **kwargs):
    result = _ap603_savefig(self, target, *args, **kwargs)
    ax = self.axes[0]
    _ap603_exports.append(dict(
        heights=[p.get_height() for p in ax.patches],
        annotations=[t.get_text() for t in ax.texts],
        ticks=[t.get_text() for t in ax.get_xticklabels()],
        ylim=list(ax.get_ylim()), xlabel=ax.get_xlabel(), ylabel=ax.get_ylabel(),
        legend=[t.get_text() for t in ax.get_legend().get_texts()],
        png_sha256=hashlib.sha256(target.getvalue()).hexdigest()))
    return result
Figure.savefig = _ap603_capture
'''
    clean.cells.insert(0, nbformat.v4.new_code_cell(guard))
    clean.cells.append(nbformat.v4.new_code_cell('''
from IPython.display import JSON, display
assert not _ap603_attempts and not forbidden_attempts
assert metadata['live_calls'] == metadata['solver_calls'] == 0
display(JSON({'AP603_exports': _ap603_exports}))
'''))
    try:
        executed = NotebookClient(clean, timeout=120, kernel_name='python3',
                                  resources={'metadata': {'path': str(ROOT)}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == before
    outputs = [o for c in executed.cells for o in c.get('outputs', [])]
    assert not any(o.output_type == 'error' for o in outputs)
    reports = [o.data['application/json']['AP603_exports'] for o in outputs
               if 'AP603_exports' in o.get('data', {}).get('application/json', {})]
    assert len(reports) == len(reports[0]) == 1
    capture = reports[0][0]
    pngs = [base64.b64decode(o.data['image/png']) for o in outputs
            if 'image/png' in o.get('data', {})]
    assert len(pngs) == 1
    assert hashlib.sha256(pngs[0]).hexdigest() == capture['png_sha256']
    with Image.open(BytesIO(pngs[0])) as image:
        assert image.format == 'PNG' and min(image.size) > 400
        image.verify()
    return saved, executed, capture


@pytest.mark.parametrize('version', [0, 1], ids=['saved', 'clean-kernel'])
def test_html_semantics(replay, version):
    summary, metadata, valid, excluded, fallback, rates, overhead, hashes, records = displayed_tables(replay[version])
    assert summary == [dict(groups='4', rows='8', valid_pairs='3', difficulty_changes='2',
                            tier_changes='1', fallback_rows='1', excluded_pairs='1')]
    assert_rates(rates)
    pairs = {row['group_id']: row for row in valid}
    assert len(valid) == 3 and set(pairs) == {'boundary', 'same-tier', 'stable'}
    for group, changes, difficulties, tiers in (
        ('boundary', ('True', 'True'), ('2', '3'), ('0', '1')),
        ('same-tier', ('True', 'False'), ('1', '2'), ('0', '0')),
        ('stable', ('False', 'False'), ('3', '3'), ('1', '1')),
    ):
        row = pairs[group]
        assert row['valid_pair'] == 'True'
        assert (row['difficulty_changed'], row['tier_changed']) == changes
        assert (row['base_difficulty'], row['paraphrase_difficulty']) == difficulties
        assert (row['base_chosen_tier'], row['paraphrase_chosen_tier']) == tiers
        assert row['base_status'] == row['paraphrase_status'] == 'ok'
        assert row['fallback_rows'] == '0'
    assert len(excluded) == 1
    error = excluded[0]
    assert error['group_id'] == 'error' and error['valid_pair'] == 'False'
    assert error['difficulty_changed'] == error['tier_changed'] == 'None'
    assert error['paraphrase_difficulty'] == 'None'
    assert error['paraphrase_status'] == 'parse_error' and error['fallback_rows'] == '1'
    assert fallback == [dict(group_id='error', variant_id='paraphrase', status='parse_error',
                             difficulty='None', chosen_tier='2', review_status='not_reviewed')]
    assert len(overhead) == 10
    costs = [r for r in overhead if r['measurement'] == 'cost_usd']
    assert len(costs) == 2 and {r['variant_id'] for r in costs} == {'base', 'paraphrase'}
    for row in costs:
        assert row['known_count'] == '0' and row['unknown_count'] == '4'
        assert row['strict_total'] == row['known_subtotal'] == 'None'
        assert row['calls_denominator'] == '4'
    assert len(records) == len(hashes) == 8
    assert all(r['review_status'] == 'not_reviewed' for r in records)
    assert sum(r['valid_pair'] == 'True' for r in records) == 6


def test_png_export_semantics(replay):
    assert_export(replay[2])


@pytest.mark.parametrize('field,value', [('denominator', '8'), ('population', 'all observations')])
def test_html_negative_controls(replay, field, value):
    rows = deepcopy(displayed_tables(replay[1])[5])
    rows[0][field] = value
    with pytest.raises(AssertionError):
        assert_rates(rows)


@pytest.mark.parametrize('field,value', [
    ('annotations', ['2/8 valid pairs', '1/3 valid pairs', '1/8 all observations']),
    ('annotations', ['2/3 all observations', '1/3 valid pairs', '1/8 all observations']),
    ('heights', [2/8, 1/3, 1/8]),
])
def test_png_export_negative_controls(replay, field, value):
    capture = deepcopy(replay[2])
    capture[field] = value
    with pytest.raises(AssertionError):
        assert_export(capture)
