"""AP248: exact semantic comparisons for notebooks 74/75, not image hashes."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys

import nbformat
from nbclient import NotebookClient
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpecManager


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOKS = (
    '74_calibration_source_coverage_offline.ipynb',
    '75_simulation_reconciliation_offline.ipynb',
)

# Explicit contracts: no recursive removal of keys named time/latency/cost.
# Tables are serialized before the notebook's presentation rounding.
EXTRACT = {
    NOTEBOOKS[0]: """
payload = {
    'fixture': fixture, 'fixture_sha256': fixture_sha256,
    'reliability': reliability, 'metadata': metadata,
    'tables': {name: globals()[name].astype(object).where(
        pd.notna(globals()[name]), None).to_dict(orient='split')
        for name in ('frame', 'metrics_table', 'strata_table', 'aggregate_table')},
}
""",
    NOTEBOOKS[1]: """
payload = {
    'simulation': simulation, 'execution': execution,
    'provenance': provenance, 'result': result, 'metric_rows': metric_rows,
    'coverage_pct': coverage_pct,
}
""",
}


def normalize_semantics(payload):
    """Validate strict JSON and detach values; retain every metric, null and row.

    Runtime metadata is excluded by the extraction allowlist, not by fuzzy
    filtering or rounding. JSON number conversion uses Python's full precision.
    """
    return json.loads(json.dumps(payload, allow_nan=False, sort_keys=True))


def assert_semantically_equal(left, right):
    if normalize_semantics(left) != normalize_semantics(right):
        raise AssertionError('Notebook semantic results differ')


def assert_no_errors(notebook):
    errors = [output for cell in notebook.cells if cell.cell_type == 'code'
              for output in cell.get('outputs', []) if output.output_type == 'error']
    if errors:
        raise AssertionError('Notebook contains error output')


def execute_semantics(name, workdir):
    """Execute one supported notebook in a NEW venv kernel; write only in workdir.

    The temporary eval symlink supplies only evaluator source files, not data.
    The two notebook sources are left unchanged; setup/export cells exist only
    in the temporary execution copy. Jupyter's loopback kernel transport is used.
    """
    if name not in EXTRACT:
        raise ValueError('Only notebooks 74 and 75 are supported')
    workdir = Path(workdir).resolve()
    if workdir == ROOT or ROOT in workdir.parents:
        raise ValueError('Execution directory must be outside the repository')
    workdir.mkdir(parents=True, exist_ok=False)
    (workdir / 'eval').symlink_to(ROOT / 'eval', target_is_directory=True)
    kernels = workdir / 'kernels'
    specdir = kernels / 'ap248'
    specdir.mkdir(parents=True)
    (specdir / 'kernel.json').write_text(json.dumps({
        'argv': [sys.executable, '-m', 'ipykernel_launcher', '-f', '{connection_file}'],
        'display_name': 'AP248 offline', 'language': 'python',
    }), encoding='utf-8')
    notebook = copy.deepcopy(nbformat.read(ROOT / 'notebooks' / name, as_version=4))
    for cell in notebook.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    setup = f"""
import sys, socket, os
sys.path.insert(0, {str(ROOT)!r})
os.environ['MPLBACKEND'] = 'Agg'
os.environ['MPLCONFIGDIR'] = {str(workdir / 'mplconfig')!r}
AP169_OUTPUT_ROOT = {str(workdir / 'artifacts')!r}
def _deny_network(*args, **kwargs):
    raise AssertionError('External network access forbidden in AP248')
socket.create_connection = _deny_network
socket.socket.connect = _deny_network
socket.socket.connect_ex = _deny_network
socket.getaddrinfo = _deny_network
"""
    notebook.cells.insert(0, nbformat.v4.new_code_cell(setup))
    export = EXTRACT[name] + "\nPath('semantic.json').write_text(json.dumps(payload, allow_nan=False, sort_keys=True), encoding='utf-8')"
    notebook.cells.append(nbformat.v4.new_code_cell(export))
    manager = KernelManager(kernel_name='ap248', kernel_spec_manager=KernelSpecManager(
        kernel_dirs=[str(kernels)]))
    client = NotebookClient(notebook, km=manager, timeout=180, allow_errors=False,
                            resources={'metadata': {'path': str(workdir)}})
    try:
        client.execute(cwd=str(workdir))
    finally:
        if manager.has_kernel:
            manager.shutdown_kernel(now=True)
        if client.kc is not None:
            client.kc.stop_channels()
    assert_no_errors(notebook)
    nbformat.write(notebook, workdir / name)
    return normalize_semantics(json.loads((workdir / 'semantic.json').read_text()))
