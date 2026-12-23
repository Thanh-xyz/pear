"""AP615: check rendered HTML and artists at PNG export, in a fresh offline kernel."""
from copy import deepcopy
from html.parser import HTMLParser
import hashlib
import json
from pathlib import Path
import re

import pandas as pd
import pytest

from examples.chain_tail_latency_offline import run_example


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/91_chain_tail_dependence_offline.ipynb"

# Instrument only the in-memory copy. Capture artists at the actual PNG rendering
# boundary, rather than inspecting a later, potentially unrelated namespace.
PROBE = r'''
import socket
def _ap615_blocked(*args, **kwargs):
    raise AssertionError('AP615: network/live client forbidden')
socket.create_connection = _ap615_blocked
socket.getaddrinfo = _ap615_blocked
_ap615_connect = socket.socket.connect
_ap615_connect_ex = socket.socket.connect_ex
def _ap615_guard_connect(self, address):
    if self.family in (socket.AF_INET, socket.AF_INET6):
        _ap615_blocked()
    return _ap615_connect(self, address)
def _ap615_guard_connect_ex(self, address):
    if self.family in (socket.AF_INET, socket.AF_INET6):
        _ap615_blocked()
    return _ap615_connect_ex(self, address)
socket.socket.connect = _ap615_guard_connect
socket.socket.connect_ex = _ap615_guard_connect_ex
import examples.chain_tail_latency_offline as _ap615_harness
_ap615_generate = _ap615_harness.FakeClient.generate
_ap615_fake_calls = 0
def _ap615_fake_generate(self, prompt):
    global _ap615_fake_calls
    _ap615_fake_calls += 1
    return _ap615_generate(self, prompt)
_ap615_harness.FakeClient.generate = _ap615_fake_generate
from matplotlib.backend_bases import FigureCanvasBase
from IPython.display import display as _ap615_display
_ap615_print = FigureCanvasBase.print_figure
def _ap615_capture(self, *args, **kwargs):
    result = _ap615_print(self, *args, **kwargs)
    if kwargs.get('format') == 'png':
        payload = dict(tag='AP615_png', fake_calls=_ap615_fake_calls,
            title=self.figure._suptitle.get_text(), axes=[dict(
                title=ax.get_title(), xlabel=ax.get_xlabel(), ylabel=ax.get_ylabel(),
                legend=[t.get_text() for t in ax.get_legend().texts],
                lines=[dict(x=list(map(float, line.get_xdata())),
                            y=list(map(float, line.get_ydata()))) for line in ax.lines]
            ) for ax in self.figure.axes])
        _ap615_display({'application/json': payload}, raw=True)
    return result
FigureCanvasBase.print_figure = _ap615_capture
'''


class TableParser(HTMLParser):
    """Read actual pandas HTML cells without optional HTML parser dependencies."""

    def __init__(self):
        super().__init__()
        self.rows = []
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        if tag in ("th", "td"):
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("th", "td") and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        if tag == "tr":
            self.rows.append(self.row)


def parse_table(html):
    parser = TableParser()
    parser.feed(html)
    # Pandas renders the unnamed row index as the first th/td in each row.
    return pd.DataFrame([r[1:] for r in parser.rows[1:]], columns=parser.rows[0][1:])


def linear_quantile(values, q):
    """Independent order-statistic oracle; no harness/pandas quantile call."""
    ordered = sorted(float(v) for v in values if pd.notna(v))
    position = (len(ordered) - 1) * q
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (position - lower) * (ordered[upper] - ordered[lower])


@pytest.fixture(scope="module")
def rendered():
    import nbformat
    from nbclient import NotebookClient

    before = NOTEBOOK.read_bytes()
    notebook = nbformat.reads(before.decode(), as_version=4)
    # Do not allow stale saved outputs to masquerade as clean-kernel evidence.
    for cell in notebook.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    notebook.cells.insert(0, nbformat.v4.new_code_cell(PROBE))
    try:
        executed = NotebookClient(
            notebook, timeout=120, kernel_name="python3",
            resources={"metadata": {"path": str(ROOT)}},
        ).execute()
    finally:
        assert NOTEBOOK.read_bytes() == before, "source notebook bytes changed"
    outputs = [o for c in executed.cells if c.cell_type == "code" for o in c.outputs]
    assert all(c.execution_count is not None for c in executed.cells if c.cell_type == "code")
    assert not any(o.output_type == "error" for o in outputs)
    html = [o.data["text/html"] for o in outputs if "text/html" in o.get("data", {})]
    pngs = [o.data["image/png"] for o in outputs if "image/png" in o.get("data", {})]
    captures = [o.data["application/json"] for o in outputs
                if o.get("data", {}).get("application/json", {}).get("tag") == "AP615_png"]
    assert len(pngs) == len(captures) == 1
    assert len(pngs[0]) > 1000
    assert captures[0]["fake_calls"] == 1200
    return dict(html=html, capture=captures[0], sha256=hashlib.sha256(before).hexdigest())


@pytest.fixture(scope="module")
def oracle():
    return {missing: run_example(missing=missing) for missing in (False, True)}


def select_table(htmls, columns):
    matches = [parse_table(h) for h in htmls if all(f">{c}</th>" in h for c in columns)]
    assert len(matches) == 1, f"expected one rendered table for {columns}"
    return matches[0]


def check_tables(htmls, oracle):
    comparison = select_table(htmls, ["missing_latency", "e2e_proxy_p95_known_s"])
    requests = select_table(htmls, ["known_requests/requests"])
    steps = select_table(htmls, ["known/calls"])
    assert (len(comparison), len(requests), len(steps)) == (4, 4, 12)
    keys = ["missing_latency", "schedule"]
    assert not comparison.duplicated(keys).any()
    assert not requests.duplicated(keys).any()
    assert not steps.duplicated(keys + ["step"]).any()
    comparison = comparison.set_index(keys)
    requests = requests.set_index(keys)
    steps = steps.set_index(keys + ["step"])
    for missing, data in oracle.items():
        for schedule in ("aligned", "disjoint"):
            key = (str(missing), schedule)
            totals = data["requests"].loc[lambda f: f.schedule.eq(schedule), "latency_s"]
            known = int(totals.notna().sum())
            assert known == (99 if missing else 100)
            assert len(totals) == 100
            assert not totals.dropna().eq(0).any()
            row = comparison.loc[key]
            assert float(row.e2e_proxy_p50_known_s) == pytest.approx(linear_quantile(totals, .5))
            assert float(row.e2e_proxy_p95_known_s) == pytest.approx(linear_quantile(totals, .95))
            assert float(row.sum_step_p95_known_s) == 30.
            assert linear_quantile(totals, .95) == (30. if schedule == "aligned" else 12.)
            coverage = requests.loc[key]
            assert int(coverage.known_requests) == known
            assert int(coverage.requests) == 100
            assert coverage["known_requests/requests"] == f"{known}/100"
            assert float(coverage.coverage) == pytest.approx(known / 100)
            for step in ("analyze", "solve", "verify"):
                calls = data["traces"].loc[lambda f: f.schedule.eq(schedule) & f.step.eq(step), "latency_s"]
                expected_known = 99 if missing and step == "analyze" else 100
                assert calls.notna().sum() == expected_known
                coverage = steps.loc[key + (step,)]
                assert int(coverage.known) == expected_known
                assert int(coverage.calls) == len(calls) == 100
                assert coverage["known/calls"] == f"{expected_known}/100"
                assert float(coverage.coverage) == pytest.approx(expected_known / 100)


def check_plot(capture, oracle):
    assert "not measured wall-clock" in capture["title"]
    assert len(capture["axes"]) == 2
    for ax, (missing, data) in zip(capture["axes"], oracle.items()):
        assert ax["title"] == f"missing_latency={missing}"
        assert "seconds" in ax["xlabel"] and "synthetic serial telemetry" in ax["xlabel"]
        assert ax["ylabel"] == "Known requests (count)"
        assert len(ax["lines"]) == len(ax["legend"]) == 2
        for index, schedule in enumerate(("aligned", "disjoint")):
            totals = data["requests"].loc[lambda f: f.schedule.eq(schedule), "latency_s"].dropna()
            counts = {value: list(totals).count(value) for value in sorted(set(totals))}
            line = ax["lines"][index]
            assert line["x"] == list(counts)
            assert line["y"] == list(counts.values())
            assert sum(line["y"]) == (99 if missing else 100) == len(totals)
            assert ax["legend"][index] == f"{schedule}: known {len(totals)}/100 requests"


def test_rendered_html_quantiles_and_coverage(rendered, oracle):
    check_tables(rendered["html"], oracle)


def test_png_export_distribution_and_denominators(rendered, oracle):
    check_plot(rendered["capture"], oracle)


@pytest.mark.parametrize("mutation", ["swap_p95", "request_coverage", "step_coverage"])
def test_html_negative_controls(rendered, oracle, mutation):
    htmls = list(rendered["html"])
    for index, html in enumerate(htmls):
        if mutation == "swap_p95" and ">missing_latency</th>" in html and ">e2e_proxy_p95_known_s</th>" in html:
            htmls[index] = html.replace("e2e_proxy_p95_known_s", "AP615_SWAP").replace(
                "sum_step_p95_known_s", "e2e_proxy_p95_known_s").replace("AP615_SWAP", "sum_step_p95_known_s")
            break
        marker = "known_requests/requests" if mutation == "request_coverage" else "known/calls"
        if mutation != "swap_p95" and f">{marker}</th>" in html:
            htmls[index], count = re.subn(r">99</td>", ">100</td>", html, count=1)
            assert count == 1
            break
    else:
        pytest.fail("negative control did not mutate rendered HTML")
    with pytest.raises(AssertionError):
        check_tables(htmls, oracle)


def test_png_negative_control(rendered, oracle):
    capture = deepcopy(rendered["capture"])
    capture["axes"][1]["lines"][1]["y"][0] += 1
    with pytest.raises(AssertionError):
        check_plot(capture, oracle)
