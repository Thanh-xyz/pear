"""AP281: fresh-kernel output, helper parity and denied live boundaries."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import socket

import nbformat
from nbclient import NotebookClient
import pytest

from examples import llm_router_format_sensitivity_offline as harness
from notebooks import llm_format_fallback_view as view

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/llm_format_fallback_offline.ipynb'


def test_clean_kernel_saved_outputs(tmp_path):
    nb = nbformat.read(NOTEBOOK, as_version=4)
    # Redirect only exports: a test run never overwrites committed evidence.
    nb.cells[-1].source = nb.cells[-1].source.replace('fig, ROOT)', f'fig, ROOT, artifact_root={str(tmp_path)!r})').replace('str(run_dir.relative_to(ROOT))', 'str(run_dir)')
    executed = NotebookClient(nb, timeout=120, kernel_name='python3',
                              resources={'metadata': {'path': str(ROOT)}}).execute()
    for candidate in (executed, nbformat.read(NOTEBOOK, as_version=4)):
        cells = [c for c in candidate.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in cells)
        outputs = [o for c in cells for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert any('image/png' in o.get('data', {}) for o in outputs)
        assert any('text/html' in o.get('data', {}) for o in outputs)
        text = json.dumps(outputs)
        for marker in ('fixture_sha256', 'correctness_sha256', 'not_reviewed', 'synthetic mechanism only'):
            assert marker in text
    for path in tmp_path.glob('*/manifest.json'):
        manifest = json.loads(path.read_text())
        for name, digest in manifest['files'].items():
            assert hashlib.sha256((path.parent / name).read_bytes()).hexdigest() == digest


def test_helper_parity_filters_nulls_and_export(monkeypatch, tmp_path):
    calls = []
    original = harness.run_example
    def spy(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)
    def forbidden(*args, **kwargs):
        pytest.fail('Network/default client forbidden')
    monkeypatch.setattr(harness, 'run_example', spy)
    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.setattr('src.routers.llm_router._default_client_factory', forbidden)
    ns = {}
    for cell in nbformat.read(NOTEBOOK, as_version=4).cells:
        if cell.cell_type == 'code':
            source = cell.source.replace('fig, ROOT)', f'fig, ROOT, artifact_root={str(tmp_path)!r})').replace('str(run_dir.relative_to(ROOT))', 'str(run_dir)')
            exec(compile(source, str(NOTEBOOK), 'exec'), ns)
    assert calls == [1]
    result = ns['cached']
    assert ns['rows'].drop(columns='review_status').equals(result['observations'])
    assert set(ns['rows'].review_status) == {'not_reviewed'}
    assert len(ns['rows']) == 30
    assert ns['fallback_summary'].fallback_count.tolist() == [0, 6, 6, 6, 6]
    assert ns['fallback_summary'].n_ids.tolist() == [6] * 5
    before = deepcopy(result['observations'])
    for case in harness.FIXTURE:
        for condition in harness.CONDITIONS:
            filtered = view.filter_cached(ns['rows'], case.id, condition)
            assert len(filtered) == 1
            record = filtered.iloc[0]
            assert record.correctness is harness.CORRECTNESS[case.id][record.tier]
            filtered.loc[:, 'tier'] = -1
    assert view.filter_cached(ns['rows'], 'missing').empty
    assert before.equals(result['observations']) and calls == [1]
    overhead = json.loads((ns['run_dir'] / 'overhead.json').read_text())
    assert all(r['strict_total'] is None and r['known_count'] == 1 and r['unknown_count'] == 5 for r in overhead)
    assert ns['ax'].get_ylim()[0] == 0
    assert ns['ax'].get_xlabel() and ns['ax'].get_ylabel() and ns['ax'].get_legend()
    for name, digest in ns['manifest']['files'].items():
        assert hashlib.sha256((ns['run_dir'] / name).read_bytes()).hexdigest() == digest
    assert 'parse_difficulty_json' not in ''.join(c.source for c in nbformat.read(NOTEBOOK, as_version=4).cells)


def test_helper_export_is_fresh_typed_and_source_bound(monkeypatch, tmp_path):
    """AP6022: review the explicitly scoped AP281 export helper, not just its UI."""
    def forbidden(*args, **kwargs):
        pytest.fail('Network/default client forbidden')
    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.setattr('src.routers.llm_router._default_client_factory', forbidden)
    result = harness.run_example()
    original = {key: frame.copy(deep=True) for key, frame in result.items()
                if hasattr(frame, 'to_dict')}
    rows, summary, fig, _ = view.build_view(result)
    try:
        first, manifest = view.export_view(result, rows, summary, fig, ROOT,
                                            artifact_root=tmp_path)
        snapshot = {p.name: p.read_bytes() for p in first.iterdir()}
        second, _ = view.export_view(result, rows, summary, fig, ROOT,
                                    artifact_root=tmp_path)
        assert first != second and first.parent == second.parent == tmp_path
        assert snapshot == {p.name: p.read_bytes() for p in first.iterdir()}
        tables = {'observations': rows, 'fallback_summary': summary,
                  **{key: result[key] for key in ('transitions', 'comparisons', 'overhead')}}
        expected_files = {f'{key}.{ext}' for key in tables for ext in ('csv', 'json')} | {'fallback.png'}
        assert set(manifest['files']) == expected_files
        for directory in (first, second):
            saved = json.loads((directory / 'manifest.json').read_text())
            assert saved['task_id'] == 'AP281'
            # JSON object keys are strings (router summaries contain integer keys).
            assert saved['metadata'] == json.loads(json.dumps(result['metadata'], allow_nan=False))
            assert saved['review_status'] == 'not_reviewed'
            assert saved['seed'] is None
            assert set(saved['source_sha256']) == {
                'examples/llm_router_format_sensitivity_offline.py',
                'src/routers/llm_router.py', 'notebooks/llm_format_fallback_view.py'}
            for name, digest in saved['source_sha256'].items():
                assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest
            assert set(saved['files']) == expected_files
            for name, digest in saved['files'].items():
                assert hashlib.sha256((directory / name).read_bytes()).hexdigest() == digest
            for name, frame in tables.items():
                records = json.loads((directory / f'{name}.json').read_text())
                assert records == frame.to_dict('records')
            observations = json.loads((directory / 'observations.json').read_text())
            assert all(isinstance(row['id'], str) for row in observations)
            assert (directory / 'fallback.png').read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
        for key, frame in original.items():
            assert frame.equals(result[key])
    finally:
        view.plt.close(fig)
