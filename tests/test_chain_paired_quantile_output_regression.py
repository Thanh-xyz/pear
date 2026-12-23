"""AP639: independent regression of rendered HTML and display-time artists.

Frozen eight-pair specification, manual linear quantiles, whole-cluster draws.
Expected values never come from analyze/run_example or the kernel namespace.
"""
import copy
import hashlib
from html.parser import HTMLParser
import json
import math
import os
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/chain_paired_quantile_estimands_offline.ipynb"
DQ = "Q95(B) - Q95(A) [ms]"
QD = "Q95(B - A) [ms]"
LO = "CI95 low: Q95(B)-Q95(A) [ms]"
HI = "CI95 high: Q95(B)-Q95(A) [ms]"
CONFIGS = ("C1", "C2", "C2-mix")
A = (100, 100, 100, 100, 100, 100, 1000, 1000)
MIX = (1000, 100, 100, 100, 100, 100, 100, 100)
GROUPS = ((0, 1, 2), (3, 4), (5, 6), (7,))


def _q(values, p=.95):
    ordered = sorted(values)
    h = (len(ordered) - 1) * p
    low, high = math.floor(h), math.ceil(h)
    return ordered[low] + (h - low) * (ordered[high] - ordered[low])


def _oracle(config):
    b = MIX if config == "C2-mix" else tuple(x + (50 if config == "C1" else 100) for x in A)
    # Flatten selected clusters, NOT a set of IDs: repeated groups must repeat
    # all their rows, with identical indices on both paired sides.
    rng = np.random.default_rng(517)
    draws = []
    for _ in range(999):
        selected = rng.integers(0, 4, size=4)
        ids = [i for g in selected for i in GROUPS[g]]
        draws.append(_q([b[i] for i in ids]) - _q([A[i] for i in ids]))
    return {"Q95(A) [ms]": _q(A), "Q95(B) [ms]": _q(b),
            DQ: _q(b) - _q(A), QD: _q([y - x for x, y in zip(A, b)]),
            LO: _q(draws, .025), HI: _q(draws, .975)}


class _Rows(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in {"td", "th"}:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in {"td", "th"} and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def _check_html(htmls):
    assert len(htmls) == 1
    rows = _Rows(htmls[0]).rows
    headers = ["", "A", "B", "questions (pairs)", "groups", "Q95(A) [ms]",
               "Q95(B) [ms]", DQ, QD, LO, HI]
    assert rows[0] == headers
    assert len(rows) == 4 and all(len(r) == len(headers) for r in rows)
    for config, cells in zip(CONFIGS, rows[1:]):
        row = dict(zip(headers, cells))
        assert row["A"] == "C0" and row["B"] == config
        assert int(row["questions (pairs)"]) == 8 and int(row["groups"]) == 4
        for column, expected in _oracle(config).items():
            assert float(row[column]) == pytest.approx(expected, abs=5.1e-7, rel=0)


def _check_artists(figures):
    assert len(figures) == 1 and len(figures[0]) == 1
    ax = figures[0][0]
    assert ax["title"] == "Synthetic only: Q95(B)-Q95(A) is not Q95(B-A)"
    assert ax["xlabel"] == "B vs A=C0; same 8 paired questions / 4 whole groups per comparison"
    assert ax["ylabel"] == "Latency estimand (ms); B minus A"
    assert ax["ticks"] == [f"{c} vs C0" for c in CONFIGS]
    assert ax["legend"] == ["95% whole-group bootstrap CI: Q95(B)-Q95(A)", DQ, QD]
    assert len(ax["bars"]) == 2
    for container, (column, offset) in zip(ax["bars"], ((DQ, -.2), (QD, .2))):
        assert container["label"] == column and len(container["rectangles"]) == 3
        for i, (config, rectangle) in enumerate(zip(CONFIGS, container["rectangles"])):
            np.testing.assert_allclose(rectangle, [i + offset, .4, 0, _oracle(config)[column]],
                                       atol=1e-10, rtol=0)
    # Every rendered collection is checked: vertical CIs AND horizontal caps.
    # No interval may be attached to the second (paired-change quantile) bar.
    assert len(ax["segments"]) == 6
    for i, config in enumerate(CONFIGS):
        result = _oracle(config)
        lo, hi = result[LO], result[HI]
        np.testing.assert_allclose(ax["segments"][2*i],
                                   [[[i-.2, lo], [i-.2, hi]]], atol=1e-10, rtol=0)
        np.testing.assert_allclose(ax["segments"][2*i+1],
                                   [[[i-.25, lo], [i-.15, lo]],
                                    [[i-.25, hi], [i-.15, hi]]], atol=1e-10, rtol=0)
    assert ax["lines"] == [[[0, 1], [0, 0]]]


GUARD = '''
import socket, json
def _ap639_block(*args, **kwargs):
    raise AssertionError('AP639 forbids network and DNS')
for _name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    if hasattr(socket.socket, _name):
        setattr(socket.socket, _name, _ap639_block)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _ap639_block)
try:
    socket.create_connection(('example.invalid', 443))
except AssertionError:
    pass
else:
    raise AssertionError('network guard inactive')
# The evaluator dependency sets matplotlib.use('Agg') on first import.
# Load that dependency under the network guard BEFORE configuring notebook
# display; otherwise it silently replaces inline after the capture is installed.
# The notebook still executes its own imports and every presentation cell.
import examples.chain_paired_quantile_estimands_offline
get_ipython().run_line_magic('matplotlib', 'inline')
import matplotlib.pyplot as _ap639_plt
from matplotlib.container import BarContainer as _ap639_BarContainer
_ap639_figures = []
_ap639_show = _ap639_plt.show
def _ap639_capture(*args, **kwargs):
    for number in _ap639_plt.get_fignums():
        f = _ap639_plt.figure(number)
        _ap639_figures.append([
            {'title': a.get_title(), 'xlabel': a.get_xlabel(), 'ylabel': a.get_ylabel(),
             'ticks': [t.get_text() for t in a.get_xticklabels()],
             'legend': [t.get_text() for t in a.get_legend().get_texts()],
             'bars': [{'label': c.get_label(), 'rectangles':
                       [[p.get_x()+p.get_width()/2, p.get_width(), p.get_y(), p.get_height()]
                        for p in c.patches]} for c in a.containers if isinstance(c, _ap639_BarContainer)],
             'segments': [[s.tolist() for s in c.get_segments()] for c in a.collections],
             'lines': [[list(l.get_xdata()), list(l.get_ydata())] for l in a.lines]}
            for a in f.axes])
    return _ap639_show(*args, **kwargs)
_ap639_plt.show = _ap639_capture
'''


@pytest.fixture(scope="module")
def presentation():
    original = NOTEBOOK.read_bytes()
    before = hashlib.sha256(original).hexdigest()
    nb = nbformat.reads(original.decode(), as_version=4)
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell(
        "print('AP639_ARTISTS=' + json.dumps(_ap639_figures, default=float))"))
    try:
        NotebookClient(nb, timeout=120, kernel_name="python3", resources={
            "metadata": {"path": str(ROOT)}}).execute()
    finally:
        assert hashlib.sha256(NOTEBOOK.read_bytes()).hexdigest() == before
    codes = [c for c in nb.cells if c.cell_type == "code"]
    assert all(c.execution_count is not None for c in codes)
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    assert sum("image/png" in o.get("data", {}) for o in outputs) == 1
    htmls = [o.data["text/html"] for o in outputs if "text/html" in o.get("data", {})]
    text = "".join(o.get("text", "") for o in nb.cells[-1].outputs)
    figures = json.loads(text.split("AP639_ARTISTS=", 1)[1])
    target = os.environ.get("AP639_ARTIFACT_DIR")
    if target:
        target = Path(target)
        target.mkdir(parents=True, exist_ok=True)
        (target / "presentation.json").write_text(json.dumps({
            "source_sha256_before": before,
            "source_sha256_after": hashlib.sha256(NOTEBOOK.read_bytes()).hexdigest(),
            "html": htmls, "figures": figures,
            "oracle": {c: _oracle(c) for c in CONFIGS}}, indent=2))
    return htmls, figures


def test_rendered_html_against_independent_fixture(presentation):
    _check_html(presentation[0])
    assert _oracle("C2-mix")[DQ] == pytest.approx(-315)
    assert _oracle("C2-mix")[QD] == pytest.approx(585)


def test_display_time_artists_against_independent_fixture(presentation):
    _check_artists(presentation[1])


@pytest.mark.parametrize("mutation", ["swap_estimand_columns", "reverse_delta_sign"])
def test_html_negative_controls(presentation, mutation):
    htmls = list(presentation[0])
    if mutation == "swap_estimand_columns":
        htmls[0] = htmls[0].replace(DQ, "AP639_TEMP").replace(QD, DQ).replace("AP639_TEMP", QD)
    else:
        assert "-315.0" in htmls[0]
        htmls[0] = htmls[0].replace("-315.0", "315.0", 1)
    with pytest.raises(AssertionError):
        _check_html(htmls)
    _check_html(presentation[0])


def test_ci_on_wrong_estimand_is_rejected(presentation):
    figures = copy.deepcopy(presentation[1])
    for collection in figures[0][0]["segments"]:
        for segment in collection:
            for point in segment:
                point[0] += .4
    with pytest.raises(AssertionError):
        _check_artists(figures)
    _check_artists(presentation[1])
