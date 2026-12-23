"""AP599: validate displayed, saved and clean-kernel synthetic parity witnesses."""
import ast
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path
import sys

import nbformat
from nbclient import NotebookClient
from jupyter_client import KernelManager
import numpy as np
import pandas as pd
import pytest

from notebooks import phobert_backend_decision_parity_view as view

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/phobert_backend_decision_parity_offline.ipynb"

GUARD = '''
import sys
import socket
class RejectBackends:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch', 'transformers', 'onnxruntime', 'pyvi'}:
            raise AssertionError('AP599 forbidden backend: ' + fullname)
assert not ({'torch', 'transformers', 'onnxruntime', 'pyvi'} & set(sys.modules))
sys.meta_path.insert(0, RejectBackends())
def reject_network(event, args):
    if event in {'socket.connect', 'socket.getaddrinfo', 'socket.sendto'}:
        raise AssertionError('AP599 forbidden network: ' + event)
sys.addaudithook(reject_network)
# Prove the guard is active before executing any notebook source.
for module in ('torch', 'transformers', 'onnxruntime', 'pyvi'):
    try:
        __import__(module)
    except AssertionError:
        pass
    else:
        raise AssertionError('backend guard inactive')
try:
    socket.create_connection(('127.0.0.1', 9))
except AssertionError:
    pass
else:
    raise AssertionError('network guard inactive')
'''


def execute_clean(saved):
    """Use the repo interpreter, no saved state, and guards inside the new kernel."""
    clean = deepcopy(saved)
    for cell in clean.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    clean.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    km = KernelManager(kernel_name='python3')
    km.kernel_spec.argv = [sys.executable, '-m', 'ipykernel_launcher',
                           '-f', '{connection_file}']
    try:
        executed = NotebookClient(clean, km=km, timeout=120,
                                  resources={'metadata': {'path': str(ROOT)}}).execute()
    finally:
        if km.has_kernel:
            km.shutdown_kernel(now=True)
    executed.cells.pop(0)  # The test-only guard is not notebook presentation.
    return executed


class TableParser(HTMLParser):
    """Read the actual pandas HTML without an optional lxml dependency."""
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

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.cell is not None:
            self.row.append(self.cell.strip())
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def displayed(notebook):
    metadata, tables = [], {}
    for cell in notebook.cells:
        if cell.cell_type != 'code':
            continue
        assert cell.execution_count is not None, 'unexecuted cell'
        for output in cell.outputs:
            assert output.output_type != 'error'
            data = output.get('data', {})
            if 'text/html' in data:
                parser = TableParser()
                parser.feed(data['text/html'])
                header = parser.rows[0]
                if 'tier_A' in header:
                    name = 'decisions'
                elif 'score_tier' in header:
                    name = 'scores'
                elif 'id_pairs' in header:
                    name = 'summary'
                else:
                    raise AssertionError(header)
                assert name not in tables, 'duplicate display'
                # Pandas renders the index as the first cell. Summary also has
                # a separate index-name header row; only full-width rows count.
                rows = [r for r in parser.rows[1:]
                        if len(r) == len(header) and r[0] != 'stratum']
                if name == 'summary':
                    header[0] = 'stratum'
                    tables[name] = pd.DataFrame(rows, columns=header)
                else:
                    tables[name] = pd.DataFrame([r[1:] for r in rows],
                                                columns=header[1:])
            elif 'text/plain' in data:
                value = ast.literal_eval(data['text/plain'])
                assert isinstance(value, dict)
                metadata.append(value)
    assert len(metadata) == 1
    assert set(tables) == {'decisions', 'scores', 'summary'}
    return metadata[0], tables


def keyed_actual(actual, expected, keys):
    assert list(actual.columns) == list(expected.columns)
    assert not actual.duplicated(keys).any()
    actual = actual.copy()
    for column, dtype in expected.dtypes.items():
        if pd.api.types.is_bool_dtype(dtype):
            assert set(actual[column]) <= {'True', 'False'}
            actual[column] = actual[column].map({'True': True, 'False': False})
        else:
            actual[column] = actual[column].astype(dtype)
    actual = actual.set_index(keys).sort_index()
    expected = expected.set_index(keys).sort_index()
    pd.testing.assert_frame_equal(actual, expected, check_exact=False,
                                  atol=5.1e-11, rtol=0)
    return actual


def assert_outputs(notebook):
    metadata, tables = displayed(notebook)
    expected = view.run_demo()
    assert metadata == expected['metadata']
    assert (metadata['decision_denominator'], metadata['probability_pair_denominator'],
            metadata['numeric_parity_count'], metadata['decision_parity_count']) == (5, 15, 5, 3)
    assert metadata['model_inference_measured'] is False
    assert metadata['quantization_measured'] is False
    assert metadata['accuracy'] is None and metadata['checkpoint_latency_ms'] is None
    decisions = keyed_actual(tables['decisions'], expected['decisions'], ['id'])
    scores = keyed_actual(tables['scores'], expected['scores'], ['id', 'backend', 'score_tier'])
    summary = pd.DataFrame({'stratum': ['far', 'near'], 'id_pairs': [3, 2],
                            'numeric_matches': [3, 2], 'decision_matches': [3, 0]})
    keyed_actual(tables['summary'], summary, ['stratum'])
    assert len(decisions) == 5 and len(scores) == 30
    assert len(scores.reset_index().groupby(['id', 'score_tier'])) == 15
    assert decisions.loc['near-local', ['tier_A', 'tier_B']].tolist() == [0, 1]
    assert decisions.loc['near-flash', ['tier_A', 'tier_B']].tolist() == [1, 2]
    assert decisions.numeric_parity.sum() == 5
    assert decisions.decision_parity.sum() == 3
    assert not decisions.query("stratum == 'near'").decision_parity.any()
    assert decisions.query("stratum == 'far'").decision_parity.all()
    assert set(decisions.review_status) == {'not_reviewed'}
    np.testing.assert_allclose(scores.signed_margin, scores.probability - .5,
                               atol=1.1e-10, rtol=0)
    np.testing.assert_allclose(scores.abs_margin, scores.signed_margin.abs(),
                               atol=1.1e-10, rtol=0)


@pytest.fixture(scope='module')
def saved():
    return nbformat.read(NOTEBOOK, as_version=4)


def test_saved_display_outputs(saved):
    assert_outputs(saved)


def test_clean_kernel_display_outputs(saved):
    assert_outputs(execute_clean(saved))


@pytest.mark.parametrize('mutation', ['tier', 'summary_denominator'])
def test_corrupted_display_is_rejected(saved, mutation):
    corrupted = deepcopy(saved)
    changed = False
    for cell in corrupted.cells:
        for output in cell.get('outputs', []):
            data = output.get('data', {})
            html = data.get('text/html', '')
            if mutation == 'tier' and 'tier_A' in html:
                # near-local tier_A is the first integer tier 0 in the table.
                assert '<td>0</td>' in html
                data['text/html'] = html.replace('<td>0</td>', '<td>2</td>', 1)
                changed = True
            elif mutation == 'summary_denominator' and 'id_pairs' in html:
                assert '<td>3</td>' in html
                data['text/html'] = html.replace('<td>3</td>', '<td>4</td>', 1)
                changed = True
    assert changed, 'negative control must alter an actual display'
    with pytest.raises(AssertionError):
        assert_outputs(corrupted)
