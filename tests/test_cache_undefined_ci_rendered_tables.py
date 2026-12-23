"""AP656: fresh-kernel presentation regression against the locked draw schedule.

Only synthetic fixtures are executed; no saved outputs or summary_frame oracle.
"""
from copy import deepcopy
from html.parser import HTMLParser
import json
import math
from pathlib import Path
import re

import nbformat
from nbclient import NotebookClient
import pytest

from examples.cache_bootstrap_undefined_replicates_offline import SCHEDULE


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/cache_bootstrap_undefined_replicates_offline.ipynb"
COLUMNS = (
    "scenario", "metric", "point_estimate", "point_denominator",
    "denominator_unit", "n_bootstrap", "n_valid_replicates",
    "undefined_fraction", "conditional_ci95", "zero_filled_ci95",
)
METRICS = ("hit_rate", "false_hit_rate_all_pairs", "correct_hit_precision",
           "evaluator_false_hit_rate")


class TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = []
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            self.cell = ""

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.row.append(self.cell.strip())
            self.cell = None
        elif tag == "tr":
            self.rows.append(self.row)


def percentile(values, probability):
    """Independent linear percentile, including the one-element boundary."""
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    low, high = math.floor(position), math.ceil(position)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def expected_rows():
    # Fixture-specific arithmetic, deliberately not the example's reference or
    # evaluator. Every draw has three pairs; index 0 hits, index 2 is negative.
    assert len(SCHEDULE) == 27 and all(len(draw) == 3 for draw in SCHEDULE)
    rows = []
    for scenario in ("sparse_hit", "all_miss"):
        sparse = scenario == "sparse_hit"
        values = [[] for _ in METRICS]
        for draw in SCHEDULE:
            hits = draw.count(0) if sparse else 0
            for target, value in zip(values, (
                hits / 3, 0., 1. if hits else None,
                0. if 2 in draw else None,
            )):
                target.append(value)
        for metric, raw, point, denominator, unit in zip(
            METRICS, values, (1 / 3 if sparse else 0., 0., 1. if sparse else None, 0.),
            (3, 3, 1 if sparse else 0, 1), ("pairs", "pairs", "hits", "pairs"),
        ):
            valid = [value for value in raw if value is not None]
            filled = [0. if value is None else value for value in raw]
            ci = [percentile(valid, p) for p in (.025, .975)] if valid else None
            rows.append(dict(zip(COLUMNS, (
                scenario, metric, point, denominator, unit, 27, len(valid),
                (27 - len(valid)) / 27, ci,
                [percentile(filled, p) for p in (.025, .975)],
            ))))
    return rows


@pytest.fixture(scope="module")
def executed(tmp_path_factory):
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    for cell in notebook.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    # Network guard runs INSIDE the new kernel, not just in the pytest process.
    guard = nbformat.v4.new_code_cell('''import socket
def _deny_network(*args, **kwargs):
    raise AssertionError("AP656 offline kernel forbids network")
socket.socket.connect = _deny_network
socket.socket.connect_ex = _deny_network
socket.create_connection = _deny_network
socket.getaddrinfo = _deny_network
try:
    socket.create_connection(("example.invalid", 443))
except AssertionError:
    pass
else:
    raise AssertionError("network guard inactive")
''')
    notebook.cells.insert(0, guard)
    # Observe the actual artists generated in THIS execution; do not replot.
    notebook.cells.append(nbformat.v4.new_code_cell('''from IPython.display import display
display({"application/json": {"ap656_chart": [
    {"title": ax.get_title(), "xlabel": ax.get_xlabel(),
     "ylabel": ax.get_ylabel(), "xlim": list(ax.get_xlim()),
     "legend": [t.get_text() for t in ax.get_legend().get_texts()],
     "labels": [t.get_text() for t in ax.get_yticklabels()],
     "bars": [[float(p.get_x()), float(p.get_width()), float(p.get_y())]
              for p in ax.patches]} for ax in fig.axes]}}, raw=True)
'''))
    NotebookClient(notebook, timeout=120, kernel_name="python3",
                   resources={"metadata": {"path": str(ROOT)}}).execute()
    assert all(c.execution_count is not None for c in notebook.cells if c.cell_type == "code")
    outputs = [o for c in notebook.cells for o in c.get("outputs", [])]
    assert not any(o.output_type == "error" for o in outputs)
    images = [o.data["image/png"] for o in outputs if "image/png" in o.get("data", {})]
    assert images and all(len(image) > 100 for image in images)
    path = tmp_path_factory.mktemp("ap656") / "executed.ipynb"
    nbformat.write(notebook, path)
    tables = [dict(o.data) for o in outputs
              if "point_denominator" in o.get("data", {}).get("text/html", "")]
    assert len(tables) == 1
    charts = [o.data["application/json"]["ap656_chart"] for o in outputs
              if "ap656_chart" in o.get("data", {}).get("application/json", {})]
    assert len(charts) == 1
    return tables[0], charts[0]


def assert_value(rendered, expected):
    if expected is None:
        assert rendered == "None", "undefined must stay explicitly None"
    elif isinstance(expected, str):
        assert rendered == expected
    elif isinstance(expected, list):
        assert json.loads(rendered) == pytest.approx(expected, abs=5e-6)
    else:
        assert float(rendered) == pytest.approx(expected, abs=5e-6)


def parse_text_rows(text):
    """Rejoin pandas' default wrapped column blocks by displayed row index."""
    records = {index: {} for index in range(8)}
    columns_seen = []
    active_columns = []
    block_indices = []
    for line in text.splitlines():
        tokens = re.findall(r"\[[^\]]*\]|\S+", line)
        if not tokens:
            continue
        if tokens[-1] == "\\":
            tokens.pop()
        if tokens[0] in COLUMNS:
            if active_columns:
                assert block_indices == list(range(8)), "incomplete text block"
            assert all(column in COLUMNS for column in tokens)
            active_columns = tokens
            columns_seen.extend(tokens)
            block_indices = []
        else:
            assert active_columns, "text row without column header"
            assert tokens[0].isdigit(), "unexpected/truncated text output"
            index = int(tokens[0])
            assert index in records and index not in block_indices
            assert len(tokens) == len(active_columns) + 1
            block_indices.append(index)
            for column, value in zip(active_columns, tokens[1:]):
                assert column not in records[index], "duplicate text column"
                records[index][column] = value
    assert block_indices == list(range(8))
    assert columns_seen == list(COLUMNS), "missing/reordered text columns"
    assert all(set(row) == set(COLUMNS) for row in records.values())
    return [[str(index)] + [records[index][column] for column in COLUMNS]
            for index in range(8)]


def check_table(output):
    parser = TableParser()
    parser.feed(output["text/html"])
    assert parser.rows[0] == [""] + list(COLUMNS)
    html_rows = parser.rows[1:]
    text_rows = parse_text_rows(output["text/plain"])
    for rows in (html_rows, text_rows):
        assert len(rows) == 8
        for index, (row, expected) in enumerate(zip(rows, expected_rows())):
            assert row[0] == str(index)
            assert len(row) == len(COLUMNS) + 1
            for column, actual in zip(COLUMNS, row[1:]):
                assert_value(actual, expected[column])


def test_rendered_html_and_text_match_independent_draws(executed):
    check_table(executed[0])


def test_actual_chart_artists_match_table_counts(executed):
    table, charts = executed
    check_table(table)
    assert len(charts) == 2, "both scenario axes must be present"
    assert [chart["title"].split(" |", 1)[0] for chart in charts] == [
        "sparse_hit", "all_miss",
    ]
    assert sum(len(chart["bars"]) for chart in charts) == 16
    expected = expected_rows()
    for index, chart in enumerate(charts):
        rows = expected[index * 4:(index + 1) * 4]
        assert rows[0]["scenario"] in chart["title"]
        assert "synthetic / not_reviewed" in chart["title"]
        assert chart["xlim"] == [0, 27]
        assert "count" in chart["xlabel"] and "27" in chart["xlabel"]
        assert "unitless" in chart["ylabel"]
        assert chart["legend"] == ["Defined replicates", "Undefined replicates"]
        assert chart["labels"] == ["Hit rate", "False hits / all pairs",
                                   "Correct-hit precision", "False hits / negatives"]
        assert len(chart["bars"]) == 8
        for i, row in enumerate(rows):
            valid = row["n_valid_replicates"]
            left, width, y = chart["bars"][i]
            other_left, other_width, other_y = chart["bars"][i + 4]
            assert (left, width) == (0, valid)
            assert (other_left, other_width) == (valid, 27 - valid)
            assert y == other_y


@pytest.mark.parametrize("keep", [(), (0,), (1,)])
def test_missing_chart_axis_negative_controls(executed, keep):
    table, charts = executed
    with pytest.raises(AssertionError, match="both scenario axes"):
        test_actual_chart_artists_match_table_counts(
            (table, [deepcopy(charts[index]) for index in keep]))


def test_text_only_mutation_negative_control(executed):
    output = deepcopy(executed[0])
    assert "None" in output["text/plain"]
    output["text/plain"] = output["text/plain"].replace("None", "0.0", 1)
    with pytest.raises(AssertionError):
        check_table(output)


@pytest.mark.parametrize("corruption", ["undefined_zero", "valid_total", "ci_bound"])
def test_output_mutation_negative_controls(executed, corruption):
    output = deepcopy(executed[0])
    old, new = {
        "undefined_zero": ("<td>None</td>", "<td>0.0</td>"),
        "valid_total": ("<td>23</td>", "<td>27</td>"),
        "ci_bound": ("<td>[1.0, 1.0]</td>", "<td>[0.5, 1.0]</td>"),
    }[corruption]
    assert old in output["text/html"]
    output["text/html"] = output["text/html"].replace(old, new, 1)
    with pytest.raises(AssertionError):
        check_table(output)
