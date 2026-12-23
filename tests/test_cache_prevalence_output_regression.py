"""AP605: independent formulas against rendered HTML and PNG-export inputs.

Instrumentation lives only in the fresh kernel, never in the notebook source.
The savefig hook records the actual artists at PNG export, not audit_payload.
"""
from copy import deepcopy
from hashlib import sha256
from html.parser import HTMLParser
import base64
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/cache_prevalence_shift_offline.ipynb"
RATES = ("correct_given_paraphrase", "wrong_given_paraphrase",
         "false_given_adversarial")


class TableParser(HTMLParser):
    """Read pandas HTML cells, including headers, without optional lxml."""

    def __init__(self, html):
        super().__init__()
        self.rows = []
        self.cell = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("th", "td"):
            self.cell = ""

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag in ("th", "td") and self.cell is not None:
            self.row.append(self.cell.strip())
            self.cell = None
        elif tag == "tr":
            self.rows.append(self.row)


def table(nb, required):
    matches = []
    for cell in nb.cells:
        for output in cell.get("outputs", []):
            html = output.get("data", {}).get("text/html", "")
            if not html:
                continue
            rows = TableParser(html).rows
            if rows and required in rows[0]:
                headers = rows[0]
                matches.append([dict(zip(headers, row)) for row in rows[1:]])
    assert len(matches) == 1
    return matches[0]


def check_tables(nb):
    conditional = table(nb, "conditional_probability")
    assert len(conditional) == 3
    assert {r["rate"] for r in conditional} == set(RATES)
    for row in conditional:
        hits, queries = int(row["observed_hits"]), int(row["observed_pair_queries"])
        assert (hits, queries) == (1, 2)
        assert float(row["conditional_probability"]) == hits / queries == .5
    rows = table(nb, "correct_entry_precision")
    assert [float(r["paraphrase_weight"]) for r in rows] == [0, .1, .25, .5, .75, .9, 1]
    for row in rows:
        p = float(row["paraphrase_weight"])
        expected = {
            "adversarial_weight": 1 - p,
            "hypothetical_requests": 100,
            "expected_correct_hits_per_100_requests": 50 * p,
            "expected_wrong_entry_hits_per_100_requests": 50 * p,
            "expected_adversarial_false_hits_per_100_requests": 50 * (1 - p),
            "expected_total_hits_per_100_requests": 50 * (1 + p),
            "correct_entry_precision": p / (1 + p),
            "coverage_per_request": (1 + p) / 2,
        }
        for name, value in expected.items():
            # pandas HTML displays six decimal places by default.
            assert float(row[name]) == pytest.approx(value, abs=5.1e-7), name


def check_plot(export):
    axes = export["axes"]
    assert len(axes) == 2
    x = [0, .1, .25, .5, .75, .9, 1]
    expected_labels = [
        ["Correct-entry precision: correct / all hits", "Coverage: all hits / requests"],
        list(RATES),
    ]
    for i, ax in enumerate(axes):
        assert ax["xlabel"] == "Paraphrase prevalence [fraction of requests]"
        assert ax["ylabel"] == ("Expected proportion [0–1]" if i == 0
                                  else "Conditional hit probability [0–1]")
        assert ax["xlim"] == [0, 1]
        assert ax["ylim"] == [0, 1.05]
        assert ax["legend"] == expected_labels[i]
        assert [line["label"] for line in ax["lines"]] == expected_labels[i]
        for j, line in enumerate(ax["lines"]):
            assert line["x"] == x
            expected = ([p / (1 + p) for p in x] if j == 0 else
                        [(1 + p) / 2 for p in x]) if i == 0 else [.5] * len(x)
            assert line["y"] == pytest.approx(expected)
    assert axes[0]["lines"][0]["y"] != axes[0]["lines"][1]["y"]


@pytest.fixture(scope="module")
def rendered():
    before = NOTEBOOK.read_bytes()
    nb = nbformat.reads(before.decode(), as_version=4)
    guard = nbformat.v4.new_code_cell('''
import socket
def denied(*args, **kwargs):
    raise AssertionError('AP605 socket/DNS forbidden')
socket.socket.connect = denied
socket.socket.connect_ex = denied
socket.create_connection = denied
socket.getaddrinfo = denied
import matplotlib
matplotlib.use('Agg')
from matplotlib.figure import Figure
from IPython.display import display, JSON
import hashlib
_savefig = Figure.savefig
def capture_export(self, target, *args, **kwargs):
    result = _savefig(self, target, *args, **kwargs)
    axes = []
    for ax in self.axes:
        axes.append(dict(xlabel=ax.get_xlabel(), ylabel=ax.get_ylabel(),
            xlim=list(ax.get_xlim()), ylim=list(ax.get_ylim()),
            legend=[t.get_text() for t in ax.get_legend().get_texts()],
            lines=[dict(label=line.get_label(), x=line.get_xdata().tolist(),
                        y=line.get_ydata().tolist()) for line in ax.lines]))
    display(JSON({'ap605_export': dict(axes=axes,
        png_sha256=hashlib.sha256(target.getvalue()).hexdigest())}))
    return result
Figure.savefig = capture_export
assert socket.socket.connect is denied and socket.getaddrinfo is denied
''')
    nb.cells.insert(0, guard)
    executed = NotebookClient(nb, timeout=120, kernel_name="python3",
                             resources={"metadata": {"path": str(ROOT)}}).execute()
    assert NOTEBOOK.read_bytes() == before
    outputs = [o for c in executed.cells for o in c.get("outputs", [])]
    assert not any(o.output_type == "error" for o in outputs)
    exports = [o["data"]["application/json"]["ap605_export"] for o in outputs
               if "ap605_export" in o.get("data", {}).get("application/json", {})]
    assert len(exports) == 1
    pngs = [base64.b64decode(o["data"]["image/png"]) for o in outputs
            if "image/png" in o.get("data", {})]
    assert len(pngs) == 1 and pngs[0].startswith(b"\x89PNG\r\n\x1a\n")
    assert sha256(pngs[0]).hexdigest() == exports[0]["png_sha256"]
    return executed, exports[0]


def test_rendered_tables_independent_formulas(rendered):
    check_tables(rendered[0])
    check_tables(nbformat.read(NOTEBOOK, as_version=4))


def test_png_export_artists_and_legends(rendered):
    check_plot(rendered[1])


def test_no_hit_and_missing_outputs(rendered):
    # Inspect the individually displayed results, deliberately not audit_payload.
    results = [o.get("data", {}).get("application/json", {})
               for c in rendered[0].cells for o in c.get("outputs", [])]
    no_hit, = [r["analytical_no_hit_case"] for r in results if "analytical_no_hit_case" in r]
    assert no_hit["correct_entry_precision"] is None
    assert no_hit["expected_hits_per_request"] == 0
    missing, = [r for r in results if "status" in r and "reason" in r]
    assert missing["status"] == "undefined; projection rejected"
    assert "conditional rates" in missing["reason"]


def test_negative_control_html_precision_is_not_coverage(rendered):
    corrupted = deepcopy(rendered[0])
    changed = False
    for cell in corrupted.cells:
        for output in cell.get("outputs", []):
            data = output.get("data", {})
            html = data.get("text/html", "")
            if "correct_entry_precision" not in html:
                continue
            parsed = TableParser(html).rows
            index = parsed[0].index("correct_entry_precision")
            coverage = parsed[0].index("coverage_per_request")
            for row in parsed[1:]:
                row[index] = row[coverage]
            data["text/html"] = "<table>" + "".join(
                "<tr>" + "".join(f"<th>{v}</th>" for v in row) + "</tr>"
                for row in parsed) + "</table>"
            changed = True
    assert changed
    with pytest.raises(AssertionError, match="correct_entry_precision"):
        check_tables(corrupted)


@pytest.mark.parametrize("mutation", ["percent_data", "percent_axis", "lost_legend", "precision_as_coverage"])
def test_negative_control_plot(rendered, mutation):
    export = deepcopy(rendered[1])
    ax = export["axes"][0]
    if mutation == "percent_data":
        ax["lines"][0]["y"] = [100 * y for y in ax["lines"][0]["y"]]
    elif mutation == "percent_axis":
        ax["ylabel"] = "Expected proportion [%]"
    elif mutation == "lost_legend":
        export["axes"][1]["legend"].pop()
    else:
        ax["lines"][0]["y"] = ax["lines"][1]["y"][:]
    with pytest.raises(AssertionError):
        check_plot(export)
