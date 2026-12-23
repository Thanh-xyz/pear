"""AP414: clean, network-denied AP214 notebook replay and figure semantics."""
import hashlib
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

from examples.nonmonotonic_observation_bias_offline import run_example

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/nonmonotonic_observation_bias_offline.ipynb'


def json_payload(nb):
    return next(o['data']['application/json'] for c in nb.cells
                for o in c.get('outputs', [])
                if 'application/json' in o.get('data', {}))


@pytest.fixture(scope='module')
def executed():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nb.cells.insert(0, nbformat.v4.new_code_cell(
        "import socket, sys\nfrom pathlib import Path\n"
        "def denied(*a, **kw):\n    raise AssertionError('network forbidden')\n"
        "socket.socket.connect = denied\nsocket.socket.connect_ex = denied\n"
        "socket.create_connection = denied\nsocket.getaddrinfo = denied\n"
        "repo = Path.cwd().resolve()\n"
        "def guard(event, args):\n"
        "    if event == 'open' and isinstance(args[0], (str, bytes)):\n"
        "        p = Path(args[0].decode() if isinstance(args[0], bytes) else args[0]).resolve()\n"
        "        if any(p.is_relative_to(repo / d) for d in ('data', 'models')):\n"
        "            raise AssertionError('real data/model access forbidden')\n"
        "sys.addaudithook(guard)\n"))
    nb.cells.append(nbformat.v4.new_code_cell(
        "assert not ({'torch', 'transformers', 'sentence_transformers', 'ollama'} & set(sys.modules))"))
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_clean_replay_saved_json_and_harness(executed):
    saved = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(saved)
    actual = json_payload(executed)
    assert actual == json_payload(saved)
    assert actual['harness'] == run_example()
    assert actual['provenance']['review_status'] == 'not_reviewed'
    assert actual['provenance']['synthetic_only'] is True
    assert actual['provenance']['seed'] is None
    assert actual['provenance']['fixture_sha256'] == run_example()['fixture_hash']
    for path, expected in actual['provenance']['source_sha256'].items():
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == expected
    assert actual['negative_control'] == dict(
        same_helper_input_payload=True, same_helper_output=True,
        baseline_oracle_local_pro_rate=.25, alternate_oracle_local_pro_rate=0)
    for nb in (saved, executed):
        cells = [c for c in nb.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in cells)
        outputs = [o for c in cells for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
        assert sum('text/html' in o.get('data', {}) for o in outputs) >= 5


def test_tables_negative_control_and_axes(monkeypatch):
    import matplotlib
    matplotlib.use('Agg')
    import socket

    def denied(*a, **kw):
        raise AssertionError('network forbidden')

    monkeypatch.setattr(socket.socket, 'connect', denied)
    monkeypatch.setattr(socket, 'create_connection', denied)
    ns = {}
    for cell in nbformat.read(NOTEBOOK, as_version=4).cells:
        if cell.cell_type == 'code':
            exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    assert len(ns['truth']) == 8
    assert len(ns['masks_table']) == 24
    assert len(ns['metrics']) == 9
    lp = ns['local_pro'].set_index('policy')
    assert lp['observed_pairs'].to_dict() == dict(complete=8, cascade=2, no_pro=0)
    assert lp['findings'].to_dict() == dict(complete=2, cascade=0, no_pro=0)
    assert ns['pd'].isna(lp.loc['no_pro', 'observed_pair_rate'])
    assert ns['baseline_payload'] == ns['alternate_payload']
    assert ns['report'] == ns['report_before'] == run_example()
    for result in ns['report']['results'].values():
        assert all(c['review_status'] == 'not_reviewed' for c in result['packet']['cases'])
    ax = ns['ax']
    assert ax.get_ylim() == (0, 1)
    assert 'Observation policy' in ax.get_xlabel()
    assert '[fraction, 0–1]' in ax.get_ylabel()
    assert len(ax.get_legend().get_texts()) == 2
    assert [bar.get_height() for bar in ax.patches] == [.25, 0, .25, .25, .25]
    assert any('NA: 0 pairs' in t.get_text() for t in ax.texts)
    ns['plt'].close('all')
