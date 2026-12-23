"""AP490: sanitized notebook characterization, not production safety approval."""
import asyncio
import copy
import json
from pathlib import Path
import socket
from unittest.mock import patch

import nbformat
from nbclient import NotebookClient
import pytest

from examples import proxy_fault_matrix_offline as helper

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/proxy_fault_matrix_offline.ipynb'

# Instrument the display/render boundary inside the fresh kernel, not the
# notebook's independently named table/status_counts variables. Keep rendering
# normally so HTML and PNG output regressions are still exercised.
CAPTURE_SETUP = """
import copy as _capture_copy
import IPython.display as _capture_display
import pandas as _capture_pd
from matplotlib.axes import Axes as _CaptureAxes
_captured_views = {'frames': [], 'bars': [], 'figures': []}
_original_display = _capture_display.display
_original_bar = _CaptureAxes.bar
def _capture_bar(self, x, height, *args, **kwargs):
    _captured_views['bars'].append({'x': list(x), 'height': list(map(int, height))})
    return _original_bar(self, x, height, *args, **kwargs)
def _capture_view(*objects, **kwargs):
    for obj in objects:
        if isinstance(obj, _capture_pd.DataFrame):
            _captured_views['frames'].append(_capture_copy.deepcopy(obj.to_dict(orient='split')))
        if hasattr(obj, 'axes') and hasattr(obj, 'savefig'):
            for axis in obj.axes:
                _captured_views['figures'].append({
                    'x': [tick.get_text() for tick in axis.get_xticklabels()],
                    'height': [patch.get_height() for patch in axis.patches],
                })
    return _original_display(*objects, **kwargs)
_capture_display.display = _capture_view
_CaptureAxes.bar = _capture_bar
"""
CAPTURE_OUTPUT = """
_capture_display.display = _original_display
_CaptureAxes.bar = _original_bar
_original_display(_capture_display.JSON({'ap596_views': _captured_views}))
"""


@pytest.fixture(scope='module')
def executed():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    # Discard all saved state, then start a new kernel.
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs = []
            cell.execution_count = None
    nb.cells.insert(0, nbformat.v4.new_code_cell(CAPTURE_SETUP))
    nb.cells.append(nbformat.v4.new_code_cell(CAPTURE_OUTPUT))
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def payloads(nb):
    return [out['data']['application/json'] for cell in nb.cells
            if cell.cell_type == 'code' for out in cell.outputs
            if 'application/json' in out.get('data', {})
            and 'ap596_views' not in out['data']['application/json']]


def captured_views(nb):
    return [out['data']['application/json']['ap596_views'] for cell in nb.cells
            for out in cell.get('outputs', [])
            if 'ap596_views' in out.get('data', {}).get('application/json', {})][0]


def assert_display_matches_detail(views, detail):
    """Presentation parity only: helper owns safety rules and unresolved flags."""
    import pandas as pd

    assert len(views['frames']) == len(views['bars']) == len(views['figures']) == 1
    frame = views['frames'][0]
    table = pd.DataFrame(frame['data'], columns=frame['columns'])
    rows = detail['observations']
    expected = pd.DataFrame([{
        'case': row['case'], 'http_status': row['status'],
        'envelope': row['envelope'], 'has_completion': row['has_completion'],
        'private_marker_present': row['private_marker_present'],
        'logged_rows_delta': row['stats_delta']['total_requests'],
        'health_http_status': row['health_status'],
        'unmet_safety_requirements': '; '.join(row['violations']) or '(none reported)',
        'unresolved_contract': '; '.join(row['unresolved']) or '(existing contract)',
    } for row in rows])
    assert len(table) == detail['denominator_cases'] == len(helper.CASES) == 6
    pd.testing.assert_frame_equal(table, expected)
    counts = table.groupby('http_status').size().sort_index()
    expected_bars = {'x': list(counts.index.astype(str)), 'height': counts.tolist()}
    # A total of six is insufficient: labels and count per status must match,
    # both at Axes.bar invocation and in the artists sent to display(fig).
    assert views['bars'][0] == expected_bars
    assert views['figures'][0] == expected_bars


def test_fresh_kernel_display_and_histogram_match_detail(executed):
    assert_display_matches_detail(captured_views(executed), payloads(executed)[1])


@pytest.mark.parametrize('mutation', [
    'remove_safety_column', 'erase_violation', 'change_http_status',
    'erase_unresolved', 'redistribute_bar_counts', 'change_rendered_status',
])
def test_display_negative_controls_fail_with_unchanged_detail(executed, mutation):
    views = copy.deepcopy(captured_views(executed))
    detail = payloads(executed)[1]
    original_detail = copy.deepcopy(detail)
    frame = views['frames'][0]
    if mutation == 'remove_safety_column':
        index = frame['columns'].index('unmet_safety_requirements')
        frame['columns'].pop(index)
        for row in frame['data']:
            row.pop(index)
    elif mutation in ('erase_violation', 'erase_unresolved'):
        field, source, replacement = (
            ('unmet_safety_requirements', 'violations', '(none reported)')
            if mutation == 'erase_violation' else
            ('unresolved_contract', 'unresolved', '(existing contract)'))
        index = next(i for i, row in enumerate(detail['observations']) if row[source])
        frame['data'][index][frame['columns'].index(field)] = replacement
    elif mutation == 'change_http_status':
        frame['data'][0][frame['columns'].index('http_status')] = 200
    elif mutation == 'redistribute_bar_counts':
        heights = views['bars'][0]['height']
        heights[0] -= 1
        heights[1] += 1
        assert sum(heights) == len(helper.CASES)
    else:
        views['figures'][0]['x'][0] = '599'
    with pytest.raises(AssertionError):
        assert_display_matches_detail(views, detail)
    assert detail == original_detail


def test_clean_kernel_parity_and_saved_outputs(executed):
    expected = helper.run_matrix()
    for nb in (executed, nbformat.read(NOTEBOOK, as_version=4)):
        code = [c for c in nb.cells if c.cell_type == 'code']
        assert [c.execution_count for c in code] == list(range(1, len(code) + 1))
        outputs = [o for c in code for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
        assert any('text/html' in o.get('data', {}) for o in outputs)
        assert all(marker not in json.dumps(nb) for marker in helper.MARKERS)
        provenance, detail = payloads(nb)
        assert provenance['synthetic_only'] is True
        assert provenance['review_status'] == detail['review_status'] == 'not_reviewed'
        assert detail['observations'] == expected
        assert detail['denominator_cases'] == detail['selected_cases'] == len(helper.CASES) == 6
        assert [r['case'] for r in detail['observations']] == list(helper.CASES)
        assert all(len(h) == 64 for h in provenance['source_sha256'].values())


@pytest.fixture(scope='module')
def namespace():
    ns = {}
    async def execute():
        with patch.object(helper, 'run_case', wraps=helper.run_case) as runner:
            for cell in nbformat.read(NOTEBOOK, as_version=4).cells:
                if cell.cell_type == 'code':
                    code = compile(cell.source, str(NOTEBOOK), 'exec', flags=__import__('ast').PyCF_ALLOW_TOP_LEVEL_AWAIT)
                    result = eval(code, ns)
                    if result is not None:
                        await result
            assert runner.await_count == len(helper.CASES)
    asyncio.run(execute())
    return ns


def test_filter_plot_and_unresolved_not_pass(namespace):
    ns = namespace
    assert ns['observations'] == helper.run_matrix()
    assert len(ns['select_cases']()) == 6
    for case in helper.CASES:
        assert [r['case'] for r in ns['select_cases'](case)] == [case]
    with pytest.raises(ValueError):
        ns['select_cases']('not-a-case')
    ax = ns['ax']
    assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend() is not None
    assert ax.get_ylim()[0] == 0
    assert sum(bar.get_height() for bar in ax.patches) == len(helper.CASES)
    assert '6 cases' in ax.get_title()
    rows = ns['observations']
    assert any(r['unresolved'] for r in rows)
    assert any(r['violations'] for r in rows)
    assert all(r['succeeded_from_stats'] is r['failed_from_stats'] is None for r in rows)
    assert all(r['total_cost_usd'] is None for r in rows)


def test_notebook_guard_blocks_network_ports_and_default_provider(namespace):
    from src.chains import chain
    original = socket.create_connection
    with namespace['offline_guard']():
        for call in (lambda: socket.create_connection(('offline.invalid', 80)),
                     lambda: socket.getaddrinfo('offline.invalid', 80),
                     lambda: chain._default_client_factory('flash')):
            with pytest.raises(AssertionError, match='AP112 forbids'):
                call()
        with socket.socket() as sock:
            for call in (lambda: sock.connect(('127.0.0.1', 80)),
                         lambda: sock.connect_ex(('127.0.0.1', 80)),
                         lambda: sock.bind(('127.0.0.1', 0)), lambda: sock.listen()):
                with pytest.raises(AssertionError, match='AP112 forbids'):
                    call()
    assert socket.create_connection is original
