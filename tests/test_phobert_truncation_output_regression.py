"""AP607: reconcile rendered HTML, not the notebook's cached namespace.

The details view abbreviates hashes with pandas' display formatter. Compare that
visible representation exactly; parity additionally exposes the full SHA-256.
All expected values originate in AP219, never in notebook JSON/namespace data.
"""
from collections import Counter
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path
import re

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

from examples.phobert_truncation_offline import run_truncation


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/87_phobert_truncation_offline.ipynb"
DETAIL_COLUMNS = [
    "question_id", "question_sha256", "position", "fact", "backend",
    "max_length", "original_tokens", "retained_tokens", "dropped_tokens",
    "fact_retained", "routing_tier", "review_status",
]


class TableParser(HTMLParser):
    """Read pandas tables with stdlib; expand both header and index spans."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.section = None
        self.cell = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag in ("thead", "tbody"):
            self.section = tag
        elif tag == "tr":
            self.row = []
        elif tag in ("th", "td"):
            self.cell = []
            self.attrs = dict(attrs)

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("th", "td") and self.cell is not None:
            self.row.append(("".join(self.cell).strip(),
                             int(self.attrs.get("rowspan", 1)),
                             int(self.attrs.get("colspan", 1))))
            self.cell = None
        elif tag == "tr":
            self.rows.append((self.section, self.row))

    def grid(self, section):
        occupied = {}
        result = []
        for r, (_, cells) in enumerate(x for x in self.rows if x[0] == section):
            c = 0
            for text, height, width in cells:
                while (r, c) in occupied:
                    c += 1
                for dr in range(height):
                    for dc in range(width):
                        assert (r + dr, c + dc) not in occupied
                        occupied[r + dr, c + dc] = text
                c += width
            columns = [col for row, col in occupied if row == r]
            result.append([occupied[r, col] for col in range(max(columns) + 1)])
        return result


def html_tables(notebook):
    return [output["data"]["text/html"]
            for cell in notebook.cells if cell.cell_type == "code"
            for output in cell.get("outputs", [])
            if "text/html" in output.get("data", {})]


@pytest.fixture(scope="module")
def oracle():
    details = run_truncation()["details"].copy(deep=True)
    details["review_status"] = "not_reviewed"
    # Assemble keyed parity and cell counts independently of notebook transforms.
    grouped = {}
    counts = Counter()
    for row in details.to_dict("records"):
        key = (row["question_id"], row["question_sha256"], row["max_length"])
        grouped.setdefault(key, {})[row["backend"]] = row
        counts[row["backend"], row["fact_retained"], row["routing_tier"]] += 1
    parity_columns = pd.MultiIndex.from_tuples([
        ("fact_retained", "onnx"), ("fact_retained", "pytorch"),
        ("routing_tier", "onnx"), ("routing_tier", "pytorch"),
        ("agreement", "fact_retained"), ("agreement", "routing_tier"),
    ], names=[None, "backend"])
    keys = sorted(grouped)
    parity_values = []
    for key in keys:
        pair = grouped[key]
        values = [pair[b][field] for field in ("fact_retained", "routing_tier")
                  for b in ("onnx", "pytorch")]
        parity_values.append(values + [values[0] == values[1], values[2] == values[3]])
    parity = pd.DataFrame(parity_values, columns=parity_columns,
                          index=pd.MultiIndex.from_tuples(keys, names=[
                              "question_id", "question_sha256", "max_length"]))
    count_keys = [(backend, retained) for backend in ("onnx", "pytorch")
                  for retained in (False, True)]
    count_frame = pd.DataFrame(
        [[counts[b, f, tier] for tier in range(3)] for b, f in count_keys],
        index=pd.MultiIndex.from_tuples(count_keys, names=["backend", "fact_retained"]),
        columns=["Tier 0 / Local", "Tier 1 / Flash", "Tier 2 / Pro"],
    )
    assert len(details) == 24 and len(parity) == 12
    return {"details": details[DETAIL_COLUMNS], "parity": parity, "counts": count_frame}


@pytest.fixture(scope="module")
def fresh():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    # This cell runs INSIDE the new kernel before any notebook code. Jupyter's
    # existing control sockets remain usable; outbound connection/DNS is denied.
    guard = nbformat.v4.new_code_cell("""
import socket, sys, importlib.abc
def _deny_network(*args, **kwargs):
    raise AssertionError('AP607: network forbidden inside kernel')
socket.socket.connect = _deny_network
socket.socket.connect_ex = _deny_network
socket.create_connection = _deny_network
socket.getaddrinfo = _deny_network
class _RejectLiveDependencies(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {
            'requests', 'httpx', 'openai', 'anthropic', 'transformers',
            'torch', 'onnxruntime', 'huggingface_hub'
        }:
            raise AssertionError('AP607: live dependency forbidden: ' + fullname)
sys.meta_path.insert(0, _RejectLiveDependencies())
for _call, _args in [(socket.create_connection, (('example.invalid', 443),)),
                      (socket.getaddrinfo, ('example.invalid', 443))]:
    try:
        _call(*_args)
    except AssertionError as error:
        assert 'AP607' in str(error)
    else:
        raise AssertionError('network guard inactive')
""")
    notebook.cells.insert(0, guard)
    notebook = NotebookClient(
        notebook, timeout=120, kernel_name="python3",
        resources={"metadata": {"path": str(ROOT)}},
    ).execute()
    assert all(c.execution_count is not None for c in notebook.cells if c.cell_type == "code")
    assert not any(o.output_type == "error" for c in notebook.cells
                   if c.cell_type == "code" for o in c.get("outputs", []))
    return notebook


@pytest.fixture(params=["saved", "fresh"])
def rendered(request):
    notebook = (nbformat.read(NOTEBOOK, as_version=4) if request.param == "saved"
                else request.getfixturevalue("fresh"))
    return html_tables(notebook)


def reconcile(tables, oracle):
    # Exact schemas distinguish the full table from the selected/empty views.
    slots = {"details": 0, "parity": 1, "counts": 5}
    assert len(tables) == 6
    for name, slot in slots.items():
        actual = TableParser(tables[slot])
        expected = TableParser(oracle[name]._repr_html_())
        assert actual.grid("thead") == expected.grid("thead"), name
        rows = actual.grid("tbody")
        expected_rows = expected.grid("tbody")
        # Drop details' cosmetic RangeIndex; use semantic keys, reject duplicates.
        if name == "details":
            rows = [r[1:] for r in rows]
            expected_rows = [r[1:] for r in expected_rows]
            key = lambda r: (r[0], r[4], r[5])
        else:
            key = lambda r: tuple(r[:3 if name == "parity" else 2])
        actual_map = {key(r): r for r in rows}
        expected_map = {key(r): r for r in expected_rows}
        assert len(actual_map) == len(rows) == len(expected_rows), name
        assert actual_map == expected_map, name


def test_saved_and_clean_kernel_html_matches_helper(rendered, oracle):
    reconcile(rendered, oracle)


@pytest.mark.parametrize("column", ["routing_tier", "dropped_tokens"])
def test_html_only_cell_corruption_is_detected(rendered, oracle, column):
    altered = deepcopy(rendered)
    # Edit only one visible td in the first details row. JSON, notebook code,
    # cached namespace, table dimensions and every other HTML cell stay intact.
    index = DETAIL_COLUMNS.index(column)
    body = altered[0].index("<tbody>")
    cells = list(re.finditer(r"<td>(.*?)</td>", altered[0][body:], re.S))
    target = cells[index]
    start, end = body + target.start(1), body + target.end(1)
    altered[0] = altered[0][:start] + "99" + altered[0][end:]
    assert TableParser(altered[0]).grid("thead") == TableParser(rendered[0]).grid("thead")
    assert len(TableParser(altered[0]).grid("tbody")) == 24
    assert altered[1:] == rendered[1:]
    with pytest.raises(AssertionError, match="details"):
        reconcile(altered, oracle)
