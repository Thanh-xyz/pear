"""Check fresh-kernel HTML and saved output against exact feed fixture values."""
import builtins
from html.parser import HTMLParser
from pathlib import Path
import socket
import sys

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

from notebooks.phobert_dtype_rehearsal_view import FIXTURE_HASH, reconcile, run_rehearsal

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/phobert_dtype_rehearsal_offline.ipynb'


def tables(notebook):
    class Parser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.rows, self.row, self.text = [], [], None

        def handle_starttag(self, tag, attrs):
            if tag == 'tr':
                self.row = []
            if tag in ('td', 'th'):
                self.text = ''

        def handle_data(self, data):
            if self.text is not None:
                self.text += data

        def handle_endtag(self, tag):
            if tag in ('td', 'th'):
                self.row.append(self.text.strip())
                self.text = None
            if tag == 'tr':
                self.rows.append(self.row)

    result = []
    for cell in notebook.cells:
        for output in cell.get('outputs', []):
            assert output.output_type != 'error'
            html = output.get('data', {}).get('text/html')
            if html:
                parser = Parser()
                parser.feed(html)
                result.append(pd.DataFrame([row[1:] for row in parser.rows[1:]],
                                           columns=parser.rows[0][1:]))
    assert len(result) == 2
    return result


def identities():
    return (builtins.__import__, socket.socket.connect, socket.socket.connect_ex,
            socket.create_connection, socket.getaddrinfo,
            *(sys.modules.get(n) for n in ('onnxruntime', 'transformers')))


def test_real_router_ledger_and_restoration():
    before = identities()
    outcomes, feeds = run_rehearsal()
    assert identities() == before
    assert reconcile(outcomes, feeds)
    assert len(outcomes) == 7 and len(feeds) == 12
    assert len(FIXTURE_HASH) == 64


@pytest.mark.parametrize('column,value', [('feed_dtype', 'int16'), ('values', '[[0, 999]]')])
def test_negative_control(column, value):
    outcomes, feeds = run_rehearsal()
    feeds.loc[0, column] = value
    with pytest.raises(AssertionError):
        reconcile(outcomes, feeds)


def test_saved_and_fresh_kernel_html():
    saved = nbformat.read(NOTEBOOK, as_version=4)
    assert all(c.execution_count is not None for c in saved.cells if c.cell_type == 'code')
    saved_tables = tables(saved)
    assert reconcile(*saved_tables)
    fresh = nbformat.read(NOTEBOOK, as_version=4)
    # Check network guard inside the kernel as well as patch restoration.
    fresh.cells.append(nbformat.v4.new_code_cell(
        "from notebooks.phobert_dtype_rehearsal_view import _blocked\n"
        "try:\n    _blocked()\nexcept AssertionError:\n    pass\nelse:\n    raise AssertionError('guard failed')\n"
        "import socket, builtins, sys\n"
        "assert builtins.__import__.__module__ == 'builtins'\n"
        "assert socket.create_connection.__module__ == 'socket'\n"
        "assert all(sys.modules.get(n) is None for n in ('onnxruntime', 'transformers'))\n"))
    executed = NotebookClient(fresh, timeout=120, kernel_name='python3',
                              resources={'metadata': {'path': str(ROOT)}}).execute()
    actual = tables(executed)
    assert reconcile(*actual)
    for left, right in zip(saved_tables, actual):
        pd.testing.assert_frame_equal(left, right)
    text = ''.join(o.get('text', '') for c in executed.cells for o in c.get('outputs', []))
    assert FIXTURE_HASH in text and 'RECONCILED' in text
