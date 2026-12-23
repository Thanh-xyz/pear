"""AP583: fresh-kernel UI regression only, not real routing/test evidence."""
from hashlib import sha256
from pathlib import Path
import sys

import nbformat
from nbclient import NotebookClient
from jupyter_client import AsyncKernelManager
import pytest


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/router_seed_repeated_units_offline.ipynb"

# Installed inside the child kernel before any original cell runs. Do not patch
# the parent's sockets: Jupyter needs its local transport to start the kernel.
GUARD = r'''
import socket
def _deny_network(*args, **kwargs):
    raise AssertionError('AP583 network forbidden')
for _name in ('connect', 'connect_ex', 'sendto'):
    setattr(socket.socket, _name, _deny_network)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname',
              'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _deny_network)
for _probe in (lambda: socket.create_connection(('example.invalid', 443)),
               lambda: socket.getaddrinfo('example.invalid', 443),
               lambda: socket.socket().connect(('127.0.0.1', 9))):
    try:
        _probe()
    except AssertionError as _exc:
        assert str(_exc) == 'AP583 network forbidden'
    else:
        raise AssertionError('network guard inactive')

import pandas as pd
import IPython.display as _ipdisplay
import examples.router_seed_repeated_units_offline as _helper
_original_analyze = _helper.analyze
_original_display = _ipdisplay.display
_calls, _tables = [], []
def _tracked_analyze(rows):
    _input = pd.DataFrame(rows).copy(deep=True)
    try:
        _result = _original_analyze(rows)
    except ValueError as exc:
        _calls.append((_input, str(exc)))
        raise
    _calls.append((_input, None))
    return _result
def _tracked_display(*objects, **kwargs):
    for obj in objects:
        if isinstance(obj, pd.DataFrame):
            _tables.append(obj.copy(deep=True))
    return _original_display(*objects, **kwargs)
_helper.analyze = _tracked_analyze
_ipdisplay.display = _tracked_display
'''

CHECKS = r'''
# Compare actual objects passed to display, not independently recreated views.
_reference = _original_analyze(_helper.make_fixture())
_extended_rows = pd.concat([_helper.make_fixture(),
    _helper.make_fixture().query('seed == 11').assign(seed=53)])
_extended_reference = _original_analyze(_extended_rows)
_expected_tables = [
    pd.DataFrame([_reference['summary']]).T.rename(columns={0: 'count_or_fraction'}),
    pd.DataFrame(_reference['per_seed']),
    _helper.estimand_table(_reference),
    pd.DataFrame(_reference['per_question']).query('ever_under_route').head(3),
    pd.DataFrame([_reference['summary'], _extended_reference['summary']],
                 index=['3 seeds', '4 seeds']),
]
assert len(_tables) == len(_expected_tables) == 5
for _actual, _expected in zip(_tables, _expected_tables):
    pd.testing.assert_frame_equal(_actual, _expected)
assert result == _reference and extended == _extended_reference
_units = ['n_unique_questions', 'n_unique_groups', 'n_seeds', 'n_prediction_rows']
assert _tables[0].loc[_units, 'count_or_fraction'].tolist() == [6, 3, 3, 18]
assert _tables[4][_units].values.tolist() == [[6, 3, 3, 18], [6, 3, 4, 24]]
assert _tables[1].n_questions.tolist() == [6, 6, 6]
assert _tables[1].seed.tolist() == [11, 23, 37]
_s = _reference['summary']
assert abs(_s['mean_route_error_rate_across_seeds'] - 5/18) < 1e-12
assert abs(_s['fraction_questions_ever_route_error'] - 5/6) < 1e-12
assert _s['mean_route_error_rate_across_seeds'] != _s['fraction_questions_ever_route_error']
assert abs(_tables[4].loc['4 seeds', 'mean_route_error_rate_across_seeds'] - 7/24) < 1e-12
assert _tables[4].fraction_questions_ever_route_error.tolist() == [5/6, 5/6]
assert _tables[2].denominator.tolist() == [
    '6 questions per seed; 3 equal-weight seeds', '6 unique questions']
assert len(_tables[3]) == 3 < len(_reference['per_question']) < len(fixture)
assert _tables[3].review_status.eq('not_reviewed').all()
assert not any(len(t) in (18, 24) for t in _tables)

# Observe calls made by the original cells: printing a claim is insufficient.
assert len(_calls) == 4
pd.testing.assert_frame_equal(_calls[0][0], _helper.make_fixture())
assert len(_calls[1][0]) == 24
assert _calls[1][0].duplicated(['seed', 'id']).sum() == 6
assert _calls[1][1].startswith('Duplicate key (seed, id)')
assert _calls[2][1] is None
pd.testing.assert_frame_equal(_calls[2][0], fixture.sample(frac=1, random_state=523))
assert not _calls[2][0].equals(fixture)
assert _original_analyze(_calls[2][0]) == _reference
pd.testing.assert_frame_equal(_calls[3][0], _extended_rows)
assert _calls[3][1] is None
print('AP583: child network guard, five displayed tables, duplicate and permutation checks PASS')
'''


@pytest.fixture(scope="module")
def executed():
    before = NOTEBOOK.read_bytes()
    book = nbformat.reads(before.decode(), as_version=4)
    # Saved outputs/execution counts cannot provide evidence for this test.
    for cell in book.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    book.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    book.cells.append(nbformat.v4.new_code_cell(CHECKS))
    manager = AsyncKernelManager(kernel_name="python3")
    manager.kernel_spec.argv = [
        sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"
    ]
    client = NotebookClient(
        book, km=manager, timeout=120, kernel_name="python3",
        resources={"metadata": {"path": str(ROOT)}},
    )
    try:
        # Explicit repo interpreter, independent of a system kernelspec's argv.
        output = client.execute(cleanup_kc=True)
    finally:
        assert sha256(NOTEBOOK.read_bytes()).digest() == sha256(before).digest()
    return output


def test_run_all_clean_kernel_with_table_and_branch_parity(executed):
    codes = [c for c in executed.cells if c.cell_type == "code"]
    assert [c.execution_count for c in codes] == list(range(1, len(codes) + 1))
    assert not any(o.output_type == "error" for c in codes for o in c.outputs)
    streams = "".join(o.text for c in codes for o in c.outputs if o.output_type == "stream")
    assert "AP583: child network guard, five displayed tables, duplicate and permutation checks PASS" in streams
    assert "Expected duplicate rejection: Duplicate key (seed, id)" in streams
    assert "Permutation invariant; repeated fit is not a new question" in streams


def test_rendered_tables_are_visible_and_preview_is_bounded(executed):
    html = [o.data["text/html"] for c in executed.cells if c.cell_type == "code"
            for o in c.outputs if o.output_type in ("display_data", "execute_result")
            and "text/html" in o.data]
    assert len(html) == 5
    for marker in ("n_unique_questions", "n_unique_groups", "n_seeds", "n_prediction_rows"):
        assert marker in html[0] and marker in html[4]
    assert "n_questions" in html[1] and "route_error_rate" in html[1]
    assert "6 questions per seed; 3 equal-weight seeds" in html[2]
    assert "6 unique questions" in html[2]
    assert html[3].count("not_reviewed") == 3
    assert "3 seeds" in html[4] and "4 seeds" in html[4]
