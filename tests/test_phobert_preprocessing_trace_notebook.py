"""AP688: clean offline kernel and actual displayed ID/input/output trace."""
from copy import deepcopy
from html.parser import HTMLParser
import hashlib
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

from examples.phobert_preprocessing_offline import FIXTURES, FORMULAS, run_example

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/phobert_preprocessing_trace_offline.ipynb'
MIME = 'application/vnd.ap688.trace+json'

# Injected into the child kernel, not just patched in the pytest process.
GUARD = '''
import sys, socket
class RejectModelImports:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch', 'transformers', 'pyvi', 'onnxruntime', 'huggingface_hub'}:
            raise AssertionError('forbidden backend import: ' + fullname)
def reject_network(event, args):
    if event in {'socket.connect', 'socket.connect_ex', 'socket.getaddrinfo', 'socket.sendto'}:
        raise AssertionError('Network forbidden: ' + event)
sys.meta_path.insert(0, RejectModelImports())
sys.addaudithook(reject_network)
try:
    socket.create_connection(('127.0.0.1', 9), timeout=0.1)
except AssertionError as error:
    assert 'Network forbidden' in str(error)
else:
    raise AssertionError('kernel network guard inactive')
'''


class TableCells(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.values = []
        self.active = False

    def handle_starttag(self, tag, attrs):
        if tag == 'td':
            self.active = True
            self.values.append('')

    def handle_data(self, data):
        if self.active:
            self.values[-1] += data

    def handle_endtag(self, tag):
        if tag == 'td':
            self.active = False


def table_outputs(notebook):
    return [o['data'] for cell in notebook.cells if cell.cell_type == 'code'
            for o in cell.outputs if MIME in o.get('data', {})]


def assert_trace(data, expected):
    """Check both machine-readable display and the rendered HTML cell text."""
    payload = data[MIME]
    records = payload['records']
    assert len(records) == len(expected)
    for actual, reference in zip(records, expected):
        for key, value in reference.items():
            assert actual[key] == value, (key, actual, reference)
    parser = TableCells()
    parser.feed(data['text/html'])
    assert parser.values == [str(row[key]) for row in records for key in payload['columns']]


@pytest.fixture(scope='module')
def executed():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    for cell in notebook.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    notebook.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    return NotebookClient(notebook, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def expected_records():
    result = run_example(batch_size=2)
    captures = [(i, j, text) for i, batch in enumerate(result['batch_inputs'])
                for j, text in enumerate(batch)]
    records = []
    for index, (fixture, row, capture) in enumerate(zip(FIXTURES, result['rows'], captures)):
        ident, original, _ = fixture
        i, j, text = capture
        records.append(dict(id=ident, original=original, segmented=row['segmented'],
                            formula_witness=FORMULAS[index] if index < len(FORMULAS) else '',
                            batch_index=i, batch_position=j, batch_text=text,
                            p_local=row['probabilities'][0], p_flash=row['probabilities'][1],
                            p_pro=row['probabilities'][2], provenance='synthetic',
                            review_status='not_reviewed'))
    return records


def test_clean_kernel_and_saved_displayed_trace(executed):
    for notebook in (executed, nbformat.read(NOTEBOOK, as_version=4)):
        cells = [c for c in notebook.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in cells)
        assert not any(o.output_type == 'error' for c in cells for o in c.outputs)
        tables = table_outputs(notebook)
        assert len(tables) == 2
        assert_trace(tables[0], expected_records())
        assert_trace(tables[1], expected_records()[:1])
        metadata, = [o['data']['application/json'] for c in cells for o in c.outputs
                     if 'application/json' in o.get('data', {})]
        assert metadata['fixture_sha256'] == run_example()['fixture_sha256']
        assert metadata['row_denominator'] == 7 and metadata['formula_denominator'] == 6
        assert metadata['usage'] is metadata['cost'] is metadata['checkpoint_cpu_latency_ms'] is None
        assert not metadata['tokenization_exercised'] and not metadata['model_inference_measured']
        config = metadata['config']
        assert config['max_length'] == 256 and config['device'] == 'cpu'
        assert config['word_segment'] is True
        canonical = json.dumps(config, ensure_ascii=False, sort_keys=True,
                               separators=(',', ':'), allow_nan=False)
        assert metadata['config_sha256'] == hashlib.sha256(canonical.encode()).hexdigest()
        for row in tables[0][MIME]['records']:
            assert json.loads(row['config_json']) == config
        for path, digest in metadata['source_sha256'].items():
            assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest
        for row, formula in zip(tables[0][MIME]['records'], FORMULAS):
            assert formula in row['original'] and formula in row['batch_text']


@pytest.mark.parametrize('field', ['id', 'segmented'])
def test_negative_control_corrupted_display_is_detected(executed, field):
    corrupt = deepcopy(table_outputs(executed)[0])
    corrupt[MIME]['records'][0][field] += '_CORRUPTED'
    with pytest.raises(AssertionError):
        assert_trace(corrupt, expected_records())


def test_negative_control_html_only_corruption_is_detected(executed):
    corrupt = deepcopy(table_outputs(executed)[0])
    corrupt['text/html'] = corrupt['text/html'].replace('vi-math-01', 'WRONG-ID', 1)
    with pytest.raises(AssertionError):
        assert_trace(corrupt, expected_records())
