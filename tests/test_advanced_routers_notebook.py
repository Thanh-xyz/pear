"""Interface-level regression: execute AP033 with backend/network access denied."""
import builtins
import hashlib
import json
from pathlib import Path
import socket

import nbformat
import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/51_advanced_routers_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    ns = {'__name__': '__main__'}
    real_import = builtins.__import__
    def guarded_import(name, *args, **kwargs):
        if name.split('.')[0] in {'torch', 'transformers', 'onnxruntime', 'pyvi'}:
            raise AssertionError(f'Heavy backend forbidden: {name}')
        return real_import(name, *args, **kwargs)
    def denied(*args, **kwargs):
        raise AssertionError('Network forbidden in AP033')
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(builtins, '__import__', guarded_import)
        patch.setattr(socket.socket, 'connect', denied)
        patch.setattr(socket.socket, 'connect_ex', denied)
        patch.setattr(socket, 'create_connection', denied)
        patch.setattr(socket, 'getaddrinfo', denied)
        for cell in nb.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    return ns


def test_phobert_interface_order_and_independent_scores(executed):
    ns = executed
    assert ns['routes'] == [0, 1, 2, 2]
    assert ns['prediction_batches'] == [ns['questions'][:2], ns['questions'][2:]]
    assert ns['scores'].shape == (4, 3)
    assert not np.allclose(ns['scores'].sum(axis=1), 1)
    assert ns['phobert_python_ms'] >= 0


def test_difficulty_telemetry_and_solver_separation(executed):
    ns = executed
    assert ns['llm_routes'] == [0, 0, 1, 2, 2, 2, 2, 1]
    assert len(ns['fake_client'].calls) == 8
    s = ns['llm_summary']
    assert (s['n_calls'], s['n_parse_errors'], s['n_client_errors']) == (8, 1, 1)
    assert s['unknown_cost_calls'] == 2
    assert s['total_router_cost_usd'] is None
    assert s['known_router_cost_usd'] == pytest.approx(.0006)
    t = ns['llm_table']
    assert pd.isna(t.iloc[6].router_fake_latency_s)
    assert pd.isna(t.iloc[7].router_fake_cost_usd)
    assert ns['llm'].telemetry[7]['input_tokens'] is None
    assert t.router_fake_latency_s.notna().sum() == 7
    assert t.solver_fixture_latency_s.notna().sum() == 8


def test_cascade_tradeoff_and_every_trace_step(executed):
    ns = executed
    table = ns['cascade_table']
    assert table.calls.tolist() == [3, 6, 9, 6]
    assert table.consensus.tolist() == [True, True, False, True]
    assert table.final_tier.tolist() == ['local', 'flash', 'pro', 'flash']
    np.testing.assert_allclose(table.fake_cumulative_latency_s, [.3, .9, 2.1, .9])
    np.testing.assert_allclose(table.fake_cumulative_cost_usd, [.003, .009, .021, .009])
    assert table.min_votes.tolist() == [2, 2, 2, 3]
    assert len(ns['trace_table']) == 24
    for _, row in table.iterrows():
        trace = ns['trace_table'].query('scenario == @row.scenario')
        expected_tiers = ['local'] * 3
        if row.calls >= 6:
            expected_tiers += ['flash'] * 3
        if row.calls == 9:
            expected_tiers += ['pro'] * 3
        assert trace.tier.tolist() == expected_tiers
        np.testing.assert_allclose(trace.cumulative_fake_latency_s, trace.latency_s.cumsum())
        np.testing.assert_allclose(trace.cumulative_fake_cost_usd, trace.cost_usd.cumsum())
    assert ns['cascade_results']['exhausted']['answer'] == '9'


def test_artifact_hash_scope_and_exports(executed):
    ns = executed
    root = ns['ARTIFACT_ROOT']
    assert root == ROOT / 'data/processed/autopilot/20261222-sol2/artifacts/AP033'
    fixture = json.loads((root / 'fixture.json').read_text())
    canonical = json.dumps(fixture, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    assert hashlib.sha256(canonical.encode()).hexdigest() == ns['fixture_sha256']
    assert ns['metadata']['review_status'] == 'not_reviewed'
    assert ns['metadata']['production_threshold'] is None
    manifest = json.loads((root / 'manifest.json').read_text())
    assert len(manifest) == 6
    for name, digest in manifest.items():
        assert (root / name).resolve().is_relative_to(root.resolve())
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest
    pd.testing.assert_frame_equal(pd.read_csv(root / 'cascade.csv', dtype={'answer': str}), ns['cascade_table'], check_dtype=False)


def test_notebook_imports_shared_logic_not_policy_reimplementation():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    source = '\n'.join(c.source for c in nb.cells)
    for module in ['phobert', 'llm_router', 'cascade']:
        assert f'from src.routers.{module} import' in source
    for forbidden in ['def run_self_consistency_cascade', 'def difficulty_to_tier', 'def _sigmoid']:
        assert forbidden not in source
    assert 'SYNTHETIC' in source and 'pending' in source
