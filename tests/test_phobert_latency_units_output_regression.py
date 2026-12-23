"""AP613: assert rendered HTML and export-time artists, not kernel variables.

All execution artifacts are temporary; the AP272 source remains byte-identical.
No model timing or checkpoint performance claim is made by these tests.
"""
from copy import deepcopy
import base64
import hashlib
from html.parser import HTMLParser
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/phobert_latency_units_offline.ipynb'


class TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        elif tag in ('td', 'th'):
            self.cell = ''

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.cell is not None:
            self.row.append(self.cell.strip())
            self.cell = None
        elif tag == 'tr':
            self.rows.append(self.row)


def displayed_tables(notebook):
    tables = {}
    for cell in notebook.cells:
        for output in cell.get('outputs', []):
            html = output.get('data', {}).get('text/html')
            if not html:
                continue
            parser = TableParser()
            parser.feed(html)
            header, *body = parser.rows
            assert len(header) == len(set(header))
            assert all(len(row) == len(header) for row in body)
            columns = frozenset(header[1:])
            assert columns not in tables
            tables[columns] = [dict(zip(header[1:], row[1:])) for row in body]
    assert len(tables) == 3
    return tables


def table(tables, column):
    matches = [rows for columns, rows in tables.items() if column in columns]
    assert len(matches) == 1
    return matches[0]


def assert_cold(rows, steady):
    keyed = {(int(r['warmup_requests']), r['phase']): r for r in rows}
    assert len(keyed) == len(rows) == 12
    for warmup in (0, 2):
        for phase, value, denominator in (
            ('loader component', 120, 1), ('first inference component', 17, 1),
            ('cold request total', 137, 1),
            ('excluded warmup total', 20 if warmup else 0, warmup),
            ('steady mean', 10, 5), ('reuse mean', 9, 3),
        ):
            row = keyed[warmup, phase]
            assert float(row['synthetic_ms']) == pytest.approx(value)
            assert int(row['n_requests']) == denominator
    keyed_steady = {int(r['warmup_requests']): r for r in steady}
    assert len(steady) == len(keyed_steady) == 2
    for warmup in (0, 2):
        row = keyed_steady[warmup]
        assert int(row['n']) == 5
        for metric, value in [('mean_ms', 10), ('p50_ms', 10), ('p95_ms', 13.6)]:
            assert float(row[metric]) == pytest.approx(value)


def assert_batch(rows, scenarios):
    keyed = {int(r['batch_size']): r for r in rows}
    assert len(rows) == len(keyed) == 3
    for size, elapsed, dispatches, scenario in zip((1, 2, 4), (40, 28, 22), (5, 3, 2), scenarios):
        row = keyed[size]
        assert scenario['batch_size'] == size
        assert float(row['batch_elapsed_ms']) == scenario['batch_elapsed_ms'] == elapsed
        assert int(row['dispatch_count']) == scenario['dispatch_count'] == dispatches
        assert int(row['n_questions']) == scenario['n_questions'] == 5
        # HTML displays six decimal places; do not demand hidden float precision.
        for field, value in [('amortized_ms_per_question', elapsed / 5),
                             ('throughput_questions_per_s', 5000 / elapsed)]:
            assert float(row[field]) == pytest.approx(value, abs=5e-7, rel=0)
            assert scenario[field] == pytest.approx(value)
        assert row['request_latency_quantiles'] == 'None'
        assert scenario['request_latency_quantiles'] is None


def assert_export(capture, batch_rows):
    assert len(capture['axes']) == 4
    assert capture['warning'] == 'SYNTHETIC ONLY — not checkpoint CPU measurements'
    assert len({ax['ylabel'] for ax in capture['axes']}) == 4
    for ax in capture['axes']:
        assert ax['ylim'][0] == 0
        assert ax['xlabel'] and ax['legend']
    for ax, metric, unit in zip(capture['axes'][1:],
            ('batch_elapsed_ms', 'amortized_ms_per_question', 'throughput_questions_per_s'),
            ('Synthetic ms / 5-question invocation', 'Synthetic ms / question (amortized)',
             'Synthetic questions / second')):
        assert ax['ylabel'] == unit
        assert ax['title'] == metric.replace('_', ' ')
        assert ax['legend'] == ['n=5 questions per invocation']
        assert set(ax['ticks']) == {'1', '2', '4'}
        displayed = {r['batch_size']: float(r[metric]) for r in batch_rows}
        assert ax['heights'] == pytest.approx([displayed[t] for t in ax['ticks']], abs=5e-7, rel=0)


@pytest.fixture(scope='module')
def replay(tmp_path_factory):
    before = NOTEBOOK.read_bytes()
    saved = nbformat.reads(before.decode(), as_version=4)
    clean = deepcopy(saved)
    for cell in clean.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    work = tmp_path_factory.mktemp('ap613')
    for name in ('examples', 'src'):
        (work / name).symlink_to(ROOT / name, target_is_directory=True)
    guard = '''
import sys, os, tempfile, builtins, socket, hashlib
from pathlib import Path
sys.dont_write_bytecode = True
tempfile.tempdir = str(Path.cwd())
os.environ['MPLCONFIGDIR'] = str(Path.cwd() / 'mpl')
from unittest.mock import patch
_ap613_attempts = []
def _ap613_block(*args, **kwargs):
    _ap613_attempts.append('forbidden')
    raise AssertionError('AP613 offline boundary')
_ap613_import = builtins.__import__
def _ap613_guard(name, *args, **kwargs):
    if name.split('.')[0] in {'torch', 'transformers', 'onnxruntime', 'huggingface_hub', 'pyvi'}:
        _ap613_block()
    return _ap613_import(name, *args, **kwargs)
_ap613_patches = [patch.object(builtins, '__import__', _ap613_guard)]
_ap613_patches += [patch.object(socket, n, _ap613_block) for n in
    ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex')]
_ap613_patches += [patch.object(socket.socket, n, _ap613_block) for n in
    ('connect', 'connect_ex', 'sendto')]
for _p in _ap613_patches:
    _p.start()
for _probe in (lambda: socket.create_connection(('example.invalid', 443)),
               lambda: socket.getaddrinfo('example.invalid', 443),
               lambda: __import__('torch'), lambda: __import__('transformers'),
               lambda: __import__('onnxruntime'), lambda: __import__('huggingface_hub'),
               lambda: __import__('pyvi')):
    try:
        _probe()
    except AssertionError:
        pass
    else:
        raise AssertionError('guard failed open')
assert len(_ap613_attempts) == 7
_ap613_attempts.clear()
import matplotlib
get_ipython().run_line_magic('matplotlib', 'inline')
from matplotlib.backend_bases import FigureCanvasBase
_ap613_exports = []
_ap613_print = FigureCanvasBase.print_figure
def _ap613_capture(self, target, *args, **kwargs):
    result = _ap613_print(self, target, *args, **kwargs)
    _ap613_exports.append(dict(warning=self.figure._suptitle.get_text(), axes=[dict(
        heights=[p.get_height() for p in ax.patches],
        ticks=[t.get_text() for t in ax.get_xticklabels()],
        xlabel=ax.get_xlabel(), ylabel=ax.get_ylabel(), title=ax.get_title(),
        ylim=list(ax.get_ylim()), legend=[t.get_text() for t in ax.get_legend().get_texts()]
    ) for ax in self.figure.axes], png_sha256=hashlib.sha256(target.getvalue()).hexdigest()))
    return result
FigureCanvasBase.print_figure = _ap613_capture
'''
    clean.cells.insert(0, nbformat.v4.new_code_cell(guard))
    clean.cells.append(nbformat.v4.new_code_cell('''
from IPython.display import JSON
assert not _ap613_attempts
assert cold_result['checkpoint_cpu_latency_ms'] is None
assert batch_result['checkpoint_cpu_latency_ms'] is None
assert provenance['model_inference_measured'] is False
assert provenance['synthetic_only'] is True
display(JSON({'AP613_exports': _ap613_exports, 'provenance': provenance,
              'batch_result': batch_result}))
FigureCanvasBase.print_figure = _ap613_print
for _p in reversed(_ap613_patches):
    _p.stop()
'''))
    try:
        executed = NotebookClient(clean, timeout=120, kernel_name='python3',
            resources={'metadata': {'path': str(work)}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == before
    outputs = [o for c in executed.cells for o in c.get('outputs', [])]
    reports = [o.data['application/json'] for o in outputs
               if 'AP613_exports' in o.get('data', {}).get('application/json', {})]
    assert len(reports) == 1
    report = reports[0]
    assert len(report['AP613_exports']) == 1
    capture = report['AP613_exports'][0]
    pngs = [base64.b64decode(o.data['image/png']) for o in outputs
            if 'image/png' in o.get('data', {})]
    assert len(pngs) == 1
    assert hashlib.sha256(pngs[0]).hexdigest() == capture['png_sha256']
    return saved, executed, capture, report


@pytest.mark.parametrize('version', [0, 1], ids=['saved', 'clean-kernel'])
def test_displayed_html(replay, version):
    tables = displayed_tables(replay[version])
    assert_cold(table(tables, 'phase'), table(tables, 'mean_ms'))
    assert_batch(table(tables, 'batch_size'), replay[3]['batch_result']['scenarios'])
    # The visible provenance stream, not just hidden variables, preserves nulls.
    streams = ''.join(o.get('text', '') for c in replay[version].cells
                      for o in c.get('outputs', []) if o.output_type == 'stream')
    import json
    provenance = json.loads(streams)
    assert provenance['checkpoint_cpu_latency_ms'] is None
    assert provenance['model_inference_measured'] is False
    assert provenance['synthetic_only'] is True


def test_export_artists_match_displayed_table(replay):
    assert_export(replay[2], table(displayed_tables(replay[1]), 'batch_size'))


@pytest.mark.parametrize('mutation', ['elapsed', 'denominator', 'throughput-label'])
def test_negative_controls(replay, mutation):
    tables = displayed_tables(replay[1])
    batch = table(tables, 'batch_size')
    capture = deepcopy(replay[2])
    with pytest.raises(AssertionError):
        if mutation == 'elapsed':
            batch[0]['batch_elapsed_ms'] = '41'
            assert_batch(batch, replay[3]['batch_result']['scenarios'])
        elif mutation == 'denominator':
            cold = table(tables, 'phase')
            next(r for r in cold if r['phase'] == 'steady mean')['n_requests'] = '7'
            assert_cold(cold, table(tables, 'mean_ms'))
        else:
            capture['axes'][3]['ylabel'] = 'Synthetic request latency (ms)'
            assert_export(capture, batch)
