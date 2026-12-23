"""AP696: real fresh-kernel offline execution and saved HTML evidence."""
from copy import deepcopy
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/portable_presentation_bundle_offline.ipynb'
NETWORK_GUARD = """
import socket
import subprocess
def denied(*args, **kwargs):
    raise AssertionError('AP696: network and subprocess calls are forbidden')
socket.socket.connect = denied
socket.socket.connect_ex = denied
socket.create_connection = denied
socket.getaddrinfo = denied
subprocess.run = denied
subprocess.Popen = denied
"""


@pytest.fixture(scope='module')
def notebooks():
    saved = nbformat.read(NOTEBOOK, as_version=4)
    guarded = deepcopy(saved)
    guarded.cells.insert(0, nbformat.v4.new_code_cell(NETWORK_GUARD))
    executed = NotebookClient(
        guarded, timeout=120, kernel_name='python3',
        resources={'metadata': {'path': str(ROOT / 'notebooks')}}).execute()
    return saved, executed


def test_clean_kernel_and_saved_html(notebooks):
    for notebook in notebooks:
        code = [c for c in notebook.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in code)
        outputs = [o for c in code for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        html = [o['data']['text/html'] for o in outputs if 'text/html' in o.get('data', {})]
        assert len(html) == 3
        assert all('<table' in table and '<caption>' in table for table in html)
        assert all(name in html[0] for name in ('README.md', 'docs/guide.md', 'data/examples.json', 'manifest.json'))
        assert all(column in html[0] for column in ('sha256_before', 'sha256_after', 'byte_parity', 'size_bytes'))
        # Full digest evidence must survive HTML rendering, not just exist in memory.
        import re
        hashes = re.findall(r'>\s*([0-9a-f]{64})\s*<', html[0])
        assert len(hashes) == 8
        assert all(hashes[i] == hashes[i + 1] for i in range(0, 8, 2))
        assert all(word in html[1] for word in ('payload files', 'links in 2 Markdown documents', 'OK', 'PASS'))
        assert all(word in html[2] for word in ('tamper', 'missing', 'broken_link', 'MISMATCH', 'MISSING', 'FAIL'))


def test_negative_controls_and_relocation_summary(notebooks):
    summaries = []
    for notebook in notebooks:
        text = ''.join(o.get('text', '') for c in notebook.cells if c.cell_type == 'code' for o in c.outputs)
        summary = next(json.loads(line) for line in text.splitlines() if line.startswith('{"byte_parity_files"'))
        assert summary == {
            'inventory_files': 4, 'byte_parity_files': 4,
            'payload_files_checked': 3, 'internal_links_checked': 5,
            'synthetic_records': 2, 'negative_statuses': ['MISMATCH', 'MISSING', 'FAIL'],
            'explicit_root_unrelated_cwd': True, 'review_status': 'not_reviewed'}
        summaries.append(summary)
    assert summaries[0] == summaries[1]


def test_scope_language_and_shared_apis():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    text = '\n'.join(c.source for c in notebook.cells)
    assert 'from examples.portable_presentation_bundle_offline import create_bundle, read_bundle' in text
    assert 'from scripts.check_offline_artifact_bundle import validate_bundle' in text
    assert 'from scripts.check_document_links import check_document_links' in text
    for term in ('Authenticity', 'Integrity', 'không chứng nhận nguồn gốc', 'không nằm trong bundle', 'week08:36', 'not_reviewed'):
        assert term in text
