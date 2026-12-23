from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

from notebooks.week7_artifact_walkthrough_view import collect, verify

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/week7_artifact_walkthrough_offline.ipynb'


@pytest.fixture(scope='module')
def out(tmp_path_factory):
    return collect(tmp_path_factory.mktemp('week7-walkthrough'))


@pytest.mark.parametrize('mutation', ['hash', 'count'])
def test_corruption_is_caught(out, mutation):
    path = out / 'manifest.json'
    raw = path.read_bytes()
    altered = deepcopy(json.loads(raw))
    if mutation == 'hash':
        altered['artifacts']['confusion_matrix_csv']['sha256'] = '0' * 64
    else:
        altered['n_eval_rows'] += 1
    try:
        path.write_text(json.dumps(altered))
        with pytest.raises(AssertionError):
            verify(out)
    finally:
        path.write_bytes(raw)
    verify(out)


def test_clean_kernel_serialized_html_and_pngs(tmp_path):
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    guard = nbformat.v4.new_code_cell('''import socket
def denied(*args, **kwargs):
    raise AssertionError('AP694 forbids network')
for name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    setattr(socket.socket, name, denied)
for name in ('create_connection', 'getaddrinfo', 'gethostbyname'):
    setattr(socket, name, denied)
''')
    nb.cells.insert(0, guard)
    setup = next(c for c in nb.cells if c.cell_type == 'code' and 'new_report_run' in c.source)
    # Imports/kernel cwd use the repo, but generated artifacts and their display
    # paths belong to the same isolated test workspace (outside the repo).
    for snippet in ('root=ROOT)', 'OUT = collect(run.artifact_dir)', 'OUT.relative_to(ROOT)'):
        assert snippet in setup.source
    workspace = f'Path({str(tmp_path)!r})'
    setup.source = setup.source.replace('root=ROOT)', f'root={workspace})')
    setup.source = setup.source.replace('OUT = collect(run.artifact_dir)',
                                        f'OUT = collect({workspace})')
    setup.source = setup.source.replace('OUT.relative_to(ROOT)',
                                        f'OUT.relative_to({workspace})')
    nb.cells.append(nbformat.v4.new_code_cell('''
import pandas as pd
pd.testing.assert_frame_equal(confusion_matrix, pd.read_csv(OUT / 'confusion_matrix.csv', index_col=0))
pd.testing.assert_frame_equal(route_errors_by_source, pd.read_csv(OUT / 'route_errors_by_source.csv'))
assert inventory.type.value_counts()['csv'] == 13
assert inventory.type.value_counts()['png'] == 6
assert review_packets.human_reviewed_rows.sum() == 0
assert review_packets.selected_rows.sum() > 0
'''))
    executed = NotebookClient(nb, timeout=180, kernel_name='python3',
                             resources={'metadata': {'path': str(ROOT)}}).execute()
    outputs = [o for c in executed.cells if c.cell_type == 'code' for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    html = [o.data['text/html'] for o in outputs if 'text/html' in o.get('data', {})]
    assert len(html) == 5
    manifest, inventory, scope, cm, sources, packets = verify(tmp_path / 'orchestrator')
    for rendered, frame in zip(html, [scope, inventory, cm, sources, packets]):
        assert rendered == frame._repr_html_()
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 6
    assert manifest['dataset_sha256'] == sha256((tmp_path / 'bundle/synthetic_dataset.jsonl').read_bytes()).hexdigest()
