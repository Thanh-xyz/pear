"""AP624: request-fixture oracle for displayed AP415 tables and artists."""
import copy
from html.parser import HTMLParser
import json
import math
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/proxy_pooled_percentiles_offline.ipynb"
# Independent, frozen request specification: never imported from AP330 helpers.
BATCHES = {
    "complete": ((10., 20., 1000.), (30.,) * 8 + (60., 2000.)),
    "missing": ((10., 20., 1000., None, None), (30.,) * 8 + (60., 2000., None)),
    "all_missing": ((None,) * 2, (None,) * 5),
}
METHODS = ("pooled", "oracle", "batch_mean", "request_weighted_batch_mean")


def _percentile(rows, p):
    values = sorted(x for x in rows if x is not None)
    if not values:
        return None
    rank = (len(values) - 1) * p / 100
    lo, hi = math.floor(rank), math.ceil(rank)
    return values[lo] * (hi - rank) + values[hi] * (rank - lo) if hi != lo else values[lo]


def _expected(case, p):
    batches = BATCHES[case]
    pooled = _percentile(sum(batches, ()), p)
    if pooled is None:
        return [None] * 4
    quantiles = [_percentile(b, p) for b in batches]
    return [pooled, pooled, sum(quantiles) / 2,
            sum(q * len(b) for q, b in zip(quantiles, batches)) / sum(map(len, batches))]


class _Rows(HTMLParser):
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
    rows = _Rows(html).rows
    assert rows and all(len(r) == len(rows[0]) for r in rows)
    return [dict(zip(rows[0][1:], row[1:])) for row in rows[1:]]


def _check_html(htmls):
    assert len(htmls) == 2
    coverage, comparisons = map(_records, htmls)
    assert len(coverage) == 9 and len(comparisons) == 6
    expected_coverage = []
    for case, batches in BATCHES.items():
        for scope, rows in [("batch-0", batches[0]), ("batch-1", batches[1]),
                            ("pooled", sum(batches, ()))]:
            observed = sum(v is not None for v in rows)
            expected_coverage.append(dict(case=case, scope=scope,
                total_requests=str(len(rows)), observed_latency_requests=str(observed),
                missing_latency_requests=str(len(rows) - observed)))
    assert coverage == expected_coverage
    assert [(r["case"], r["percentile"]) for r in comparisons] == [
        (case, f"p{p}") for case in BATCHES for p in (50, 95)]
    for row in comparisons:
        for method, expected in zip(METHODS, _expected(row["case"], int(row["percentile"][1:]))):
            if expected is None:
                assert row[method] == "null"
            else:
                assert float(row[method]) == pytest.approx(expected, abs=5.1e-7, rel=0)


def _check_artists(figures):
    assert len(figures) == 1
    fig = figures[0]
    assert fig["title"] == "Synthetic offline data — pooled percentiles are NOT batch averages"
    assert len(fig["axes"]) == 2  # all_missing must not acquire zero-valued bars.
    for ax, case in zip(fig["axes"], ("complete", "missing")):
        total = sum(map(len, BATCHES[case]))
        assert ax["title"] == f"{case}: 13/{total} observed/total requests"
        assert ax["xlabel"] == "Percentile of observed request latency"
        assert ax["ylabel"] == "Synthetic latency [ms]"
        assert ax["ticks"] == [0, 1] and ax["ticklabels"] == ["p50", "p95"]
        assert ax["legend"] == ["Pooled requests", "Per-request oracle",
                                "Batch mean (invalid)", "Request-weighted mean (invalid)"]
        assert ax["ylim"][0] == 0 and ax["ylim"][1] > 1400
        assert ax["xlim"][0] < -.4 and ax["xlim"][1] > 1.4
        assert len(ax["bars"]) == 8
        for i in range(4):
            for j, p in enumerate((50, 95)):
                bar = ax["bars"][2 * i + j]
                assert bar == pytest.approx(
                    [j + (i - 1.5) * .2, .2, _expected(case, p)[i]], abs=1e-9, rel=0)
                assert ax["ylim"][0] <= bar[2] <= ax["ylim"][1]


GUARD = '''
import socket, sqlite3, tempfile, json
from pathlib import Path
def _deny(*a, **kw):
    raise AssertionError('AP624 forbids network')
for _name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    if hasattr(socket.socket, _name):
        setattr(socket.socket, _name, _deny)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _deny)
_connect = sqlite3.connect
_databases = []
def _isolated(database, *a, **kw):
    path = Path(database).resolve()
    assert path.is_relative_to(Path(tempfile.gettempdir()).resolve())
    assert any(p.name.startswith('AP415-pooled-') and p.is_dir() for p in path.parents)
    _databases.append(str(path))
    return _connect(database, *a, **kw)
sqlite3.connect = _isolated
from proxy.store import RequestStore
_log = RequestStore.log_request
_requests = []
def _record(self, *a, **kw):
    _requests.append(kw['latency_ms'])
    return _log(self, *a, **kw)
RequestStore.log_request = _record
import matplotlib.pyplot as _plt
_figures = []
_show = _plt.show
def _capture(*a, **kw):
    for number in _plt.get_fignums():
        fig = _plt.figure(number)
        _figures.append({'title': fig._suptitle.get_text(), 'axes': [
            {'title': ax.get_title(), 'xlabel': ax.get_xlabel(), 'ylabel': ax.get_ylabel(),
             'xlim': list(ax.get_xlim()), 'ylim': list(ax.get_ylim()),
             'ticks': list(ax.get_xticks()), 'ticklabels': [t.get_text() for t in ax.get_xticklabels()],
             'legend': [t.get_text() for t in ax.get_legend().get_texts()],
             'bars': [[b.get_x() + b.get_width()/2, b.get_width(), b.get_height()] for b in ax.patches]}
            for ax in fig.axes]})
    return _show(*a, **kw)
_plt.show = _capture
'''


@pytest.fixture(scope="module")
def presentation():
    original = NOTEBOOK.read_bytes()
    nb = nbformat.reads(original.decode(), as_version=4)
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell(
        "assert _databases and all(not Path(p).exists() for p in _databases)\n"
        "print('AP624_CAPTURE=' + json.dumps({'figures': _figures, 'requests': _requests}, default=float))"))
    try:
        NotebookClient(nb, timeout=120, kernel_name="python3", resources={
            "metadata": {"path": str(ROOT)}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == original
    codes = [c for c in nb.cells if c.cell_type == "code"]
    assert all(c.execution_count is not None for c in codes)
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    assert sum("image/png" in o.get("data", {}) for o in outputs) == 1
    htmls = [o.data["text/html"] for o in outputs if "text/html" in o.get("data", {})]
    text = "".join(o.get("text", "") for o in nb.cells[-1].outputs)
    capture = json.loads(text.split("AP624_CAPTURE=", 1)[1])
    # Check actual log_request inputs, not the notebook's fixtures/results variables.
    expected_requests = []
    for batches in BATCHES.values():
        expected_requests.extend(sum(batches, ()) * 2)  # batch stores, then pooled store
    assert capture["requests"] == expected_requests
    saved = nbformat.reads(original.decode(), as_version=4)
    saved_html = [o.data["text/html"] for c in saved.cells for o in c.get("outputs", [])
                  if "text/html" in o.get("data", {})]
    _check_html(saved_html)
    return htmls, capture["figures"]


def test_displayed_coverage_and_percentiles(presentation):
    _check_html(presentation[0])
    assert _expected("complete", 50)[0] == 30
    assert _expected("complete", 95)[0] == pytest.approx(1400, abs=1e-9, rel=0)


def test_display_time_bars_axes_and_invalid_labels(presentation):
    _check_artists(presentation[1])


@pytest.mark.parametrize("case", ["complete", "missing"])
@pytest.mark.parametrize("method_index", [2, 3])
def test_pooled_batch_estimator_mutation_rejected(presentation, case, method_index):
    figures = copy.deepcopy(presentation[1])
    ax = figures[0]["axes"][("complete", "missing").index(case)]
    ax["bars"][1][2] = _expected(case, 95)[method_index]
    with pytest.raises(AssertionError):
        _check_artists(figures)


def test_coverage_html_mutation_rejected(presentation):
    htmls = list(presentation[0])
    # Change a visible observed count without touching JSON/namespace.
    import re
    htmls[0], count = re.subn(r'(>\s*)13(\s*</td>)', r'\g<1>12\2', htmls[0], count=1)
    assert count == 1
    with pytest.raises(AssertionError):
        _check_html(htmls)


def test_null_html_mutation_rejected(presentation):
    htmls = list(presentation[0])
    assert ">null<" in htmls[1]
    htmls[1] = htmls[1].replace(">null<", ">0.000000<", 1)
    with pytest.raises(AssertionError):
        _check_html(htmls)
