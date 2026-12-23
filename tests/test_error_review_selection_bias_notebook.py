"""AP311: clean execution, helper parity, explicit scopes, and view-only filters."""
import copy
import hashlib
import json
from pathlib import Path
import socket

import pandas as pd
import pytest

from examples.error_review_selection_bias_offline import analyze_population, synthetic_rows

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/error_review_selection_bias_offline.ipynb'


@pytest.fixture(scope='module')
def namespace():
    import matplotlib
    matplotlib.use('Agg')
    with pytest.MonkeyPatch.context() as mp:
        def denied(*args, **kwargs):
            raise AssertionError('Network forbidden in offline notebook')
        mp.setattr(socket.socket, 'connect', denied)
        mp.setattr(socket.socket, 'connect_ex', denied)
        mp.setattr(socket, 'create_connection', denied)
        mp.setattr(socket, 'getaddrinfo', denied)
        mp.chdir(ROOT / 'notebooks')
        ns = {}
        for cell in json.loads(NOTEBOOK.read_text())['cells']:
            if cell['cell_type'] == 'code':
                exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
        yield ns
        ns['plt'].close('all')


def test_clean_kernel_and_saved_outputs():
    import nbformat
    from nbclient import NotebookClient
    saved = nbformat.read(NOTEBOOK, as_version=4)
    fresh = copy.deepcopy(saved)
    for cell in fresh.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    executed = NotebookClient(fresh, timeout=120, kernel_name='python3',
        resources={'metadata': {'path': str(ROOT)}}).execute()
    for nb in (saved, executed):
        cells = [c for c in nb.cells if c.cell_type == 'code']
        assert [c.execution_count for c in cells] == [1, 2, 3, 4]
        outputs = [o for c in cells for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
        assert sum('text/html' in o.get('data', {}) for o in outputs) == 7
        assert 'not_reviewed' in json.dumps(outputs)
        assert 'fixture_sha256' in json.dumps(outputs)


def test_shared_helper_parity_and_nonmutation(namespace):
    ns = namespace
    assert ns['inputs'] == ns['input_before']
    expected_hash = hashlib.sha256(json.dumps(ns['inputs'], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    assert ns['fixture_sha256'] == expected_hash
    for scenario in ns['scenario_order']:
        rows = copy.deepcopy(ns['inputs'][scenario])
        before = copy.deepcopy(rows)
        expected = analyze_population(rows, seed=42)
        actual = ns['results'][scenario]
        assert rows == before
        for table in ('population', 'selected'):
            pd.testing.assert_frame_equal(actual[table], expected[table])
            assert {'numerator', 'denominator', 'denominator_scope'} <= set(actual[table])
        assert actual['packet'] == expected['packet']
        assert all(c['review_status'] == 'not_reviewed' for c in actual['packet']['cases'])
        assert actual['completion']['n_reviewed'] == 0


def test_prevalence_mix_shortfall_and_exclusions(namespace):
    ns = namespace
    rates = ns['rate_table'].pivot(index='scenario', columns='metric', values='rate')
    assert rates.loc['under_heavy', 'under_or_over_route'] == .8
    assert rates.loc['low_prevalence', 'under_or_over_route'] == .05
    mix = ns['error_mix_table'].query("metric == 'under_route'").set_index('scenario')
    assert mix.loc['under_heavy', 'rate'] == .9
    assert mix.loc['over_heavy', 'rate'] == .1
    for scenario in ('under_heavy', 'over_heavy', 'low_prevalence'):
        assert ns['results'][scenario]['selected'].rate.tolist() == [.6, .4]
    short = ns['results']['shortage']['selected']
    assert short.selected.tolist() == [7, 3]
    assert short.shortfall.tolist() == [23, 17]
    assert short.denominator.tolist() == [10, 10]
    base = ns['rate_table'].query("scenario == 'under_heavy'").set_index('metric')
    assert base.loc['unsolvable_label3', 'numerator'] == 20
    assert base.loc['unknown_excluded', 'numerator'] == 10
    assert base.loc['unknown_excluded', 'denominator'] == 1010
    assert base.loc['under_route', 'denominator'] == 1000
    assert '<unknown>' in ns['source_table'].source.tolist()
    assert ns['completion_table'].numerator.tolist() == [0, 0, 0, 0]


def test_filters_are_detached_and_never_review(namespace):
    ns = namespace
    packet = ns['reference']
    before = copy.deepcopy(packet)
    for route in (None, 'under_route', 'over_route', 'missing'):
        for source in (None, '<unknown>', 'synthetic', 'missing'):
            frame = ns['packet_view'](packet, route, source)
            assert set(frame.review_status) <= {'not_reviewed'}
            if len(frame):
                frame.loc[0, 'review_status'] = 'reviewed'
            assert packet == before
            assert ns['summarize_review_completion'](packet, copy.deepcopy(packet))['n_reviewed'] == 0
    assert ns['completion_after_view']['n_reviewed'] == 0
    empty = analyze_population(synthetic_rows(0, 0, n_exact=0, n_label3=0, n_unknown=0))
    assert empty['selected'].rate.tolist() == [None, None]


def test_figure_bar_semantics(namespace):
    ns = namespace
    for ax, (table, title, denominator) in zip(ns['axes'], ns['plot_specs']):
        assert ax.get_ylim() == (0, 1)
        assert ax.get_ylabel() == 'Fraction [0–1], unitless'
        assert denominator in ax.get_xlabel()
        assert ax.get_legend() is not None
        wide = table.loc[table.metric.isin(['under_route', 'over_route'])].pivot(
            index='scenario', columns='metric', values='rate').reindex(ns['scenario_order'])
        for container, metric in zip(ax.containers, wide.columns):
            assert [bar.get_height() for bar in container] == pytest.approx(wide[metric].astype(float).tolist())
