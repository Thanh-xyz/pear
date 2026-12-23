"""AP152: notebook is an offline presentation of the AP071 helper."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import nbformat
import numpy as np
import pandas as pd

from examples.phobert_backend_comparison_offline import BACKENDS, compare_backends, fixture_logits

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/69_phobert_backend_parity_offline.ipynb'


def test_offline_outputs_match_helper_and_artifacts(tmp_path):
    # Fresh process rejects optional backend imports, checkpoint loads and network.
    script = '''
import sys, json
from pathlib import Path
class RejectImports:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch', 'transformers', 'onnxruntime', 'pyvi', 'huggingface_hub'}:
            raise AssertionError(fullname)
def reject_network(event, args):
    if event in {'socket.connect', 'socket.getaddrinfo', 'socket.connect_ex'}:
        raise AssertionError(event)
sys.meta_path.insert(0, RejectImports())
sys.addaudithook(reject_network)
import nbformat
from src.routers.phobert import PhoBERTRouter
def reject(*args, **kwargs):
    raise AssertionError('checkpoint loading forbidden')
PhoBERTRouter._load_local_checkpoint = reject
ns = {'ARTIFACT_ROOT': Path(sys.argv[1])}
nb = nbformat.read(sys.argv[2], as_version=4)
nbformat.validate(nb)
for cell in nb.cells:
    if cell.cell_type == 'code':
        exec(compile(cell.source, sys.argv[2], 'exec'), ns)
for ax in ns['axes']:
    assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
    assert ax.get_ylim()[0] == 0
assert 'SYNTHETIC' in ns['axes'][1].get_title()
'''
    subprocess.run([sys.executable, '-B', '-c', script, str(tmp_path), str(NOTEBOOK)],
                   cwd=ROOT, check=True, capture_output=True, text=True, timeout=90)
    directory, = tmp_path.iterdir()
    observed = json.loads((directory / 'observed.json').read_text())
    expected = compare_backends(fixture_logits())
    for backend in BACKENDS:
        rows = [r for r in observed['details'] if r['scenario'] == 'baseline' and r['backend'] == backend]
        np.testing.assert_array_equal([r['probabilities'] for r in rows], expected['outputs'][backend]['probabilities'])
        assert [r['route'] for r in rows] == expected['outputs'][backend]['routes']
    assert len(observed['details']) == 18
    assert all(r['review_status'] == 'not_reviewed' for r in observed['details'])
    changes = [r for r in observed['details'] if not r['decision_agrees']]
    assert len(changes) == 1
    assert (changes[0]['scenario'], changes[0]['backend'], changes[0]['id']) == ('near_threshold', 'onnx', 'synthetic-001')
    assert (changes[0]['reference_route'], changes[0]['route']) == (1, 0)
    assert 0 < changes[0]['max_abs_probability_error'] < 0.000003
    assert np.isclose(changes[0]['max_abs_logit_error'], .000008)
    for scenario in ('baseline', 'near_threshold'):
        table = pd.DataFrame([r for r in observed['latency'] if r['scenario'] == scenario])
        np.testing.assert_allclose(table.mean_ms, [3, 4, 5])
        np.testing.assert_allclose(table.p50_ms, [3, 4, 5])
        np.testing.assert_allclose(table.p95_ms, [4.8, 5.8, 6.8])
        assert table.n.tolist() == [3, 3, 3]
        assert table.threshold.eq(.5).all()
        assert table.measurement_kind.str.contains('synthetic/injected').all()
        assert table.latency_unit.eq('ms/question').all()
    assert observed['checkpoint_cpu_latency_ms'] is None
    for name, digest in json.loads((directory / 'artifact_manifest.json').read_text()).items():
        assert hashlib.sha256((directory / name).read_bytes()).hexdigest() == digest
    assert (directory / 'synthetic_parity.png').read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
    assert 'SYNTHETIC / INJECTED' in (directory / 'report.md').read_text()


def test_saved_clean_run_and_delegation():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
    code = '\n'.join(c.source for c in cells)
    assert 'compare_backends(callbacks)' in code and 'fixture_logits()' in code
    for forbidden in ('sigmoid(', 'np.exp(', '.route(', 'from_pretrained(', 'torch.hub', 'requests.', 'urllib.'):
        assert forbidden not in code
    outputs = [o for c in cells for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) >= 1
    observed, = [o.data['application/json'] for o in outputs if 'application/json' in o.get('data', {})]
    assert len(observed['details']) == 18
    assert observed['model_inference_measured'] is False
    assert sum(not r['decision_agrees'] for r in observed['details']) == 1
    for path, digest in observed['source_sha256'].items():
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest
