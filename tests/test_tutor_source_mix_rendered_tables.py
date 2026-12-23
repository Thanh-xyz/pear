"""AP668: reconcile actual saved/fresh HTML, not notebook-local DataFrames.

The tiny parser handles pandas rowspans without optional lxml/bs4 dependencies.
Expected values are calculated from explicit score pairs, not notebook helpers.
"""
from html.parser import HTMLParser
import math
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/tutor_source_confounded_agreement_offline.ipynb"
ARMS = ("balanced_1_to_1", "low_heavy_9_to_1")
SOURCES = ("source_high", "source_low")
METRICS = ("n_pairs", "pearson", "spearman", "exact_agreement",
           "mean_absolute_difference")
TOL = 5.1e-7  # pandas' six-decimal HTML, absolute (no relative tolerance)


class TableParser(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.rows = {"thead": [], "tbody": []}
        self.section = self.cell = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag in self.rows:
            self.section = tag
        elif tag == "tr" and self.section:
            self.row = []
        elif tag in ("td", "th") and self.section:
            self.cell = []
            self.span = int(dict(attrs).get("rowspan", 1))

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.row.append(("".join(self.cell).strip(), self.span))
            self.cell = None
        elif tag == "tr" and self.section:
            self.rows[self.section].append(self.row)
        elif tag == self.section:
            self.section = None


def parse_table(html, kind):
    parsed = TableParser(html).rows
    columns = [text for text, _ in parsed["thead"][0]]
    expanded, active = [], {}
    for cells in parsed["tbody"]:
        row, cursor = [], iter(cells)
        for col in range(len(columns)):
            if col in active:
                text, remaining = active.pop(col)
                if remaining > 1:
                    active[col] = (text, remaining - 1)
            else:
                text, span = next(cursor)
                if span > 1:
                    active[col] = (text, span - 1)
            row.append(text)
        assert list(cursor) == []
        expanded.append(row)
    assert not active
    if kind == "baseline":
        columns[0] = "scope"
    elif kind == "comparison":
        assert [t for t, _ in parsed["thead"][1]][:2] == ["arm", "scope"]
        columns[:2] = ["arm", "scope"]
    else:
        columns[0] = "display_index"
    frame = pd.DataFrame(expanded, columns=columns)
    for column in frame.columns:
        if column not in ("scope", "arm", "source", "case"):
            frame[column] = pd.to_numeric(frame[column].replace(
                {"None": float("nan"), "NaN": float("nan")}), errors="raise")
    indices = {"baseline": ["scope"], "comparison": ["arm", "scope"],
               "distribution": ["arm", "source"], "degenerate": ["case"]}
    return frame.set_index(indices[kind]).drop(columns="display_index", errors="ignore")


def html_outputs(nb):
    return [o.data["text/html"] for c in nb.cells for o in c.get("outputs", [])
            if "text/html" in o.get("data", {})]


@pytest.fixture(scope="module", params=("saved", "fresh"))
def tables(request):
    nb = nbformat.read(NOTEBOOK, as_version=4)
    if request.param == "fresh":
        # A genuinely new kernel; do not write regenerated outputs to the notebook.
        for cell in nb.cells:
            if cell.cell_type == "code":
                cell.outputs = []
                cell.execution_count = None
        NotebookClient(nb, timeout=120, kernel_name="python3", allow_errors=False,
                       resources={"metadata": {"path": str(ROOT)}}).execute()
    code = [c for c in nb.cells if c.cell_type == "code"]
    assert [c.execution_count for c in code] == list(range(1, len(code) + 1))
    assert not any(o.output_type == "error" for c in code for o in c.outputs)
    html = html_outputs(nb)
    assert len(html) == 4
    return {kind: parse_table(value, kind) for kind, value in zip(
        ("baseline", "distribution", "comparison", "degenerate"), html)}


def centered_r(x, y):
    mx, my = sum(x) / len(x), sum(y) / len(y)
    return sum((a-mx)*(b-my) for a, b in zip(x, y)) / math.sqrt(
        sum((a-mx)**2 for a in x) * sum((b-my)**2 for b in y))


def average_ranks(values):
    return [1 + sum(w < v for w in values) + (values.count(v)-1)/2 for v in values]


def check_agreement(frame, weighted=False):
    assert tuple(frame.columns) == METRICS
    assert list(frame.index) == ["pooled", *SOURCES]
    pairs = [(1, 2), (2, 1), (2, 2)] * (9 if weighted else 1) + [(4, 5), (5, 4), (5, 5)]
    x, y = map(list, zip(*pairs))
    for scope in frame.index:
        row = frame.loc[scope]
        expected_n = len(pairs) if scope == "pooled" else (27 if weighted and scope == "source_low" else 3)
        assert row.n_pairs == expected_n
        pearson = centered_r(x, y) if scope == "pooled" else -.5
        spearman = centered_r(average_ranks(x), average_ranks(y)) if scope == "pooled" else -.5
        assert row.pearson == pytest.approx(pearson, abs=TOL, rel=0)
        assert row.spearman == pytest.approx(spearman, abs=TOL, rel=0)
        assert row.exact_agreement == pytest.approx(1/3, abs=TOL, rel=0)
        assert row.mean_absolute_difference == pytest.approx(2/3, abs=TOL, rel=0)
    if not weighted:
        assert frame.loc["pooled", "pearson"] == pytest.approx(77/89, abs=TOL, rel=0)


def check_distribution(frame):
    assert frame.index.names == ["arm", "source"]
    assert set(frame.index) == {(a, s) for a in ARMS for s in SOURCES}
    assert list(frame.columns) == ["n_pair_observations", "n_unique_pairs", "source_share",
                                   "n_total_observations", "n_total_unique_pairs"]
    for arm, total in zip(ARMS, (6, 30)):
        group = frame.loc[arm]
        assert group.n_pair_observations.sum() == total
        assert group.n_unique_pairs.sum() == 6
        for source in SOURCES:
            row = group.loc[source]
            count = 27 if total == 30 and source == "source_low" else 3
            assert row.n_pair_observations == count
            assert row.n_unique_pairs == 3
            assert row.n_total_unique_pairs == 6
            assert row.n_total_observations == total
            assert row.source_share == pytest.approx(count/total, abs=TOL, rel=0)


def check_degenerate(frame):
    assert list(frame.index) == ["empty", "one_pair", "constant_reference"]
    assert tuple(frame.columns) == METRICS
    assert frame.n_pairs.tolist() == [0, 1, 2]
    assert frame[["pearson", "spearman"]].isna().all().all()
    assert frame.loc["empty", ["exact_agreement", "mean_absolute_difference"]].isna().all()
    assert frame.exact_agreement.iloc[1:].tolist() == [0, 0]
    assert frame.mean_absolute_difference.iloc[1:].tolist() == [1, 1.5]


def test_baseline_html(tables):
    check_agreement(tables["baseline"])


def test_distribution_html(tables):
    check_distribution(tables["distribution"])


def test_comparison_html_preserves_arm_and_source(tables):
    frame = tables["comparison"]
    assert isinstance(frame.index, pd.MultiIndex)
    assert frame.index.names == ["arm", "scope"]
    assert list(frame.index) == [(a, s) for a in ARMS for s in ("pooled", *SOURCES)]
    for arm in ARMS:
        check_agreement(frame.loc[arm], weighted=arm == ARMS[1])
    pd.testing.assert_frame_equal(frame.loc[ARMS[0]], tables["baseline"])


def test_degenerate_html_null_not_zero(tables):
    check_degenerate(tables["degenerate"])


@pytest.mark.parametrize("mutation", ("unique", "pooled_sign", "within_sign", "null_zero"))
def test_negative_controls_rejected(tables, mutation):
    kind = {"unique": "distribution", "null_zero": "degenerate"}.get(mutation, "baseline")
    frame = tables[kind].copy(deep=True)
    if mutation == "unique":
        frame.loc[(ARMS[1], "source_low"), "n_total_unique_pairs"] = 30
        check = check_distribution
    elif mutation == "null_zero":
        frame.loc["one_pair", "pearson"] = 0
        check = check_degenerate
    else:
        frame.loc["pooled" if mutation == "pooled_sign" else "source_low", "pearson"] *= -1
        check = check_agreement
    with pytest.raises(AssertionError):
        check(frame)
