"""AP581: execute AP504 offline, then check the tables actually displayed."""
from copy import deepcopy
from html.parser import HTMLParser
import json
from pathlib import Path
import sys

import nbformat
from nbclient import NotebookClient
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpec
import pandas as pd
import pytest

from examples.self_consistency_cluster_units_offline import run_example


ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "notebooks/self_consistency_cluster_units_offline.ipynb"
MIME = "application/vnd.ap581.dataframe+json"
FIXTURE_HASH = "73725b1ba09caf49aef03c9271e805c32068f3ba0c2b98f774ad79eb25797c79"

# Runs before any notebook code, inside the fresh child kernel. ZMQ's native
# transport still carries Jupyter messages; Python network access is denied.
BOOTSTRAP = r'''
import sys, socket, json
def _deny_network(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname",
                 "socket.gethostbyaddr", "socket.sendto", "socket.sendmsg"}:
        raise RuntimeError("AP581 network disabled")
    if event == "socket.__new__" and args[1] in (socket.AF_INET, socket.AF_INET6):
        raise RuntimeError("AP581 network disabled")
sys.addaudithook(_deny_network)
for _address in ("127.0.0.1", "example.invalid"):
    try:
        socket.create_connection((_address, 443), timeout=0.1)
    except RuntimeError as exc:
        assert str(exc) == "AP581 network disabled"
    else:
        raise AssertionError("network guard failed")
import pandas as pd
from IPython.core.formatters import BaseFormatter
get_ipython().run_line_magic("matplotlib", "inline")
class _DataFrameJSONFormatter(BaseFormatter):
    # JSON bundles contain objects, not BaseFormatter's default text strings.
    _return_type = dict

    def __call__(self, obj):
        # Do not fall back to another object's _repr_ (notably Figure).
        if not isinstance(obj, pd.DataFrame):
            return None
        return super().__call__(obj)

_formatter = _DataFrameJSONFormatter()
_formatter.for_type(pd.DataFrame, lambda frame: json.loads(
    frame.to_json(orient="split", double_precision=15)))
get_ipython().display_formatter.formatters[
    "application/vnd.ap581.dataframe+json"] = _formatter
print("AP581 fresh kernel", sys.executable)
'''


class _TableCells(HTMLParser):
    """Extract rendered cell text without optional HTML parser dependencies."""

    def __init__(self, html):
        super().__init__()
        self.cells = []
        self.current = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag in ("th", "td"):
            self.current = []

    def handle_data(self, data):
        if self.current is not None:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag in ("th", "td") and self.current is not None:
            self.cells.append("".join(self.current).strip())
            self.current = None


def _assert_displayed_table(bundle, expected):
    expected_html = expected._repr_html_()
    payload = bundle[MIME]
    actual = pd.DataFrame(payload["data"], columns=payload["columns"],
                          index=payload["index"])
    # JSON has no index name/dtype metadata, but values and labels must match.
    expected = expected.rename_axis(None)
    pd.testing.assert_frame_equal(actual, expected, check_dtype=False,
                                  rtol=1e-13, atol=1e-14)
    assert _TableCells(bundle["text/html"]).cells == _TableCells(
        expected_html).cells, "rendered HTML table differs"


@pytest.fixture(scope="module")
def executed(tmp_path_factory):
    import os

    temporary = tmp_path_factory.mktemp("ap581-kernel")
    before = PATH.read_bytes()
    notebook = nbformat.reads(before.decode(), as_version=4)
    nbformat.validate(notebook)
    for cell in notebook.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    assert all(not c.outputs and c.execution_count is None
               for c in notebook.cells if c.cell_type == "code")
    notebook.cells.insert(0, nbformat.v4.new_code_cell(BOOTSTRAP))
    # In-memory spec: no `ipykernel install`, no dependency on named kernels.
    manager = KernelManager(connection_file=str(temporary / "connection.json"))
    manager._kernel_spec = KernelSpec(
        argv=[sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
        display_name="AP581 temporary", language="python")
    env = os.environ.copy()
    for name in ("IPYTHONDIR", "JUPYTER_CONFIG_DIR", "JUPYTER_DATA_DIR",
                 "JUPYTER_RUNTIME_DIR", "MPLCONFIGDIR", "XDG_CACHE_HOME"):
        env[name] = str(temporary / name.lower())
    env.update(MPLBACKEND="Agg", PYTHONDONTWRITEBYTECODE="1")
    client = NotebookClient(notebook, km=manager, timeout=120,
                            resources={"metadata": {"path": str(ROOT)}})
    try:
        client.execute(env=env)
    finally:
        # A supplied manager belongs to us, including on execution failure.
        if manager.has_kernel:
            manager.shutdown_kernel(now=True)
        manager.cleanup_resources()
        assert PATH.read_bytes() == before, "source notebook was modified"
    code = [c for c in notebook.cells if c.cell_type == "code"]
    assert all(c.execution_count is not None for c in code)
    assert not any(o.output_type == "error" for c in code for o in c.outputs)
    stream = "".join(o.text for c in code for o in c.outputs
                     if o.output_type == "stream")
    assert f"AP581 fresh kernel {sys.executable}" in stream
    assert FIXTURE_HASH in stream
    bundles = [o.data for c in code for o in c.outputs
               if o.output_type in ("display_data", "execute_result")]
    assert any("image/png" in b for b in bundles)
    tables = [b for b in bundles if MIME in b]
    assert len(tables) == 3
    return tables


def test_clean_run_displayed_tables_and_question_estimand(executed):
    result = run_example()
    assert result["fixture_sha256"] == FIXTURE_HASH
    q = result["questions"]
    assert q.review_status.eq("not_reviewed").all()
    assert len(q) == q.group_id.nunique() == 24
    assert q.final_correct.sum() == 16
    assert q.calls.sum() == 96
    assert q.serial_latency_s.sum() == 120
    columns = ["question_id", "group_id", "gold", "final_answer", "final_correct",
               "final_tier", "calls", "serial_latency_s", "review_status"]
    _assert_displayed_table(executed[0], q[columns].head(12))
    aggregate = q.groupby("final_tier").agg(
        n_questions=("question_id", "size"), calls=("calls", "sum"),
        serial_latency_s=("serial_latency_s", "sum"))
    assert aggregate.to_dict("index") == {
        "flash": {"n_questions": 8, "calls": 48, "serial_latency_s": 72.0},
        "local": {"n_questions": 16, "calls": 48, "serial_latency_s": 48.0}}
    _assert_displayed_table(executed[1], aggregate)
    intervals = result["intervals"]
    _assert_displayed_table(executed[2], intervals)
    assert intervals.estimand.eq("equal-question final cascade accuracy").all()
    assert intervals.accuracy.eq(16 / 24).all()
    assert intervals.n_questions.eq(24).all()
    assert intervals.n_independent_groups.eq(24).all()
    assert intervals.n_vote_rows.tolist() == [96, 96, 192, 192]
    assert intervals.n_terminal_rows.tolist() == [72, 72, 144, 144]
    assert intervals.resampled_units.tolist() == [72, 24, 144, 24]
    assert intervals.control.tolist() == ["Original logs"] * 2 + [
        "Duplicated logs (not new calls)"] * 2
    assert intervals.method.tolist() == ["WRONG: iid terminal vote rows",
                                        "Question-group bootstrap"] * 2
    pd.testing.assert_series_equal(
        intervals.iloc[1][["accuracy", "ci_low", "ci_high", "width"]],
        intervals.iloc[3][["accuracy", "ci_low", "ci_high", "width"]],
        check_names=False)
    # No universal assertion about relative interval widths: constant-outcome
    # fixtures can have identical zero-width intervals (covered by helper tests).


@pytest.mark.parametrize("column,value", [("ci_low", -0.125),
                                          ("method", "Incorrect method label")])
@pytest.mark.parametrize("representation", ["payload", "html"])
def test_intervals_display_corruption_is_rejected(executed, column, value,
                                                 representation):
    expected = run_example()["intervals"]
    bundle = deepcopy(executed[2])
    if representation == "payload":
        bundle[MIME]["data"][0][bundle[MIME]["columns"].index(column)] = value
    else:
        changed = expected.copy()
        changed.loc[0, column] = value
        bundle["text/html"] = changed._repr_html_()
    with pytest.raises(AssertionError):
        _assert_displayed_table(bundle, expected)
