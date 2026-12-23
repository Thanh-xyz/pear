"""AP653: reconcile actual HTML (saved and clean in-process Run All), not markers."""
from contextlib import redirect_stdout
from copy import deepcopy
from html.parser import HTMLParser
from io import StringIO
from pathlib import Path
from unittest.mock import Mock

import nbformat
import pandas as pd
import pytest

from examples import cache_namespace_offline as harness
from src.chains import chain

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/cache_namespace_matrix_offline.ipynb"
ORDERS = ("full→hint", "hint→full")
REQUEST_COLUMNS = [
    "request_no", "label", "mode", "control", "force_tier", "tier", "cached",
    "route_reason", "model_calls_delta", "router_calls_delta",
    "model_calls_total", "router_calls_total",
]


class TableParser(HTMLParser):
    """Read displayed cells verbatim, including booleans/None; ignore row index."""

    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def rendered_tables(nb):
    frames = []
    for cell in nb.cells:
        for output in cell.get("outputs", []):
            assert output.output_type != "error"
            html = output.get("data", {}).get("text/html")
            if html is None:
                continue
            parser = TableParser()
            parser.feed(html if isinstance(html, str) else "".join(html))
            assert parser.rows and parser.rows[0][0] == ""
            frames.append(pd.DataFrame([r[1:] for r in parser.rows[1:]],
                                       columns=parser.rows[0][1:]))
    assert len(frames) == 4
    return frames


def as_displayed(frame):
    return frame.map(str).reset_index(drop=True)


def reconcile(nb, reports):
    summary, first, second, grouped = rendered_tables(nb)
    parsed = []
    expected_summary = []
    for order, table in zip(ORDERS, (first, second), strict=True):
        report = reports[order]
        assert len(table) == len(report["rows"]) == len(report["records"]) == 16
        expected = pd.DataFrame(report["rows"])
        expected.insert(0, "request_no", range(1, 17))
        expected["control"] = expected["force_tier"].fillna("auto")
        pd.testing.assert_frame_equal(table, as_displayed(expected[REQUEST_COLUMNS]))
        # The rendered table must agree with the ledger, not only notebook frames.
        for row, record in zip(table.to_dict("records"), report["records"], strict=True):
            for key in ("mode", "tier", "cached", "route_reason"):
                assert row[key] == str(record[key])
        numeric = [c for c in REQUEST_COLUMNS if c.endswith(("_delta", "_total"))]
        for column in numeric + ["request_no"]:
            table[column] = pd.to_numeric(table[column], errors="raise")
        assert set(table.cached) == {"True", "False"}
        table["cached"] = table.cached.map({"True": True, "False": False})
        for kind in ("model", "router"):
            assert table[f"{kind}_calls_delta"].cumsum().tolist() == table[f"{kind}_calls_total"].tolist()
            assert table[f"{kind}_calls_delta"].sum() == len(report[f"{kind}_calls"])
        assert table.cached.sum() == report["stats"]["cache_hits"]
        assert len(report["model_calls"]) == len(report["factory_calls"])
        assert report["factory_calls"] == [r["tier"] for r in report["model_calls"]]
        # Lookup bypass is NOT write bypass: auto reads the newly forced result,
        # within its own mode. This observes existing behavior, not a new policy.
        for index in table.index[table.label == "forced"]:
            forced, after = table.loc[index], table.loc[index + 1]
            assert not forced.cached and forced.router_calls_delta == 0
            assert forced.model_calls_delta > 0
            assert forced.route_reason == f"forced:{forced.control}"
            assert after.label == "auto_after_force" and after.control == "auto"
            assert after.cached and after["mode"] == forced["mode"] and after.tier == forced.tier
            assert after.model_calls_delta == after.router_calls_delta == 0
            assert report["rows"][index + 1]["answer"] == report["rows"][index]["answer"]
        table["order"] = order
        parsed.append(table)
        expected_summary.append({
            "order": order, "requests": len(table), "cache_hits": int(table.cached.sum()),
            "model_generations": int(table.model_calls_delta.sum()),
            "factory_calls": len(report["factory_calls"]),
            "router_calls": int(table.router_calls_delta.sum()),
        })
    pd.testing.assert_frame_equal(summary, as_displayed(pd.DataFrame(expected_summary)))
    accounting = pd.concat(parsed, ignore_index=True)
    assert len(accounting) == 32
    recomputed = accounting.groupby(["order", "mode", "label"], sort=False).agg(
        requests=("cached", "size"), cache_hits=("cached", "sum"),
        model_generations=("model_calls_delta", "sum"),
        router_calls=("router_calls_delta", "sum"),
    ).reset_index()
    pd.testing.assert_frame_equal(grouped, as_displayed(recomputed))
    for column in ("requests", "cache_hits", "model_generations", "router_calls"):
        assert pd.to_numeric(grouped[column]).sum() == pd.to_numeric(summary[column]).sum()


@pytest.fixture(scope="module")
def offline_run():
    """Fresh globals/cleared outputs, no server kernel or network; capture real repr."""
    forbidden = Mock(side_effect=AssertionError("Network/default factory forbidden"))
    saved = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(saved)
    executed = deepcopy(saved)
    namespace = {"__name__": "__notebook__"}
    reports = {}
    original = harness.run_matrix

    def run_matrix(*, db_path, mode_order):
        assert db_path == ":memory:"
        report = original(db_path=db_path, mode_order=mode_order)
        reports["→".join(mode_order)] = report
        return report

    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(ROOT / "notebooks")
        for target in ("socket.socket.connect", "socket.socket.connect_ex", "socket.create_connection",
                       "socket.getaddrinfo", "socket.socket.bind", "socket.socket.listen"):
            patch.setattr(target, forbidden)
        patch.setattr(chain, "_default_client_factory", forbidden)
        patch.setattr(harness, "run_matrix", run_matrix)
        count = 0
        for index, cell in enumerate(executed.cells):
            if cell.cell_type != "code":
                continue
            count += 1
            cell.outputs = []
            cell.execution_count = count

            def display(*objects, **kwargs):
                for obj in objects:
                    if hasattr(obj, "_repr_html_"):
                        html = obj._repr_html_()
                        if html is not None:
                            cell.outputs.append(nbformat.v4.new_output(
                                "display_data", data={"text/html": html}))

            patch.setattr("IPython.display.display", display)
            stream = StringIO()
            with redirect_stdout(stream):
                exec(compile(cell.source, f"{NOTEBOOK.name}:cell{index}", "exec"), namespace)
            if stream.getvalue():
                cell.outputs.append(nbformat.v4.new_output("stream", name="stdout", text=stream.getvalue()))
        forbidden.assert_not_called()
    assert tuple(reports) == ORDERS
    return saved, executed, reports


@pytest.mark.parametrize("output", ["saved", "clean_run"])
def test_rendered_tables_reconcile_with_harness_and_ledger(offline_run, output):
    saved, executed, reports = offline_run
    reconcile(saved if output == "saved" else executed, reports)


@pytest.mark.parametrize("output", ["saved", "clean_run"])
@pytest.mark.parametrize("column,before,after", [
    ("cached", "False", "True"), ("mode", "full", "hint"),
    ("model_calls_delta", "1", "99"),
])
def test_corrupted_rendered_request_is_rejected(offline_run, output, column, before, after):
    saved, executed, reports = offline_run
    corrupted = deepcopy(saved if output == "saved" else executed)
    html_outputs = [o for c in corrupted.cells for o in c.get("outputs", [])
                    if "text/html" in o.get("data", {})]
    html = html_outputs[1].data["text/html"]
    parser = TableParser()
    parser.feed(html)
    # Change exactly one data cell by locating its first-row offset; not the index.
    header_end = html.index("</thead>")
    row_start = html.index("<tr>", header_end)
    row_end = html.index("</tr>", row_start)
    row = html[row_start:row_end]
    import re
    cells = list(re.finditer(r"<td>(.*?)</td>", row, flags=re.S))
    match = cells[parser.rows[0][1:].index(column)]
    assert match.group(1) == before
    pos = row_start + match.start(1)
    html_outputs[1].data["text/html"] = html[:pos] + after + html[pos + len(before):]
    assert "32 synthetic requests" in "".join(
        o.get("text", "") for c in corrupted.cells for o in c.get("outputs", []))
    with pytest.raises(AssertionError):
        reconcile(corrupted, reports)
