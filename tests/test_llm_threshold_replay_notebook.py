"""AP163: notebook delegates to a single synthetic locked-batch collection."""
import hashlib
import json
from pathlib import Path
import socket

import nbformat
import pandas as pd
import pytest

from examples import llm_router_threshold_replay_offline as shared

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/72_llm_threshold_replay_offline.ipynb'


def denied(*args, **kwargs):
    raise AssertionError('Offline notebook: network/default client/re-rating forbidden')


@pytest.fixture(autouse=True)
def no_live(monkeypatch):
    for obj, attr in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'),
                      (socket, 'create_connection'), (socket, 'getaddrinfo'),
                      (socket, 'gethostbyname')):
        monkeypatch.setattr(obj, attr, denied)
    monkeypatch.setattr('src.routers.llm_router._default_client_factory', denied)
    monkeypatch.setattr('src.chains.chain._default_client_factory', denied)


@pytest.fixture
def executed(tmp_path, monkeypatch):
    calls = {'collect': 0, 'generate': 0}
    original_collect = shared.collect_batch
    original_factory = shared.FakeFactory.__call__

    def factory(self, tier):
        client = original_factory(self, tier)
        generate = client.generate

        def counted(prompt):
            calls['generate'] += 1
            return generate(prompt)
        client.generate = counted
        return client

    def collect(*args, **kwargs):
        calls['collect'] += 1
        return original_collect(*args, **kwargs)

    monkeypatch.setattr(shared.FakeFactory, '__call__', factory)
    monkeypatch.setattr(shared, 'collect_batch', collect)
    ns = {'__name__': '__main__', 'ARTIFACT_ROOT': tmp_path}
    notebook = nbformat.read(NOTEBOOK, 4)
    nbformat.validate(notebook)
    for cell in notebook.cells:
        if cell.cell_type == 'code':
            exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    assert calls == {'collect': 1, 'generate': 7}
    # Any later rating path is now a failure, not just a frozen counter check.
    monkeypatch.setattr(shared.FakeFactory, '__call__', denied)
    monkeypatch.setattr(shared.LLMRouter, 'route_with_telemetry', denied)
    ns['_calls'] = calls
    ns['_notebook'] = notebook
    yield ns


def test_single_collection_views_and_grid_metamorphisms(executed):
    ns = executed
    batch = ns['batch']
    before = repr(batch)
    base = shared.replay_batch(batch, ns['GRID'])
    for grid in (tuple(reversed(ns['GRID'])), ns['GRID'] + (.6,), ns['GRID']):
        table, fallback, fig, ax = ns['show_grid'](batch, grid)
        pd.testing.assert_frame_equal(base, table[base.columns])
        assert fallback.id.tolist() == ['syn-006', 'syn-007']
        assert ax.get_xlabel() and ax.get_ylabel()
        assert len(fig.axes) == 2  # Discrete colorbar is the categorical legend.
        assert [t.get_text() for t in fig.axes[1].get_yticklabels()] == ['0 Local', '1 Flash', '2 Pro']
    # Safe rerun of collection and all replay/view cells within the same kernel.
    for cell in ns['_notebook'].cells:
        if cell.id in ('collect', 'grid', 'invariants'):
            exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    assert ns['_calls'] == {'collect': 1, 'generate': 7}
    assert repr(batch) == before


def test_fallback_original_parity_and_null_accounting(executed):
    ns = executed
    batch = ns['batch']
    zero = shared.replay_batch(batch, (0,))
    assert zero.loc[zero.fallback, shared.threshold_column(0)].tolist() == [2, 2]
    assert zero.loc[~zero.fallback.astype(bool), shared.threshold_column(0)].tolist() == [0] * 5
    assert ns['table'][shared.threshold_column(.5)].tolist() == list(batch.original_tiers)
    assert ns['table'].review_status.tolist() == ['not_reviewed'] * 7
    assert ns['accounting']['usage_tokens'] is ns['accounting']['price_usd_per_token'] is None
    telemetry = ns['telemetry']
    assert telemetry['n_calls'] == 7
    assert telemetry['n_parse_errors'] == telemetry['n_client_errors'] == 1
    assert telemetry['total_router_cost_usd'] is telemetry['mean_router_latency_s'] is None
    assert telemetry['unknown_cost_calls'] == 7
    for observation in ns['observations']:
        for field in ('input_tokens', 'output_tokens', 'thinking_tokens', 'cost_usd', 'latency_s'):
            assert observation[field] is None


def test_artifact_hashes_and_shared_fixture(executed):
    ns = executed
    out = ns['OUT']
    manifest = json.loads((out / 'manifest.json').read_text())
    assert len(manifest) == 4
    for name, digest in manifest.items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == digest
    accounting = json.loads((out / 'accounting.json').read_text())
    assert accounting['fixture_sha256'] == shared.fixture_hash() == ns['batch'].fixture_sha256
    assert accounting['generation_calls'] == 7
    assert accounting['replay_generation_calls'] == 0
    assert accounting['router_original_batch']['total_router_cost_usd'] is None
    assert (out / 'threshold_heatmap.png').read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
    assert pd.read_csv(out / 'thresholds.csv').shape[0] == 7
    assert pd.read_csv(out / 'fallback.csv').shape[0] == 2


def test_saved_clean_execution():
    notebook = nbformat.read(NOTEBOOK, 4)
    counts = []
    images = []
    text = []
    for cell in notebook.cells:
        if cell.cell_type == 'code':
            counts.append(cell.execution_count)
            for output in cell.outputs:
                assert output.output_type != 'error'
                if 'data' in output:
                    images.extend(['image/png'] if 'image/png' in output.data else [])
                if output.output_type == 'stream':
                    text.append(output.text)
    assert counts == list(range(1, len(counts) + 1))
    assert images
    output = ''.join(text)
    assert '"generation_calls": 7' in output and '"usage_tokens": null' in output
    assert shared.fixture_hash() in output
    assert 'Fallback: 2/7' in output
