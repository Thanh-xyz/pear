"""AP036 interface regression: no runner, model, network or real dataset reads."""
import ast
import builtins
import hashlib
import json
from pathlib import Path
import socket

import nbformat
import pandas as pd
import pytest
from PIL import Image
from eval import benchmark_live as reporting

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/53_benchmark_reporting_offline.ipynb'


@pytest.fixture(scope='module')
def executed(tmp_path_factory):
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    ns = {'__name__': '__main__', 'ARTIFACT_OVERRIDE': tmp_path_factory.mktemp('AP036')}
    real_import, real_open, real_path_open = builtins.__import__, builtins.open, Path.open

    def denied(*args, **kwargs):
        raise AssertionError('Live/model/network/data access forbidden in AP036')

    def guarded_import(name, *args, **kwargs):
        if name.split('.')[0] in {'proxy', 'openai', 'httpx', 'requests', 'torch', 'transformers'}:
            denied()
        return real_import(name, *args, **kwargs)

    def check_read(path, mode):
        if isinstance(path, (str, Path)) and 'r' in mode:
            if Path(path).resolve().is_relative_to(ROOT / 'data'):
                denied()

    def guarded_open(path, mode='r', *args, **kwargs):
        check_read(path, mode)
        return real_open(path, mode, *args, **kwargs)

    def guarded_path_open(path, mode='r', *args, **kwargs):
        check_read(path, mode)
        return real_path_open(path, mode, *args, **kwargs)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(builtins, '__import__', guarded_import)
        patch.setattr(builtins, 'open', guarded_open)
        patch.setattr(Path, 'open', guarded_path_open)
        for name in ('connect', 'connect_ex'):
            patch.setattr(socket.socket, name, denied)
        for name in ('create_connection', 'getaddrinfo'):
            patch.setattr(socket, name, denied)
        for name in ('run_live_benchmark', 'main', '_read_log'):
            patch.setattr(reporting, name, denied)
        for name in ('read_json', 'read_csv', 'read_parquet', 'read_pickle'):
            patch.setattr(pd, name, denied)
        for cell in nb.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    return ns


def test_only_offline_reporting_imports_and_calls():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    trees = [ast.parse(c.source) for c in nb.cells if c.cell_type == 'code']
    imports = [n for tree in trees for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)
               and n.module == 'eval.benchmark_live']
    assert len(imports) == 1
    assert {a.name for a in imports[0].names} == {
        'summarize_config_records', 'compare_sim_vs_live', 'plot_live_benchmark_figures'}
    forbidden = {'run_live_benchmark', 'main', '_read_log', 'read_csv', 'read_json',
                 'read_parquet', 'read_pickle', 'eval', 'exec', '__import__', 'system'}
    calls = [n for tree in trees for n in ast.walk(tree) if isinstance(n, ast.Call)]
    assert not any((n.func.id if isinstance(n.func, ast.Name) else
                    n.func.attr if isinstance(n.func, ast.Attribute) else '') in forbidden for n in calls)


def test_coverage_and_unknowns(executed):
    ns = executed
    complete, partial, unknown = [ns['summaries']['SYNTHETIC ' + n] for n in ('complete', 'partial', 'unknown')]
    for row in (complete, partial):
        assert (row['n_total'], row['n_graded'], row['n_error']) == (4, 2, 1)
        assert row['accuracy'] == .5
        assert row['cache_hit_rate'] == .5
    assert complete['unknown_cost_count'] == 0
    assert complete['total_cost_usd'] == pytest.approx(.006)
    assert complete['cost_ci95_low'] is not None
    assert partial['unknown_cost_count'] == 1
    assert partial['total_cost_usd'] is None
    assert partial['known_cost_usd'] == pytest.approx(.003)
    assert partial['cost_ci95_low'] is partial['cost_ci95_high'] is None
    assert unknown['unknown_cost_count'] == 2
    assert unknown['accuracy'] is unknown['total_cost_usd'] is None
    assert unknown['latency_ms_p50'] is unknown['latency_ms_p95'] is None
    assert unknown['cache_hit_rate'] is None
    assert ns['coverage'].loc['SYNTHETIC complete', 'n_latency_known'] == 3
    assert ns['coverage'].loc['SYNTHETIC complete', 'n_cache_known'] == 4
    assert all(r['review_status'] == 'not_reviewed' for r in ns['records'])


def test_seed_and_hash(executed):
    ns = executed
    for name, summary in ns['summaries'].items():
        assert summary == reporting.summarize_config_records(
            ns['records'], config_name=name, seed=ns['SEED'], n_bootstrap=ns['N_BOOTSTRAP'])
    assert ns['fixture_sha256'] == hashlib.sha256(ns['fixture_json'].encode()).hexdigest()


def test_comparison_units_intersection_unknowns(executed):
    table = executed['comparison'].set_index('config_name')
    assert set(table.index) == {'SYNTHETIC complete', 'SYNTHETIC partial'}
    row = table.loc['SYNTHETIC complete']
    assert row.sim_latency_p50_ms == row.live_latency_p50_ms == 200
    assert row.delta_latency_p50_ms == 0
    assert row.delta_accuracy == pytest.approx(-.25)
    assert row.delta_cost_usd == pytest.approx(.001)
    for field in ('cost_usd', 'accuracy', 'latency_p50_ms'):
        assert pd.isna(table.loc['SYNTHETIC partial', 'delta_' + field])


def test_figures_and_export(executed):
    ns = executed
    assert {p.name for p in ns['figures'].values()} == {
        'pareto_final.png', 'latency_final.png', 'tier_distribution.png'}
    for path in ns['figures'].values():
        with Image.open(path) as image:
            image.verify()
        assert path.stat().st_size > 10000
    assert ns['plot_table'].config_name.str.startswith('SYNTHETIC').all()
    exported = json.loads((ns['OUT'] / 'synthetic_summary.json').read_text())
    assert exported['data_kind'] == 'SYNTHETIC'
    assert exported['summaries']['SYNTHETIC partial']['total_cost_usd'] is None
