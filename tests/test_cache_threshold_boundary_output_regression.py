"""AP598: certify rendered synthetic evidence, not cache policy/quality.

Execute a fresh guarded kernel in memory; never rewrite the notebook. Parse HTML
directly (not pandas' float parser, which can erase the tolerance witness).
"""
import base64
import copy
from decimal import Decimal
from html.parser import HTMLParser
import json
from pathlib import Path
import re

import nbformat
from nbclient import NotebookClient
import numpy as np
import pytest

from notebooks.cache_threshold_boundary_view import replay


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/cache_threshold_boundary_offline.ipynb"
FIELDS = ("threshold", "computed_cosine", "published_similarity")


class TableParser(HTMLParser):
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


def outputs(nb):
    return [o for c in nb.cells if c.cell_type == "code" for o in c.outputs]


def rendered_rows(nb):
    tables = [o["data"]["text/html"] for o in outputs(nb)
              if "text/html" in o.get("data", {})]
    assert len(tables) == 1, "expected exactly one displayed evidence table"
    parser = TableParser()
    parser.feed(tables[0])
    header, *body = parser.rows
    assert len(body) == 8
    assert all(len(r) == len(header) for r in body), "truncated display"
    rows = [dict(zip(header[1:], r[1:])) for r in body]
    assert len({r["case"] for r in rows}) == 8
    return {r["case"]: r for r in rows}


def check_table(nb):
    rows = rendered_rows(nb)
    expected = replay().set_index("case")
    assert set(rows) == set(expected.index)
    for case, row in rows.items():
        wanted = expected.loc[case]
        for key in FIELDS:
            # Half a last displayed decimal, NOT cache's 1e-12 tolerance or
            # np.isclose defaults. This preserves both sub-threshold and >1.
            assert abs(Decimal(row[key]) - Decimal.from_float(float(wanted[key]))) <= Decimal("5.1e-18"), (case, key)
        assert row["hit"] == str(bool(wanted.hit)), case
        assert row["match_type"] == str(wanted.match_type), case
        assert row["selected_entry"] == str(wanted.selected_entry), case
        assert row["review_status"] == "not_reviewed"
        assert row["synthetic"] == "True"
    equal = rows["equal_threshold"]
    within = rows["below_within_tolerance"]
    assert Decimal(equal["computed_cosine"]) == Decimal(equal["threshold"])
    assert Decimal(within["computed_cosine"]) < Decimal(within["threshold"])
    assert equal["hit"] == within["hit"] == "True"
    clipped = rows["clipped_roundoff_control"]
    assert Decimal(clipped["computed_cosine"]) > 1
    assert Decimal(clipped["published_similarity"]) == 1
    assert all(-1 <= Decimal(r["published_similarity"]) <= 1 for r in rows.values())
    text = "".join(o.get("text", "") for o in outputs(nb))
    counts = re.findall(r"Synthetic lookups: (\d+); hits: (\d+)/(\d+); misses: (\d+)/(\d+)", text)
    hits = sum(r["hit"] == "True" for r in rows.values())
    assert counts == [("8", str(hits), "8", str(8-hits), "8")]
    pngs = [o["data"]["image/png"] for o in outputs(nb) if "image/png" in o.get("data", {})]
    assert len(pngs) == 1
    assert base64.b64decode(pngs[0]).startswith(b"\x89PNG\r\n\x1a\n")


GUARD = """
import sys, socket, importlib.abc
def _ap598_denied(*args, **kwargs):
    raise AssertionError('AP598 prohibits network and real backends')
socket.socket.connect = _ap598_denied
socket.socket.connect_ex = _ap598_denied
socket.create_connection = _ap598_denied
socket.getaddrinfo = _ap598_denied
class _AP598NoBackend(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'transformers', 'sentence_transformers',
            'torch', 'openai', 'ollama', 'huggingface_hub', 'requests', 'httpx'}:
            _ap598_denied()
sys.meta_path.insert(0, _AP598NoBackend())
# Prove both guards are active before any notebook cell executes.
for _probe in (lambda: socket.create_connection(('example.invalid', 443)),
               lambda: __import__('sentence_transformers')):
    try:
        _probe()
    except AssertionError:
        pass
    else:
        raise AssertionError('guard inactive')
"""

FIGURE_PROBE = """
import json
ax = fig.axes[0]
print('AP598_FIGURE=' + json.dumps(dict(
    offsets=[c.get_offsets().tolist() for c in ax.collections],
    labels=[c.get_label() for c in ax.collections],
    ticks=[t.get_text() for t in ax.get_yticklabels()],
    lines=[list(l.get_xdata()) for l in ax.lines],
    xlabel=ax.get_xlabel(), ylabel=ax.get_ylabel(), title=ax.get_title(),
    xlim=list(ax.get_xlim()),
    legend=[t.get_text() for t in ax.get_legend().get_texts()])))
"""


@pytest.fixture(scope="module")
def notebooks():
    saved = nbformat.read(NOTEBOOK, as_version=4)
    fresh = copy.deepcopy(saved)
    for cell in fresh.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    fresh.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    fresh.cells.append(nbformat.v4.new_code_cell(FIGURE_PROBE))
    NotebookClient(fresh, timeout=120, kernel_name="python3",
                   resources={"metadata": {"path": str(ROOT)}}).execute()
    assert not [o for o in outputs(fresh) if o.output_type == "error"]
    return saved, fresh


@pytest.mark.parametrize("which", [0, 1], ids=["saved", "clean-kernel"])
def test_displayed_table_and_printed_denominators(notebooks, which):
    check_table(notebooks[which])


def test_executed_figure_matches_helper_data_and_domain(notebooks):
    text = "".join(o.get("text", "") for o in outputs(notebooks[1]))
    payload = re.search(r"AP598_FIGURE=(.*)", text)
    assert payload
    figure = json.loads(payload[1])
    frame = replay()
    zoom = frame[frame.case.isin(["equal_threshold", "below_within_tolerance", "below_outside_tolerance"])]
    assert figure["labels"] == ["semantic hit", "miss"]
    for offsets, hit in zip(figure["offsets"], [True, False]):
        group = zoom[zoom.hit == hit]
        # Exact JSON round-trip of floats; no broad score comparator.
        assert [p[0] for p in offsets] == (group.raw_minus_threshold * 1e12).tolist()
        assert [figure["ticks"][int(p[1])] for p in offsets] == group.case.tolist()
    assert figure["ticks"] == zoom.case.tolist()
    assert figure["lines"] == [[0, 0], [-1, -1]]
    assert figure["xlabel"] == "(computed cosine - theta) × 10¹² [dimensionless]"
    assert figure["ylabel"] == "Synthetic isolated case"
    assert figure["title"] == "Synthetic boundary zoom: n=3 / 8 isolated lookups"
    assert figure["legend"] == ["semantic hit", "miss", "computed cosine = theta",
                                  "existing tolerance boundary (approximately)"]
    xs = [p[0] for group in figure["offsets"] for p in group]
    assert figure["xlim"][0] < min(xs) and figure["xlim"][1] > max(xs)
    assert min(xs) < -1 < max(xs) == 0


@pytest.mark.parametrize("which", [0, 1], ids=["saved", "clean-kernel"])
@pytest.mark.parametrize("mutation", ["hit", "clipped-score"])
def test_corrupted_rendered_output_is_rejected(notebooks, which, mutation):
    corrupted = copy.deepcopy(notebooks[which])
    for out in outputs(corrupted):
        html = out.get("data", {}).get("text/html")
        if html is None:
            continue
        if mutation == "hit":
            assert "<td>True</td>" in html
            html = html.replace("<td>True</td>", "<td>False</td>", 1)
        else:
            raw = rendered_rows(corrupted)["clipped_roundoff_control"]["computed_cosine"]
            assert Decimal(raw) > 1
            html = html.replace(f"<td>{raw}</td>", "<td>1.00000000000000000</td>")
        out["data"]["text/html"] = html
    with pytest.raises(AssertionError):
        check_table(corrupted)
