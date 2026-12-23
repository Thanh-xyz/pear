"""AP636: independent rating oracle for clean-kernel rendered assignment tables.

Synthetic scores only: these are not additional ratings or human/judge evidence.
The oracle deliberately imports neither the harness nor its aggregation helpers.
"""
from copy import deepcopy
from html import escape
from html.parser import HTMLParser
from pathlib import Path
import re
from statistics import mean

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/tutor_rater_assignment_offline.ipynb"
CONFIGS = ("synthetic-A", "synthetic-B")
RATERS = ("synthetic-lenient", "synthetic-strict")
# Frozen per-item assignments (A reviewer, B reviewer), independently specified.
ASSIGNMENTS = {
    "unbalanced": ((0, 1), (0, 1), (0, 1), (1, 0)),
    "no_overlap": ((0, 1),) * 4,
}
PROVENANCE = {
    "seed": "529", "review_status": "not_reviewed",
    "packet_hash": "2b0ea14c37fd50019f89fff54d2f59be4e4ff01ed7991b18f6921798d2994cc3",
    "fixture_hash": "7bc16d1ea7509545b4128666fd293abd87b1e8527a31de5e20ee307fdd8444ad",
    "result_hash": "812cfb5bd28d2d3e2865caef9c99345e1e4815d42f56b532ef4e63668e66cdae",
}


def _ratings(panel):
    rows = []
    for item in range(4):
        for config in range(2):
            raters = range(2) if panel == "crossed" else (ASSIGNMENTS[panel][item][config],)
            for rater in raters:
                rows.append(dict(id=f"{item + 1:03d}", mode="full",
                                 reviewer=RATERS[rater], config=CONFIGS[config],
                                 score=((4, 5), (1, 2))[rater][config]))
    return rows


def _oracle(panel):
    rows = _ratings(panel)
    # Pair only the exact observed item/mode/reviewer keys, never rater alone.
    by_config = [{(r["id"], r["mode"], r["reviewer"]): r["score"]
                  for r in rows if r["config"] == config} for config in CONFIGS]
    pairs = [dict(zip(("id", "mode", "reviewer"), key), score_A=by_config[0][key],
                  score_B=by_config[1][key],
                  delta_B_minus_A=by_config[1][key] - by_config[0][key])
             for key in sorted(by_config[0].keys() & by_config[1].keys())]
    summary = dict(panel=panel, n_items=len({r["id"] for r in rows}),
                   n_ratings=len(rows), n_pairs=len(pairs),
                   n_paired_items=len({r["id"] for r in pairs}),
                   n_paired_raters=len({r["reviewer"] for r in pairs}),
                   raw_delta_B_minus_A=mean(by_config[1].values()) - mean(by_config[0].values()),
                   paired_delta_B_minus_A=mean(r["delta_B_minus_A"] for r in pairs) if pairs else None,
                   status="observed_pairs_only" if pairs else "not_identifiable_no_pairs")
    coverage = []
    for config in CONFIGS:
        for reviewer in RATERS:
            cell = [r for r in rows if r["config"] == config and r["reviewer"] == reviewer]
            coverage.append(dict(panel=panel, config=config, reviewer=reviewer,
                                 n_items=len({r["id"] for r in cell}), n_ratings=len(cell),
                                 mean_score=mean(r["score"] for r in cell) if cell else None))
    return summary, coverage, pairs


class _Table(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in {"th", "td"}:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in {"th", "td"} and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def _records(html):
    rows = _Table(html).rows
    assert rows and len(rows) > 1
    assert all(len(row) == len(rows[0]) for row in rows)
    columns = rows[0][1:]  # pandas' first column is the display index
    assert len(set(columns)) == len(columns)
    return [dict(zip(columns, row[1:])) for row in rows[1:]]


def _compare(actual, expected):
    assert len(actual) == len(expected)
    for row, oracle in zip(actual, expected):
        assert row.keys() == oracle.keys()
        for name, value in oracle.items():
            if value is None:
                assert row[name] in {"NaN", "null", "None"}
            elif isinstance(value, str):
                assert row[name] == value
            else:
                assert float(row[name]) == pytest.approx(value, abs=1e-9, rel=0)


def _check_html(htmls):
    assert len(htmls) == 4
    provenance, summary, coverage, pairs = map(_records, htmls)
    assert provenance == [PROVENANCE]
    expected = [_oracle(panel) for panel in ("unbalanced", "crossed", "no_overlap")]
    _compare(summary, [r[0] for r in expected])
    _compare(coverage, [cell for r in expected for cell in r[1]])
    _compare(pairs, expected[1][2])


GUARD = """
import socket
def _deny(*args, **kwargs):
    raise AssertionError('AP636 forbids network')
for _name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    if hasattr(socket.socket, _name):
        setattr(socket.socket, _name, _deny)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname',
              'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _deny)
# Ensure the guard is active without attempting any network IO.
try:
    socket.create_connection(('example.invalid', 443))
except AssertionError as exc:
    assert str(exc) == 'AP636 forbids network'
else:
    raise AssertionError('network guard inactive')
"""


@pytest.fixture(scope="module")
def presentation():
    original = NOTEBOOK.read_bytes()
    nb = nbformat.reads(original.decode(), as_version=4)
    nbformat.validate(nb)
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    try:
        NotebookClient(nb, timeout=120, kernel_name="python3", resources={
            "metadata": {"path": str(ROOT)}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == original
    codes = [c for c in nb.cells if c.cell_type == "code"]
    assert all(c.execution_count is not None for c in codes)
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    htmls = [o.data["text/html"] for o in outputs if "text/html" in o.get("data", {})]
    _check_html(htmls)
    return htmls


def test_clean_kernel_tables_match_independent_item_rater_oracle(presentation):
    _check_html(presentation)
    unbalanced, crossed, no_overlap = [_oracle(p)[0] for p in
                                      ("unbalanced", "crossed", "no_overlap")]
    assert unbalanced["raw_delta_B_minus_A"] == -0.5
    assert crossed["paired_delta_B_minus_A"] == 1
    assert (crossed["n_items"], crossed["n_ratings"], crossed["n_pairs"],
            crossed["n_paired_items"], crossed["n_paired_raters"]) == (4, 16, 8, 4, 2)
    assert no_overlap["paired_delta_B_minus_A"] is None
    assert no_overlap["status"] == "not_identifiable_no_pairs"


def _replace_cell(html, row_index, column, value):
    """Mutate the actual rendered HTML, not the result namespace or oracle."""
    rows = list(re.finditer(r"<tr\b[^>]*>.*?</tr>", html, re.S))
    names = _Table(html).rows[0]
    row = rows[row_index + 1]
    cells = list(re.finditer(r"<(?:th|td)\b[^>]*>.*?</(?:th|td)>", row.group(), re.S))
    cell = cells[names.index(column)]
    start, end = row.start() + cell.start(), row.start() + cell.end()
    return html[:start] + f"<td>{escape(str(value))}</td>" + html[end:]


@pytest.mark.parametrize("table,row,column,value", [
    (1, 0, "paired_delta_B_minus_A", 0),
    (1, 2, "paired_delta_B_minus_A", 0),
    (2, 9, "mean_score", 0),
    (1, 1, "n_paired_raters", 16),  # rating count is NOT independent reviewers
    (1, 1, "n_paired_raters", 8),   # pair count is NOT independent reviewers
    (1, 1, "n_items", 16),
    (1, 1, "n_paired_items", 8),
    (1, 0, "status", "observed_pairs_only"),
    (1, 0, "raw_delta_B_minus_A", 1),
    (1, 1, "n_pairs", 16),
    (2, 0, "n_ratings", 4),
    (3, 0, "score_B", 4),
    (3, 0, "id", "004"),
    (0, 0, "review_status", "reviewed"),
    (0, 0, "fixture_hash", "wrong"),
])
def test_rendered_output_mutation_rejected(presentation, table, row, column, value):
    corrupted = deepcopy(presentation)
    corrupted[table] = _replace_cell(corrupted[table], row, column, value)
    assert corrupted != presentation
    with pytest.raises(AssertionError):
        _check_html(corrupted)
