"""AP123: helper metrics, offline execution and saved Run All evidence."""
import builtins
import hashlib
import json
from pathlib import Path
import socket

import nbformat
import pandas as pd
import pytest

from eval.router_comparison import assemble_router_comparison
from eval.simulate import simulate_router
from src.routers.base import ConstantRouter

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/59_router_comparison_coverage_offline.ipynb'


@pytest.fixture(scope='module')
def executed(tmp_path_factory):
    nb = nbformat.read(NOTEBOOK, 4)
    nbformat.validate(nb)
    ns = {'__name__': '__main__', 'ARTIFACT_ROOT': tmp_path_factory.mktemp('ap123')}
    real_import = builtins.__import__

    def guarded(name, *args, **kwargs):
        if name.split('.')[0] in {'requests', 'httpx', 'openai', 'huggingface_hub',
                                  'torch', 'transformers', 'urllib3'}:
            raise AssertionError(f'API/backend forbidden: {name}')
        return real_import(name, *args, **kwargs)

    def denied(*args, **kwargs):
        raise AssertionError('Network forbidden')

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(builtins, '__import__', guarded)
        for target, attr in [(socket.socket, 'connect'), (socket.socket, 'connect_ex'),
                             (socket, 'create_connection'), (socket, 'getaddrinfo')]:
            patch.setattr(target, attr, denied)
        for cell in nb.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    return ns


def test_numbers_and_helper_delegation(executed):
    ns = executed
    expected_summaries = {alias: simulate_router(ConstantRouter(i), ns['fixture'], grid,
                          measure_overhead=False)[0]
                          for i, (alias, grid) in enumerate(ns['config']['grids'].items())}
    expected = assemble_router_comparison(expected_summaries,
                     expected_routers=ns['config']['expected_routers'])
    pd.testing.assert_frame_equal(ns['table'], expected['table'])
    pd.testing.assert_frame_equal(ns['coverage'], expected['coverage'])
    assert len(ns['table']) == 4 and len(ns['view']) == 8
    assert ns['coverage'].present.sum() == 4
    assert expected['missing_routers'] == ['R4_missing']
    assert ns['table'].ordered_scope_ids_sha256.nunique() == 1
    assert all(r['review_status'] == 'not_reviewed' for r in ns['fixture'])
    digest = hashlib.sha256(json.dumps([r['id'] for r in ns['fixture']],
                           separators=(',', ':')).encode()).hexdigest()
    assert ns['table'].ordered_scope_ids_sha256.eq(digest).all()
    r2 = ns['table'].set_index('router_alias').loc['R2_synthetic']
    assert pd.isna(r2.accuracy) and pd.isna(r2.cost_usd)
    assert r2.accuracy_observed == pytest.approx(2 / 3)
    assert r2.correct_coverage == r2.cost_coverage == .75
    assert r2.known_cost_subtotal_usd == pytest.approx(.06)
    assert ns['view'][['AUC', 'APGR', 'CPT']].isna().all().all()
    assert 'different split/scope' in ns['rejections']['scope']
    assert 'semantics' in ns['rejections']['semantics']
    code = '\n'.join(c.source for c in nbformat.read(NOTEBOOK, 4).cells if c.cell_type == 'code')
    assert 'from eval.router_comparison import assemble_router_comparison' in code
    assert '.fit(' not in code and '.predict(' not in code


def test_artifacts_and_axes(executed):
    ns = executed
    out = ns['OUT']
    manifest = json.loads((out / 'artifact_manifest.json').read_text())
    assert {'fixture.json', 'config.json', 'observed.json', 'table.csv', 'table.json',
            'coverage.csv', 'coverage.json', 'view.csv', 'view.json', 'report.md',
            'cost_accuracy_coverage.png'} == set(manifest)
    for name, digest in manifest.items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == digest
    assert ns['metadata']['fixture_sha256'] == ns['content_hash'](ns['fixture'])
    assert ns['metadata']['config_sha256'] == ns['content_hash'](ns['config'])
    rows = json.loads((out / 'view.json').read_text())
    assert sum(row['present'] for row in rows) == 4
    assert all(row['AUC'] is None for row in rows)
    assert ns['axes'][0].get_xlabel().startswith('Complete logged cost (USD')
    assert 'observed IDs / 4' in ns['axes'][1].get_ylabel()
    for ax in ns['axes']:
        assert ax.get_ylim()[0] == 0 and ax.get_legend() is not None
        assert not ax.lines
    assert (out / 'cost_accuracy_coverage.png').read_bytes().startswith(b'\x89PNG\r\n\x1a\n')


def test_saved_run_all(executed):
    nb = nbformat.read(NOTEBOOK, 4)
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
    outputs = [o for c in cells for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    evidence = [o.data['application/json'] for o in outputs
                if 'application/json' in o.get('data', {})]
    assert evidence == [executed['observed']]
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    artifact_root = ROOT / 'data/processed/autopilot/20261222-sol2/artifacts/AP123'
    latest = json.loads((artifact_root / 'latest.json').read_text())
    out = artifact_root / latest['run_id']
    assert hashlib.sha256((out / 'artifact_manifest.json').read_bytes()).hexdigest() == latest['manifest_sha256']
    for name, digest in json.loads((out / 'artifact_manifest.json').read_text()).items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == digest
    assert json.loads((out / 'observed.json').read_text()) == executed['observed']
