"""AP623: independent exhaustive oracle for AP391's actual presentation."""
import copy
from html.parser import HTMLParser
import itertools
import json
import os
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/route_label_uncertainty_offline.ipynb"
# Frozen specification, deliberately not imported from the example/evaluator.
FIXTURE = (
    ("synthetic-certain-under", 0, (1, 2)),
    ("synthetic-flips-direction", 1, (0, 2)),
    ("synthetic-exact-or-unsolvable", 2, (2, 3)),
)
ROUTES = ("exact", "under_route", "over_route", "unsolvable_label3")


def _route(pred, label):
    if label == 3:
        return "unsolvable_label3"
    return "exact" if pred == label else "under_route" if pred < label else "over_route"


def _oracle():
    counts, matrices, solvable = [], [], []
    for assignment in itertools.product(*(r[2] for r in FIXTURE)):
        routes = [_route(row[1], label) for row, label in zip(FIXTURE, assignment)]
        counts.append([routes.count(route) for route in ROUTES])
        matrix = np.zeros((3, 4), dtype=int)
        for row, label in zip(FIXTURE, assignment):
            matrix[row[1], label] += 1
        matrices.append(matrix)
        solvable.append(sum(label != 3 for label in assignment))
    assert len(matrices) == 8
    assert all(m.sum() == 3 for m in matrices)
    return np.array(counts), np.array(matrices), solvable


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
    assert len(htmls) == 4
    per_id, summary, denominator = map(_records, htmls[:3])
    counts, _, solvable = _oracle()
    assert len(per_id) == len(FIXTURE)
    for actual, (identifier, pred, labels) in zip(per_id, FIXTURE):
        routes = sorted({_route(pred, label) for label in labels})
        assert actual == {
            "id": identifier, "predicted_tier": str(pred),
            "acceptable_labels": str(list(labels)),
            "possible_routes": "[" + ", ".join(routes) + "]",
            "certain_route": routes[0] if len(routes) == 1 else "None",
            "review_status": "not_reviewed",
        }
    assert [row["route"] for row in summary] == list(ROUTES)
    for i, row in enumerate(summary):
        assert int(row["count_min"]) == counts[:, i].min()
        assert int(row["count_max"]) == counts[:, i].max()
        assert int(row["all_valid_pairs"]) == 3
        for endpoint, reducer in (("min", min), ("max", max)):
            assert float(row[f"rate_{endpoint}_all_valid_pairs"]) == pytest.approx(
                reducer(counts[:, i]) / 3, abs=5.1e-7)
    assert denominator == [
        {"population": "all_valid_pairs", "count_min": "3", "count_max": "3"},
        {"population": "solvable_pairs", "count_min": str(min(solvable)),
         "count_max": str(max(solvable))},
    ]
    assert (min(solvable), max(solvable)) == (2, 3)
    singleton = _Rows(htmls[3]).rows
    assert singleton[:2] == [["true_label", "0", "1", "2", "3"],
                            ["predicted_tier", "", "", "", ""]]
    assert singleton[2:] == [[str(i), "1", "1", "1", "1"] for i in range(3)]


def _check_artists(figures):
    assert len(figures) == 1
    fig = figures[0]
    assert fig["suptitle"] == "Synthetic confusion-cell bounds — not two jointly feasible matrices"
    assert fig["colorbar"] == "Count (IDs); all_valid_pairs = 3"
    _, matrices, _ = _oracle()
    assert len(fig["axes"]) == 2
    endpoints = [matrices.min(axis=0), matrices.max(axis=0)]
    assert [int(m.sum()) for m in endpoints] == [0, 6]
    assert all(not any(np.array_equal(m, actual) for actual in matrices) for m in endpoints)
    for ax, endpoint, expected in zip(fig["axes"], ("MIN", "MAX"), endpoints):
        assert ax["title"] == f"{endpoint} marginal count (IDs)"
        assert ax["xlabel"] == "Acceptable true label"
        assert ax["ylabel"] == "Predicted tier"
        assert ax["xticklabels"] == ["0", "1", "2", "3 (unsolvable)"]
        assert ax["yticklabels"] == ["0", "1", "2"]
        assert len(ax["images"]) == 1
        np.testing.assert_array_equal(ax["images"][0], expected)
        assert ax["clim"] == [[0, 3]]
        assert ax["texts"] == [[str(expected[i, j]), [j, i]]
                                for i in range(3) for j in range(4)]


GUARD = '''
import socket, json
def _ap623_denied(*args, **kwargs):
    raise AssertionError('AP623 network forbidden')
for _name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    if hasattr(socket.socket, _name):
        setattr(socket.socket, _name, _ap623_denied)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _ap623_denied)
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as _ap623_plt
import IPython.display as _ap623_display
_ap623_figures = []
_ap623_original_display = _ap623_display.display
def _ap623_capture(*args, **kwargs):
    if any(isinstance(arg, _ap623_display.Image) for arg in args):
        for number in _ap623_plt.get_fignums():
            f = _ap623_plt.figure(number)
            _ap623_figures.append({
                'suptitle': f._suptitle.get_text(),
                'colorbar': f.axes[-1].get_ylabel(),
                'axes': [
                    {'title': a.get_title(), 'xlabel': a.get_xlabel(), 'ylabel': a.get_ylabel(),
                     'xticklabels': [t.get_text() for t in a.get_xticklabels()],
                     'yticklabels': [t.get_text() for t in a.get_yticklabels()],
                     'images': [im.get_array().tolist() for im in a.images],
                     'clim': [list(im.get_clim()) for im in a.images],
                     'texts': [[t.get_text(), list(t.get_position())] for t in a.texts]}
                    for a in f.axes if a.images]})
    return _ap623_original_display(*args, **kwargs)
_ap623_display.display = _ap623_capture
'''

PROBE = '''
# Observe the singleton result too, without deriving any expected value from it.
assert singleton['n_valid'] == 12
assert all(c['min'] == c['max'] == 1 for c in singleton['confusion_bounds']['cells'])
assert singleton['denominators'] == {'all_valid_pairs': 12, 'solvable_pairs': {'min': 9, 'max': 9}}
for _call in (lambda: socket.create_connection(('example.invalid', 443)),
              lambda: socket.getaddrinfo('example.invalid', 443)):
    try:
        _call()
    except (RuntimeError, AssertionError):
        pass
    else:
        raise AssertionError('network guard missing')
print('AP623_ARTISTS=' + json.dumps(_ap623_figures))
'''


@pytest.fixture(scope="module")
def presentation():
    original = NOTEBOOK.read_bytes()
    nb = nbformat.reads(original.decode(), as_version=4)
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell(PROBE))
    try:
        NotebookClient(nb, timeout=120, kernel_name="python3", resources={
            "metadata": {"path": str(ROOT)}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == original
    codes = [c for c in nb.cells if c.cell_type == "code"]
    assert [c.execution_count for c in codes] == list(range(1, len(codes) + 1))
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    assert sum("image/png" in o.get("data", {}) for o in outputs) == 1
    htmls = [o.data["text/html"] for o in outputs if "text/html" in o.get("data", {})]
    stream = "".join(o.get("text", "") for o in nb.cells[-1].outputs)
    figures = json.loads(stream.split("AP623_ARTISTS=", 1)[1])
    text = "".join(o.get("text", "") for o in outputs)
    assert "Marginal MIN/MAX cell sums: 0 6 ; actual IDs: 3" in text
    assert "Cell bounds need not be jointly attainable" in text
    markdown = "\n".join(c.source for c in nb.cells if c.cell_type == "markdown")
    for phrase in ("not confidence intervals", "No gold", "not a simultaneous configuration",
                   "Label 3 means unsolvable, not under-route or missing"):
        assert phrase in markdown
    target = os.environ.get("AP623_ARTIFACT_DIR")
    if target:
        target = Path(target)
        target.mkdir(parents=True, exist_ok=True)
        nbformat.write(nb, target / "executed.ipynb")
        (target / "presentation.json").write_text(json.dumps({
            "html": htmls, "figures": figures}, indent=2))
    return htmls, figures


def test_rendered_html_against_exhaustive_oracle(presentation):
    _check_html(presentation[0])


def test_display_time_heatmaps_against_exhaustive_oracle(presentation):
    _check_artists(presentation[1])


@pytest.mark.parametrize("mutation", ["cell", "annotation", "label3", "denominator"])
def test_artist_mutations_rejected(presentation, mutation):
    figures = copy.deepcopy(presentation[1])
    ax = figures[0]["axes"][1]
    if mutation == "cell":
        ax["images"][0][0][1] += 1
    elif mutation == "annotation":
        ax["texts"][1][0] = "9"
    elif mutation == "label3":
        ax["xticklabels"][3] = "3 (missing/under-route)"
    else:
        figures[0]["colorbar"] = "Count (IDs); all_valid_pairs = 2"
    with pytest.raises(AssertionError):
        _check_artists(figures)
    _check_artists(presentation[1])


@pytest.mark.parametrize("mutation", ["label3", "denominator", "summary", "singleton"])
def test_html_mutations_rejected(presentation, mutation):
    htmls = list(presentation[0])
    index, before, after = {
        "label3": (0, "unsolvable_label3", "under_route"),
        "denominator": (2, "<td>3</td>", "<td>2</td>"),
        "summary": (1, "<td>3</td>", "<td>2</td>"),
        "singleton": (3, "<td>1</td>", "<td>2</td>"),
    }[mutation]
    assert before in htmls[index]
    htmls[index] = htmls[index].replace(before, after, 1)
    with pytest.raises(AssertionError):
        _check_html(htmls)
    _check_html(presentation[0])
