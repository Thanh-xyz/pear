"""AP415: clean offline execution, stored-output parity and plot semantics."""
import hashlib
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

from examples.proxy_pooled_percentiles_offline import run_example

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/proxy_pooled_percentiles_offline.ipynb'

# Injected before any notebook code: deny network and restrict every SQLite open
# to an active AP415 TemporaryDirectory, including read-only connections.
GUARD = """
import socket, sqlite3, tempfile
from pathlib import Path
def denied(*a, **kw):
    raise AssertionError('network forbidden in AP415')
socket.socket.connect = denied
socket.socket.connect_ex = denied
for name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, name, denied)
original_connect = sqlite3.connect
def isolated_connect(database, *a, **kw):
    path = Path(database).resolve()
    assert path.is_relative_to(Path(tempfile.gettempdir()).resolve())
    assert any(p.name.startswith('AP415-pooled-') and p.is_dir() for p in path.parents)
    return original_connect(database, *a, **kw)
sqlite3.connect = isolated_connect
"""


def payload(nb):
    return next(o['data']['application/json'] for c in nb.cells
                for o in c.get('outputs', [])
                if 'application/json' in o.get('data', {}))


@pytest.fixture(scope='module')
def replay():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell(
        "import sys\nassert not ({'torch', 'transformers', 'ollama'} & set(sys.modules))\n"
        "assert len(axes) == 2\n"
        "for ax in axes:\n"
        "    assert ax.get_ylim()[0] == 0\n"
        "    assert '[ms]' in ax.get_ylabel()\n"
        "    assert 'Percentile' in ax.get_xlabel()\n"
        "    assert 'observed/total' in ax.get_title()\n"
        "    assert len(ax.get_legend().texts) == 4\n"
        "assert len(coverage) == 9 and len(comparisons) == 6\n"))
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_clean_kernel_saved_output_parity(replay):
    saved = nbformat.read(NOTEBOOK, as_version=4)
    assert payload(saved) == payload(replay)
    # Styler creates random table IDs: normalize only those, never table values.
    import re
    def outputs(nb):
        data = [dict(o.get('data', {})) for c in nb.cells for o in c.get('outputs', [])]
        for bundle in data:
            if 'text/html' in bundle:
                bundle['text/html'] = re.sub(r'T_[0-9a-f]{5}', 'T_STABLE', bundle['text/html'])
            if 'text/plain' in bundle:
                bundle['text/plain'] = re.sub(r' at 0x[0-9a-f]+', ' at ADDRESS', bundle['text/plain'])
        return data
    assert outputs(saved) == outputs(replay)
    for nb in (saved, replay):
        codes = [c for c in nb.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in codes)
        out = [o for c in codes for o in c.outputs]
        assert not any(o.output_type == 'error' for o in out)
        assert sum('image/png' in o.get('data', {}) for o in out) == 1
        assert sum('text/html' in o.get('data', {}) for o in out) == 2


def test_reference_coverage_nulls_witnesses_and_hashes(replay, tmp_path):
    actual = payload(replay)
    assert actual['results'] == run_example(tmp_path)
    assert actual['provenance']['review_status'] == 'not_reviewed'
    assert actual['provenance']['seed'] is None
    assert actual['usage'] is actual['cost_usd'] is None
    for path, digest in actual['provenance']['source_sha256'].items():
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest
    for case, counts in [('complete', (13, 13)), ('missing', (16, 13)), ('all_missing', (7, 0))]:
        result = actual['results'][case]
        assert (result['pooled']['request_count'], result['pooled']['latency_observed_count']) == counts
        rows = [r for r in actual['coverage'] if r['case'] == case]
        assert len(rows) == 3
        assert rows[-1]['total_requests'] == sum(r['total_requests'] for r in rows[:-1])
        for r in rows:
            assert r['total_requests'] == r['observed_latency_requests'] + r['missing_latency_requests']
        for metric, values in result['comparisons'].items():
            if case == 'all_missing':
                assert all(v is None for v in values.values())
            else:
                expected = 30 if metric.endswith('p50') else 1400
                assert values['pooled'] == pytest.approx(expected, abs=1e-9, rel=0)
                assert values['pooled'] == pytest.approx(values['oracle'], abs=1e-9, rel=0)
                for method in ('batch_mean', 'request_weighted_batch_mean'):
                    assert abs(values[method] - values['pooled']) > 1e-9
    witness = actual['results']['complete']['comparisons']['latency_ms_p95']
    assert witness['batch_mean'] == pytest.approx(1014.5)
    assert witness['request_weighted_batch_mean'] == pytest.approx(1075.076923076923)
    assert 'AP415-pooled-' not in json.dumps(actual, allow_nan=False)
