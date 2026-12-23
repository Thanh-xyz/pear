"""AP669: independently enumerate completions behind saved and fresh HTML.

This is a small synthetic rendering oracle, not another production bounds
implementation. Known outcomes are pinned to the fixture; missingness and IDs
come from the rendered state ledger. No helper results/Python tables are read.
"""
from copy import deepcopy
from html.parser import HTMLParser
from itertools import product
from pathlib import Path
import re

import pytest


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/paired_missing_outcome_bounds_offline.ipynb"
SCOPE = ("001", "2", "3", "4")
SCENARIOS = {"asymmetric", "no_complete", "fully_observed"}
# Independently pinned known correctness, never imported from the bounds helper.
KNOWN = {
    "asymmetric": {("001", "left"): 0, ("001", "right"): 1,
                   ("2", "left"): 1, ("3", "left"): 1, ("4", "left"): 1},
    "no_complete": {},
    "fully_observed": {(i, side): int(side == "right" and i != "4")
                       for i in SCOPE for side in ("left", "right")},
}


class FrameHTML(HTMLParser):
    """Read text verbatim: automatic numeric inference would destroy '001'."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("th", "td"):
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("th", "td"):
            self.row.append("".join(self.cell).strip())
            self.cell = None
        elif tag == "tr":
            self.rows.append(self.row)


def parse_frame(html):
    parser = FrameHTML()
    parser.feed(html)
    header, *rows = parser.rows
    assert header[0] == ""
    assert all(len(row) == len(header) for row in rows)
    return [dict(zip(header[1:], row[1:])) for row in rows]


def html_outputs(nb):
    return [o["data"]["text/html"] for c in nb.cells if c.cell_type == "code"
            for o in c.outputs if "text/html" in o.get("data", {})]


@pytest.fixture(scope="module", params=["saved", "clean_kernel"])
def rendered(request):
    import nbformat
    from nbclient import NotebookClient

    nb = nbformat.read(NOTEBOOK, as_version=4)
    if request.param == "clean_kernel":
        # Discard persisted state explicitly; execute all cells in a new kernel.
        for cell in nb.cells:
            if cell.cell_type == "code":
                cell.outputs = []
                cell.execution_count = None
        nb = NotebookClient(nb, timeout=120, kernel_name="python3",
                            resources={"metadata": {"path": str(ROOT)}}).execute()
    code = [c for c in nb.cells if c.cell_type == "code"]
    assert all(c.execution_count is not None for c in code)
    assert not any(o.output_type == "error" for c in code for o in c.outputs)
    html = html_outputs(nb)
    assert len(html) == 4
    # Provenance, coverage, delta, state ledger: exact schemas checked below.
    text = "\n".join(c.source for c in nb.cells if c.cell_type == "markdown")
    assert "right minus left" in text
    assert "descriptive worst-case bounds, not CI or bootstrap" in text
    assert "not confidence intervals" in "\n".join(c.source for c in code)
    return html


def check_rendered(html):
    provenance, coverage, delta, states = map(parse_frame, html)
    assert len(provenance) == 1
    assert provenance[0]["review_status"] == "not_reviewed"
    assert int(provenance[0]["scope_n"]) == 4
    assert len(coverage) == 6 and len(delta) == 3 and len(states) == 12
    assert set(delta[0]) == {"scenario", "complete_pair_delta", "complete_pairs_n",
                             "scope_n", "coverage_fraction", "full_scope_lower",
                             "full_scope_upper"}
    assert set(states[0]) == {"scenario", "id", "left_state", "right_state"}
    assert set(coverage[0]) == {"scenario", "configuration", "scope_n", "n_present",
                                "n_absent", "n_present_unknown", "n_known"}
    assert {r["scenario"] for r in delta} == SCENARIOS
    assert {r["scenario"] for r in states} == SCENARIOS
    assert {(r["scenario"], r["configuration"]) for r in coverage} == {
        (s, side) for s in SCENARIOS for side in ("left", "right")}
    completions_n = {}
    for scenario in SCENARIOS:
        ledger = [r for r in states if r["scenario"] == scenario]
        assert len(ledger) == 4 and {r["id"] for r in ledger} == set(SCOPE)
        known, missing, complete = {}, [], []
        for row in ledger:
            identity = row["id"]
            both_known = True
            for side in ("left", "right"):
                key = (identity, side)
                state = row[side + "_state"]
                expected = "known" if key in KNOWN[scenario] else (
                    "unknown" if (scenario, identity, side) in {
                        ("asymmetric", "2", "right"),
                        ("no_complete", "001", "left")} else "absent")
                assert state == expected
                if state == "known":
                    known[key] = KNOWN[scenario][key]
                else:
                    missing.append(key)
                    both_known = False
            if both_known:
                complete.append(identity)
        for side in ("left", "right"):
            row, = [r for r in coverage if r["scenario"] == scenario
                    and r["configuration"] == side]
            counts = {state: sum(r[side + "_state"] == state for r in ledger)
                      for state in ("known", "unknown", "absent")}
            assert int(row["scope_n"]) == 4
            assert int(row["n_known"]) == counts["known"]
            assert int(row["n_present_unknown"]) == counts["unknown"]
            assert int(row["n_absent"]) == counts["absent"]
            assert int(row["n_present"]) == counts["known"] + counts["unknown"]
        deltas = []
        for bits in product((0, 1), repeat=len(missing)):
            outcome = {**known, **dict(zip(missing, bits))}
            deltas.append(sum(outcome[i, "right"] - outcome[i, "left"]
                              for i in SCOPE) / len(SCOPE))
        completions_n[scenario] = len(deltas)
        row, = [r for r in delta if r["scenario"] == scenario]
        assert int(row["scope_n"]) == len(SCOPE)
        assert float(row["full_scope_lower"]) == min(deltas)
        assert float(row["full_scope_upper"]) == max(deltas)
        assert int(row["complete_pairs_n"]) == len(complete)
        assert float(row["coverage_fraction"]) == len(complete) / len(SCOPE)
        if complete:
            expected = sum(known[i, "right"] - known[i, "left"]
                           for i in complete) / len(complete)
            assert float(row["complete_pair_delta"]) == expected
        else:
            assert row["complete_pair_delta"] == "None"  # not zero/NaN/empty
    return completions_n


def test_rendered_bounds_by_exhaustive_completions(rendered):
    assert check_rendered(rendered) == {
        "asymmetric": 8, "no_complete": 256, "fully_observed": 1}


def replace_cell(html, scenario, column, replacement):
    """Mutate an actual rendered td, not a Python result used by the notebook."""
    rows = parse_frame(html)
    index = list(rows[0]).index(column)
    hits = []

    def edit_row(match):
        text = match.group()
        if f"<td>{scenario}</td>" not in text:
            return text
        cells = list(re.finditer(r"<td>.*?</td>", text, re.S))
        target = cells[index]
        hits.append(True)
        return text[:target.start()] + f"<td>{replacement}</td>" + text[target.end():]

    result = re.sub(r"<tr(?:\s[^>]*)?>.*?</tr>", edit_row, html, flags=re.S)
    assert hits
    return result


@pytest.mark.parametrize("table,scenario,column,value", [
    (2, "asymmetric", "complete_pair_delta", "-1.0"),
    (2, "asymmetric", "full_scope_lower", "0.5"),
    (2, "asymmetric", "scope_n", "1"),
    (1, "asymmetric", "scope_n", "1"),
    (2, "no_complete", "complete_pair_delta", "0.0"),
    (3, "asymmetric", "id", "1"),
])
def test_negative_html_controls(rendered, table, scenario, column, value):
    changed = deepcopy(rendered)
    changed[table] = replace_cell(changed[table], scenario, column, value)
    with pytest.raises(AssertionError):
        check_rendered(changed)


def test_parser_keeps_leading_zero_ids_distinct():
    html = ("<table><tr><th></th><th>id</th></tr>"
            "<tr><th>0</th><td>001</td></tr>"
            "<tr><th>1</th><td>1</td></tr></table>")
    assert parse_frame(html) == [{"id": "001"}, {"id": "1"}]
