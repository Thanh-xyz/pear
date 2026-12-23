"""AP274: helper parity, composition invariance, offline execution and figures."""
import hashlib
import json
from pathlib import Path
import socket

import pandas as pd
import pytest

from examples.router_source_mix_sensitivity_offline import (
    SOURCE_MIXES, analyze_source_mix, make_fixture, run_example,
)

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/router_source_mix_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    import nbformat
    from nbclient import NotebookClient
    nb = nbformat.read(NOTEBOOK, as_version=4)
    return NotebookClient(nb, timeout=120, kernel_name='python3',
        resources={'metadata': {'path': str(ROOT)}}).execute()


@pytest.fixture(scope='module')
def namespace():
    import matplotlib
    matplotlib.use('Agg')
    with pytest.MonkeyPatch.context() as mp:
        def denied(*args, **kwargs):
            raise AssertionError('Network forbidden in offline notebook')
        for target in ('connect', 'connect_ex'):
            mp.setattr(socket.socket, target, denied)
        mp.setattr(socket, 'create_connection', denied)
        mp.setattr(socket, 'getaddrinfo', denied)
        mp.chdir(ROOT / 'notebooks')
        ns = {}
        for cell in json.loads(NOTEBOOK.read_text())['cells']:
            if cell['cell_type'] == 'code':
                exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
        yield ns
        ns['plt'].close('all')


def test_clean_run_and_saved_outputs(executed):
    import nbformat
    for nb in (executed, nbformat.read(NOTEBOOK, as_version=4)):
        code = [cell for cell in nb.cells if cell.cell_type == 'code']
        assert [cell.execution_count for cell in code] == [1, 2, 3]
        outputs = [out for cell in code for out in cell.outputs]
        assert not any(out.output_type == 'error' for out in outputs)
        assert sum('image/png' in out.get('data', {}) for out in outputs) == 1
        assert sum('text/html' in out.get('data', {}) for out in outputs) == 4
        assert 'fixture_sha256' in json.dumps(outputs)
        assert 'not_reviewed' in json.dumps(outputs)


def test_exact_helper_parity_and_fixture_hash(namespace):
    ns = namespace
    expected = make_fixture()
    pd.testing.assert_frame_equal(ns['fixture'], expected)
    assert ns['report'] == run_example()
    assert ns['fixture_sha256'] == hashlib.sha256(expected.to_json(
        orient='records', force_ascii=False, double_precision=15).encode()).hexdigest()
    assert expected.review_status.unique().tolist() == ['not_reviewed']
    assert expected.id.nunique() == 46 and len(expected) == 92
    for router, group in expected.groupby('router', sort=True):
        view = ns['source_table'].query('router == @router').reset_index(drop=True)
        baseline = None
        for scenario, weights in SOURCE_MIXES.items():
            helper = analyze_source_mix(group, weights)
            assert view[helper['by_source'].columns].to_dict('records') == helper['by_source'].to_dict('records')
            if baseline is not None:
                pd.testing.assert_frame_equal(helper['by_source'], baseline)
            baseline = helper['by_source']
            aggregate = ns['aggregate_table'].query('router == @router and scenario == @scenario').iloc[0]
            for metric, value in helper['standardized'].items():
                assert aggregate[metric] == value
            weight_view = ns['weight_table'].query('router == @router and scenario == @scenario').set_index('source')
            assert weight_view.raw_weight.to_dict() == weights
            assert weight_view.normalized_weight.to_dict() == helper['normalized_weights']
        assert view.n_ids.tolist() == [12, 22, 12]
        assert view.n_valid.tolist() == [10, 20, 10]
        assert view.unknown_excluded.tolist() == [2, 2, 2]
        pooled = ns['aggregate_table'].query("router == @router and scenario == 'pooled'").iloc[0]
        for route in ('under_route', 'over_route'):
            assert pooled[route + '_rate'] == helper['pooled'][route + '_rate']


def test_ranking_reversal_not_within_source_change(namespace):
    table = namespace['aggregate_table'].pivot(index='scenario', columns='router', values='under_route_rate')
    assert table.loc['A_heavy'].to_dict() == pytest.approx({'router_A': .18, 'router_B': .53})
    assert table.loc['B_heavy'].to_dict() == pytest.approx({'router_A': .60, 'router_B': .25})


def test_plot_semantics_and_bar_values(namespace):
    ns = namespace
    assert ns['axes'].shape == (2, 2)
    for row, route in enumerate(('under_route', 'over_route')):
        for col, (table, index, order) in enumerate((
            (ns['source_table'], 'source', sorted(ns['fixture'].source.unique())),
            (ns['aggregate_table'], 'scenario', ns['scenario_order']),
        )):
            ax = ns['axes'][row, col]
            assert ax.get_ylim() == (0, 1)
            assert ax.get_ylabel() == 'Routing rate [0–1], unitless'
            assert 'denominator' in ax.get_xlabel()
            assert ax.get_legend() is not None
            assert [tick.get_text() for tick in ax.get_xticklabels()] == order
            wide = table.pivot(index=index, columns='router', values=route + '_rate').reindex(order)
            for container, router in zip(ax.containers, wide.columns):
                assert [bar.get_height() for bar in container] == wide[router].tolist()


def test_scope_notes_and_no_normalization_copy():
    nb = json.loads(NOTEBOOK.read_text())
    code = '\n'.join(''.join(c['source']) for c in nb['cells'] if c['cell_type'] == 'code')
    text = '\n'.join(''.join(c['source']) for c in nb['cells'] if c['cell_type'] == 'markdown')
    assert 'make_fixture()' in code and 'run_example()' in code
    assert 'def normalize_weights' not in code
    for phrase in ('not deployment estimates', 'correctness loss', 'not real test evaluation', 'not_computable'):
        assert phrase in text
