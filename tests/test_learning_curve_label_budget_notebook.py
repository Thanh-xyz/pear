"""AP582: execute the AP505 interface, not its previously saved markers."""
import base64
from copy import deepcopy
from hashlib import sha256
from html.parser import HTMLParser
from io import StringIO
from pathlib import Path
import sys

import nbformat
from nbclient import NotebookClient
from jupyter_client import KernelManager
import pandas as pd
import pytest

from examples import learning_curve_label_budget_offline as example


ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "notebooks/learning_curve_label_budget_offline.ipynb"
MANIFEST_COLUMNS = ["fraction", "n_train_groups", "n_train_rows", "fit_input_sha256"]

# Installed before notebook imports, inside the fresh child kernel. ZMQ's local
# transport is not Python socket.connect; project HTTP/DNS access is forbidden.
OFFLINE_SETUP = """
import socket
def deny_network(*args, **kwargs):
    raise AssertionError('AP582 network forbidden')
socket.socket.connect = deny_network
socket.socket.connect_ex = deny_network
socket.create_connection = deny_network
socket.getaddrinfo = deny_network
for probe in (lambda: socket.socket().connect(('192.0.2.1', 443)),
              lambda: socket.socket().connect_ex(('192.0.2.1', 443)),
              lambda: socket.create_connection(('192.0.2.1', 443)),
              lambda: socket.getaddrinfo('example.invalid', 443)):
    try:
        probe()
    except AssertionError as exc:
        assert str(exc) == 'AP582 network forbidden'
    else:
        raise AssertionError('network guard ineffective')
import pandas as pd
pd.set_option('display.max_columns', None)
pd.set_option('display.max_rows', None)
pd.set_option('display.max_colwidth', None)
pd.set_option('display.precision', 17)
"""


class DisplayTable(HTMLParser):
    """Read pandas' actual HTML cells without optional lxml/html5lib deps."""
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.cell = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th"):
            self.cell = StringIO()

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.write(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.rows[-1].append(self.cell.getvalue().strip())
            self.cell = None


def assert_table(html, expected):
    rows = DisplayTable(html).rows
    assert rows[0][1:] == expected.columns.tolist()
    assert [r[0] for r in rows[1:]] == [str(i) for i in expected.index]
    actual = pd.DataFrame([r[1:] for r in rows[1:]], columns=rows[0][1:])
    for column in expected:
        if pd.api.types.is_numeric_dtype(expected[column]):
            actual[column] = pd.to_numeric(actual[column], errors="raise")
    pd.testing.assert_frame_equal(actual, expected, check_dtype=False,
                                  check_exact=False, rtol=1e-13, atol=1e-15)


def assert_semantics(notebook, expected):
    codes = [c for c in notebook.cells if c.cell_type == "code"]
    assert all(c.execution_count is not None for c in codes)
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    tables = [o.data["text/html"] for o in outputs if "text/html" in o.get("data", {})]
    assert len(tables) == 2
    assert_table(tables[0], pd.DataFrame(expected["results"]))
    assert_table(tables[1], pd.DataFrame(expected["manifests"])[MANIFEST_COLUMNS])
    snapshots = [o.data["application/json"] for o in outputs
                 if "application/json" in o.get("data", {})]
    assert snapshots == [expected]
    text = "\n".join(o.get("text", "") for o in outputs)
    assert expected["fixture_sha256"] in text
    assert expected["evaluation_sha256"] in text
    assert "not_reviewed" in text
    source = "\n".join(c.source for c in notebook.cells)
    assert "Synthetic offline" in source and "week07:24" in source
    images = [o.data["image/png"] for o in outputs if "image/png" in o.get("data", {})]
    assert images
    assert all(base64.b64decode(image).startswith(b"\x89PNG\r\n\x1a\n") for image in images)

    train = pd.DataFrame(expected["fixture"]["train"])
    evaluation = expected["fixture"]["evaluation"]
    assert expected["evaluation_sha256"] == example.content_hash(evaluation)
    assert expected["review_status"] == "not_reviewed"
    assert [r["fraction"] for r in expected["results"]] == [.1, .25, .5, 1.]
    for result, manifest in zip(expected["results"], expected["manifests"]):
        fitted = train[train.id.isin(manifest["ids"])]
        assert manifest["fraction"] == result["fraction"]
        assert fitted.group_id.nunique() == manifest["n_train_groups"] == result["n_train_groups"]
        assert len(fitted) == manifest["n_train_rows"] == result["n_train_rows"] == result["row_label_budget"]
        assert manifest["fit_input_sha256"] == example.content_hash(fitted.to_dict("records"))
        assert manifest["evaluation_ids"] == [row["id"] for row in evaluation]
        assert len(manifest["predictions"]) == len(evaluation) == expected["n_evaluation_rows"]
        assert result["actual_row_fraction"] == len(fitted) / len(train)
    quarter = next(r for r in expected["results"] if r["fraction"] == .25)
    assert quarter["n_train_groups"] / train.group_id.nunique() == .25
    assert quarter["n_train_rows"] / len(train) == quarter["actual_row_fraction"] != .25


@pytest.fixture(scope="module")
def executed():
    before = PATH.read_bytes()
    notebook = nbformat.reads(before.decode(), as_version=4)
    nbformat.validate(notebook)
    for cell in notebook.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    notebook.cells.insert(0, nbformat.v4.new_code_cell(OFFLINE_SETUP))
    notebook.cells.append(nbformat.v4.new_code_cell(
        "display({'application/json': report}, raw=True)"))
    km = KernelManager(kernel_name="python3")
    km.kernel_spec.argv = [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"]
    try:
        client = NotebookClient(notebook, km=km, timeout=180,
                                resources={"metadata": {"path": str(ROOT)}})
        with client.setup_kernel(cleanup_kc=True):
            client.execute()
    finally:
        assert sha256(PATH.read_bytes()).digest() == sha256(before).digest()
    # Independent shared-logic replay is offline as well; patches stay local.
    with pytest.MonkeyPatch.context() as patch:
        import socket
        def deny(*args, **kwargs):
            raise AssertionError("AP582 parent network forbidden")
        patch.setattr(socket.socket, "connect", deny)
        patch.setattr(socket, "create_connection", deny)
        expected = example.run_example()
    return notebook, expected


def test_clean_kernel_displayed_budget_and_actual_fit_manifest(executed):
    assert_semantics(*executed)


@pytest.mark.parametrize("table,column,old,new", [
    (0, "fraction", "0.25", "0.20"),
    (0, "n_train_groups", "3", "4"),
    (0, "n_train_rows", "48", "49"),
    (0, "row_label_budget", "48", "49"),
    (0, "actual_row_fraction", None, "0.25"),
    (1, "fraction", "0.25", "0.20"),
    (1, "n_train_groups", "3", "4"),
    (1, "n_train_rows", "48", "49"),
    (1, "fit_input_sha256", None, "wrong-fit-hash"),
])
def test_semantic_oracle_rejects_wrong_display_despite_intact_markers(executed, table, column, old, new):
    notebook, expected = executed
    corrupted = deepcopy(notebook)
    tables = [o for c in corrupted.cells for o in c.get("outputs", [])
              if "text/html" in o.get("data", {})]
    html = tables[table].data["text/html"]
    parsed = DisplayTable(html).rows
    col = parsed[0].index(column)
    value = parsed[2][col]  # The measured 25%-group fit, not a string marker.
    if old is not None:
        assert float(value) == float(old)
    # Change one displayed cell only: report snapshot, printed hashes, PNG and
    # scope markers are deliberately untouched, as in the old test's blind spot.
    rows = html.split("<tr>")
    # Header has attributes (<tr style=...>); plain <tr> entries are data rows.
    cells = rows[2].split("<td>")
    assert cells[col].startswith(f"{value}</td>")
    cells[col] = cells[col].replace(f"{value}</td>", f"{new}</td>", 1)
    rows[2] = "<td>".join(cells)
    tables[table].data["text/html"] = "<tr>".join(rows)
    assert tables[table].data["text/html"] != html
    with pytest.raises(AssertionError):
        assert_semantics(corrupted, expected)
