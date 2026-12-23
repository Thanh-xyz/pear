"""AP631: independent numeric oracles for saved and fresh-kernel HTML."""
from copy import deepcopy
import hashlib
from html import escape
from html.parser import HTMLParser
from pathlib import Path

import nbformat
import pytest
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/route_label3_denominators_offline.ipynb"
NULL = "unknown/null"
ROUTES = ("exact", "under_route", "over_route", "unsolvable_label3")
# Independent hand counts: valid, total, exact, under, over, label3.
COUNTS = {
    "full": (13, 16, 3, 4, 3, 3),
    "solvable": (10, 10, 3, 4, 3, 0),
    "solvable_plus_unknown": (10, 13, 3, 4, 3, 0),
    "solvable_plus_label3": (13, 13, 3, 4, 3, 3),
    "empty": (0, 0, 0, 0, 0, 0),
    "only_unknown": (0, 3, 0, 0, 0, 0),
    "only_label3": (3, 3, 0, 0, 0, 3),
}
SOURCES = {"A": (5, 6, 1, 3, 0, 1), "B": (4, 5, 1, 1, 1, 1),
           "<missing>": (4, 4, 1, 0, 2, 1), "unknown": (0, 1, 0, 0, 0, 0)}


class Tables(HTMLParser):
    """Keep cell text/axis labels, discard only styling/UUID attributes.

    Existing Styler emits the source sentinel as an unescaped <missing> tag;
    preserve it explicitly rather than silently conflating it with a blank.
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables = []
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.table = []
        elif tag == "tr":
            self.row = []
        elif tag in ("th", "td"):
            self.cell = ""
        elif tag == "missing" and self.cell is not None:
            self.cell += "<missing>"

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag in ("th", "td"):
            self.row.append(self.cell.strip())
            self.cell = None
        elif tag == "tr":
            self.table.append(self.row)
        elif tag == "table":
            self.tables.append(self.table)


def parse_html(html):
    parser = Tables()
    parser.feed(html)
    return parser.tables


def notebook_tables(nb):
    outputs = [o for c in nb.cells if c.cell_type == "code" for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    return [table for o in outputs
            for table in parse_html(o.get("data", {}).get("text/html", ""))]


def records(table):
    assert all(len(row) == len(table[0]) for row in table[1:])
    return [dict(zip(table[0][1:], row[1:])) for row in table[1:]]


def rate(n, d):
    return f"{n / d:.6f}" if d else NULL


def assert_oracle(tables):
    assert len(tables) == 10
    assert tables[0][0] == ["", "path", "sha256"]
    assert [r[1] for r in tables[0][1:]] == [
        "examples/route_label3_denominators_offline.py", "eval/error_analysis.py"]
    expected_coverage, expected_overall, expected_sources = [], [], []
    for scenario, counts in COUNTS.items():
        groups = [("overall", NULL, counts)]
        if scenario == "full":
            groups += [("source", source, c) for source, c in SOURCES.items()]
        for scope, source, (valid, total, *nums) in groups:
            common = dict(scenario=scenario, scope=scope, source=source)
            expected_coverage.append({**common, "numerator": str(valid),
                                      "denominator": str(total), "rate": rate(valid, total),
                                      "excluded_rows": str(total - valid)})
            for basis, denominator, routes in [
                ("all_valid_pairs", valid, ROUTES),
                ("conditional_solvable_pairs", valid - nums[3], ROUTES[:3]),
            ]:
                for route, numerator in zip(routes, nums):
                    row = {**common, "basis": basis, "route": route,
                           "numerator": str(numerator), "denominator": str(denominator),
                           "rate": rate(numerator, denominator)}
                    (expected_overall if scope == "overall" else expected_sources).append(row)
    assert records(tables[1]) == expected_coverage
    assert records(tables[7]) == expected_overall
    assert records(tables[8]) == expected_sources
    assert records(tables[2]) == [
        dict(id="synthetic-missing-label", source="A", predicted_tier="0", label=NULL),
        dict(id="synthetic-invalid-tier", source="B", predicted_tier="3", label="3"),
        dict(id="synthetic-missing-tier", source="unknown", predicted_tier=NULL, label="1"),
    ]
    matrices = [
        [[1, 1, 2, 1], [1, 1, 1, 1], [1, 1, 1, 1]],
        [[0] * 4 for _ in range(3)],
        [[0] * 4 for _ in range(3)],
        [[0, 0, 0, 1] for _ in range(3)],
    ]
    for table, matrix in zip(tables[3:7], matrices):
        assert table == [["routing_label", "0", "1", "2", "3"],
                         ["predicted_tier", "", "", "", ""],
                         *[[str(i), *map(str, row)] for i, row in enumerate(matrix)]]
    assert records(tables[9]) == [dict(
        id="synthetic-2-0", source=NULL, predicted_tier="2", label="0",
        correct_local="True", correct_flash="False", correct_pro="False",
        review_status="not_reviewed")]


@pytest.fixture(scope="module")
def saved_tables():
    return notebook_tables(nbformat.read(NOTEBOOK, as_version=4))


def test_saved_html_matches_independent_oracle(saved_tables):
    assert_oracle(saved_tables)


def test_fresh_kernel_html_matches_saved_and_independent_oracle(saved_tables):
    nb = nbformat.read(NOTEBOOK, as_version=4)
    # No output reuse: start a new kernel and execute every cell, in memory only.
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    fresh = NotebookClient(nb, timeout=120, kernel_name="python3",
                           resources={"metadata": {"path": str(ROOT)}}).execute()
    code = [c for c in fresh.cells if c.cell_type == "code"]
    assert [c.execution_count for c in code] == list(range(1, 6))
    actual = notebook_tables(fresh)
    assert_oracle(actual)
    # Provenance is historical metadata, not a numeric result: production may
    # have changed since this read-only notebook was saved. Verify the fresh
    # digest against disk, retain saved metadata, and compare every data cell.
    for row in actual[0][1:]:
        digest = hashlib.sha256((ROOT / row[1]).read_bytes()).hexdigest()
        assert row[2] == digest or (row[2].endswith("...") and
                                    len(row[2]) > 20 and digest.startswith(row[2][:-3]))
    assert [row[:2] for row in actual[0]] == [row[:2] for row in saved_tables[0]]
    assert actual[1:] == saved_tables[1:]


@pytest.mark.parametrize("mutation", ["transpose", "exclude_label3", "denominator",
                                      "zero_null", "correctness"])
def test_numeric_negative_controls_reject_corrupted_html(saved_tables, mutation):
    tables = deepcopy(saved_tables)
    if mutation == "transpose":
        matrix = [row[1:] for row in tables[3][2:]]
        tables[3] = [["predicted_tier", "0", "1", "2"],
                     ["routing_label", "", "", ""],
                     *[[str(i), *row] for i, row in enumerate(zip(*matrix))]]
    elif mutation == "exclude_label3":
        tables[1][1][4:8] = ["10", "16", "0.625000", "6"]
    elif mutation == "denominator":
        # Keep rate internally consistent: the independent population must catch it.
        tables[7][1][7:9] = ["10", "0.300000"]
    elif mutation == "zero_null":
        row = next(row for row in tables[7][1:] if row[-1] == NULL)
        row[-1] = "0.000000"
    else:
        tables[9][1][7] = "True"
    # Reparse actual corrupted HTML, not just an oracle-helper return value.
    html = "".join("<table>" + "".join(
        "<tr>" + "".join(f"<td>{escape(v)}</td>" for v in row) + "</tr>"
        for row in table) + "</table>" for table in tables)
    with pytest.raises(AssertionError):
        assert_oracle(parse_html(html))
