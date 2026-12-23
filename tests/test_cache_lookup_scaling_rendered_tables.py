"""Reconcile fresh-kernel HTML/Matplotlib output with that run's raw requests.

No latency expected values from a different run and no machine-speed gates.
"""
from copy import deepcopy
from hashlib import sha256
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import tempfile

import nbformat
from nbclient import NotebookClient
import numpy as np
import pytest

from examples.cache_lookup_scaling_offline import QUERY_TYPES, make_fixture

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/cache_lookup_scaling_offline.ipynb'
MIME = 'application/vnd.ap675.lookup+json'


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
        elif tag == 'tr' and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def records(html):
    parser = TableParser()
    parser.feed(html)
    header, *rows = parser.rows
    return [dict(zip(header[1:], row[1:])) for row in rows]


@pytest.fixture(scope='module')
def rendered(tmp_path_factory):
    base = os.environ.get('AP675_ARTIFACT_DIR')
    if base:
        Path(base).mkdir(parents=True, exist_ok=True)
        out = Path(tempfile.mkdtemp(prefix='kernel-', dir=base))
    else:
        out = tmp_path_factory.mktemp('lookup-rendered')
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    # Kernel-side fail-closed network guard; Jupyter's existing ZMQ transport is
    # not Python socket.connect. No network/model is needed by this notebook.
    nb.cells.insert(0, nbformat.v4.new_code_cell('''
import socket
def _offline_connect(*args, **kwargs):
    raise AssertionError('AP675: network forbidden')
socket.create_connection = _offline_connect
socket.socket.connect = _offline_connect
socket.socket.connect_ex = _offline_connect
'''))
    # Capture artists in the kernel that produced the HTML, not a second exec
    # namespace. This diagnostic cell adds export only, not benchmark logic.
    nb.cells.append(nbformat.v4.new_code_cell('''
_capture = {
    'config': CONFIG,
    'real': real.to_dict(orient='records'),
    'control': control.to_dict(orient='records'),
    'provenance': provenance.to_dict(orient='records'),
    'panels': [{
        'title': ax.get_title(), 'xlabel': ax.get_xlabel(),
        'ylabel': ax.get_ylabel(), 'ylim': list(ax.get_ylim()),
        'legend': [t.get_text() for t in ax.get_legend().texts],
        'lines': [{'label': line.get_label(),
                   'x': line.get_xdata().tolist(),
                   'y': line.get_ydata().tolist()} for line in ax.lines],
    } for ax in axes],
}
display({'application/vnd.ap675.lookup+json': _capture}, raw=True)
'''))
    NotebookClient(nb, timeout=180, kernel_name='python3',
                   resources={'metadata': {'path': str(ROOT)}}).execute()
    nbformat.write(nb, out / 'executed.ipynb')
    outputs = [o for c in nb.cells if c.cell_type == 'code' for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    html = [o.data['text/html'] for o in outputs if 'text/html' in o.get('data', {})]
    payload, = [o.data[MIME] for o in outputs if MIME in o.get('data', {})]
    measured, = [h for h in html if 'p95_ms' in h and 'warmup' in h]
    control, = [h for h in html if 'p95_ms' in h and 'samples_ms' in h]
    assert any('image/png' in o.get('data', {}) for o in outputs)
    (out / 'samples-artists.json').write_text(json.dumps(payload, indent=2, allow_nan=False))
    (out / 'measured.html').write_text(measured)
    (out / 'control.html').write_text(control)
    import base64
    images = [o.data['image/png'] for o in outputs if 'image/png' in o.get('data', {})]
    for i, image in enumerate(images):
        (out / f'figure-{i}.png').write_bytes(base64.b64decode(image))
    return payload, measured, control


def reconcile(payload, measured_html, control_html):
    config = payload['config']
    assert config['sizes'] == [16, 128, 512]
    assert config['warmup'] == 3 and config['repeats'] == 30
    expected = {(s, q) for s in config['sizes'] for q in QUERY_TYPES}
    measured_lookup = None
    for name, html, n in [('real', measured_html, 30), ('control', control_html, 4)]:
        rows = records(html)
        assert len(rows) == len(payload[name]) == 9
        lookup = {(int(r['cache_size']), r['query_type']): r for r in rows}
        assert set(lookup) == expected
        for raw in payload[name]:
            key = raw['cache_size'], raw['query_type']
            row = lookup[key]
            assert len(raw['samples_ms']) == int(row['n']) == n
            samples = np.array(raw['samples_ms'])
            assert np.isfinite(samples).all() and (samples >= 0).all()
            assert raw['scope'] == 'lookup-only' and raw['percentile_method'] == 'linear'
            assert raw['warmup'] == 3 and raw['correctness_checked']
            assert raw['fixture_sha256'] == make_fixture(raw['cache_size'], raw['dimension'], raw['seed'])['hash']
            quantiles = np.percentile(samples, [50, 95], method='linear')
            for column, value in zip(('p50_ms', 'p95_ms'), quantiles):
                assert raw[column] == pytest.approx(value, rel=1e-12, abs=1e-12)
                # Pandas HTML displays six decimal places, not full precision.
                assert float(row[column]) == pytest.approx(value, rel=0, abs=0.00000051)
            if name == 'control':
                assert raw['samples_ms'] == [1., 2., 3., 4.]
                np.testing.assert_allclose(quantiles, [2.5, 3.85])
                assert json.loads(row['samples_ms']) == [1., 2., 3., 4.]
            else:
                assert int(row['warmup']) == 3 and int(row['repeats']) == 30
        if name == 'real':
            measured_lookup = lookup
    assert len(payload['panels']) == 3
    for panel, query in zip(payload['panels'], QUERY_TYPES):
        assert panel['title'] == query
        assert 'entries' in panel['xlabel'] and 'ms' in panel['ylabel']
        assert panel['ylim'][0] == 0
        assert panel['legend'] == ['p50 (linear)', 'p95 (linear)']
        assert len(panel['lines']) == 2
        for line, column in zip(panel['lines'], ('p50_ms', 'p95_ms')):
            assert line['x'] == config['sizes']
            assert line['label'] == column.replace('_ms', ' (linear)')
            for size, y in zip(config['sizes'], line['y']):
                assert y == pytest.approx(float(measured_lookup[size, query][column]), rel=0, abs=0.00000051)
    provenance, = payload['provenance']
    assert 'ms' in provenance['clock'] and 'perf_counter' in provenance['clock']
    for field, path in [('harness_sha256', 'examples/cache_lookup_scaling_offline.py'),
                        ('cache_sha256', 'src/cache.py')]:
        assert provenance[field] == sha256((ROOT / path).read_bytes()).hexdigest()


def test_clean_kernel_rendered_output(rendered):
    reconcile(*rendered)


@pytest.mark.parametrize('mutation', ['p95', 'query_type'])
def test_corrupt_html_rejected(rendered, mutation):
    payload, measured, control = deepcopy(rendered)
    if mutation == 'p95':
        # Edit one displayed p95 cell only, not the raw samples or artists.
        first = records(measured)[0]['p95_ms']
        # p95 can equal p50 after rounding, so locate the column structurally.
        start = measured.index('<tbody>')
        prefix, body = measured[:start], measured[start:]
        cells = body.split('<td>')
        assert first in cells[5]
        cells[5] = cells[5].replace(first, str(float(first) + 10), 1)
        measured = prefix + '<td>'.join(cells)
    else:
        measured = measured.replace('exact_hit', '__swap__').replace('miss', 'exact_hit').replace('__swap__', 'miss')
    with pytest.raises(AssertionError):
        reconcile(payload, measured, control)
