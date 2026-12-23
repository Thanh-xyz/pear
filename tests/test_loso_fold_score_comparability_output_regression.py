"""AP612: audit the rendered HTML, not its JSON sidecar (synthetic only)."""
from copy import deepcopy
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
import re
import socket

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/loso_fold_score_comparability_offline.ipynb"
KEYS = {"scores": ("id",), "folds": ("scenario", "fold"),
        "summary": ("scenario",), "components": ("scenario", "kind")}


class TableParser(HTMLParser):
    """Keep cell spelling, including trailing zeros, for rounding tolerances."""

    def __init__(self, html):
        super().__init__()
        self.rows = []
        self.cell = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            self.cell = ""

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            self.row.append(self.cell.strip())
            self.cell = None
        elif tag == "tr":
            self.rows.append(self.row)


def html_outputs(nb):
    return [o for c in nb.cells if c.cell_type == "code" for o in c.outputs
            if "text/html" in o.get("data", {})]


def parse_tables(nb):
    tables = {}
    for output in html_outputs(nb):
        rows = TableParser(output.data["text/html"]).rows
        assert rows and rows[0][0] == "", "Expected visible dataframe index"
        columns = rows[0][1:]
        assert len(columns) == len(set(columns)), "Duplicate HTML columns"
        name = next((name for name, marker in
                     (("scores", "score_before"), ("folds", "positive_negative_pairs"),
                      ("summary", "macro_fold_auc"), ("components", "kind"))
                     if marker in columns), None)
        assert name is not None and name not in tables, "Missing/duplicate HTML table"
        assert all(len(row) == len(columns) + 1 for row in rows[1:]), "Truncated HTML"
        records = [dict(zip(columns, row[1:], strict=True)) for row in rows[1:]]
        keyed = {tuple(row[k] for k in KEYS[name]): row for row in records}
        assert len(keyed) == len(records), "Duplicate HTML row keys"
        tables[name] = keyed
    assert set(tables) == set(KEYS), "Expected all four HTML tables"
    return tables


def pair_counts(rows, scenario, kind=None):
    """Independent Cartesian enumeration; no sklearn/analyze_auc calls."""
    counts = dict(concordant=0, discordant=0, ties=0)
    for pos in rows:
        for neg in rows:
            if pos["target"] != 1 or neg["target"] != 0:
                continue
            if kind is not None and ((pos["fold"] == neg["fold"]) != (kind == "within")):
                continue
            p, n = pos[f"score_{scenario}"], neg[f"score_{scenario}"]
            counts["concordant" if p > n else "discordant" if p < n else "ties"] += 1
    pairs = sum(counts.values())
    credit = counts["concordant"] + counts["ties"] / 2
    return dict(counts, pairs=pairs, credit=credit, auc=credit / pairs)


@pytest.fixture(scope="module")
def oracle():
    # Only raw fitted scores are reused, never the witness's metric outputs.
    from notebooks.loso_fold_score_comparability_view import build_witness
    def denied(*args, **kwargs):
        raise AssertionError("AP612 network forbidden")
    with pytest.MonkeyPatch.context() as patch:
        for name in ("create_connection", "getaddrinfo"):
            patch.setattr(socket, name, denied)
        for name in ("connect", "connect_ex"):
            patch.setattr(socket.socket, name, denied)
        scores = build_witness()[1].to_dict("records")
    assert len(scores) == len({r["id"] for r in scores}) == 28
    assert {r["id"] for r in scores} == {
        f"synthetic-{letter}-{i:02d}"
        for letter, size in zip("ABCD", (4, 6, 8, 10), strict=True) for i in range(size)}
    for row in scores:
        source, item = row["id"].rsplit("-", 1)
        assert row["fold"] == source
        assert row["model"] == "fresh-scaler-logistic-excluding-" + source
        assert row["target"] == int(item) % 2
        assert row["slope"] == 0.1
        assert row["offset"] == "ABCD".index(source[-1]) * 0.25
        assert row["score_after"] == 0.1 * row["score_before"] + row["offset"]
    expected = {name: [] for name in KEYS}
    expected["scores"] = [{k: r[k] for k in
                           ("id", "fold", "model", "target", "score_before", "slope",
                            "offset", "score_after", "review_status")} for r in scores]
    for scenario in ("before", "after"):
        fold_rows = []
        for fold in sorted({r["fold"] for r in scores}):
            group = [r for r in scores if r["fold"] == fold]
            pos = sum(r["target"] for r in group)
            row = dict(scenario=scenario, fold=fold, n_eval=len(group), n_positive=pos,
                       n_negative=len(group) - pos, positive_negative_pairs=pos * (len(group) - pos),
                       auc=pair_counts(group, scenario)["auc"])
            fold_rows.append(row)
        assert [r["positive_negative_pairs"] for r in fold_rows] == [4, 9, 16, 25]
        expected["folds"].extend(fold_rows)
        all_pairs = pair_counts(scores, scenario)
        assert all_pairs["pairs"] == 196
        within = pair_counts(scores, scenario, "within")
        expected["summary"].append(dict(
            scenario=scenario, macro_fold_auc=sum(r["auc"] for r in fold_rows) / 4,
            row_weighted_fold_auc=sum(r["auc"] * r["n_eval"] for r in fold_rows) / 28,
            within_pair_weighted_auc=within["auc"], pooled_oof_auc=all_pairs["auc"],
            n_eval=28, total_pairs=196))
        for kind in ("within", "between"):
            counts = pair_counts(scores, scenario, kind)
            expected["components"].append(dict(scenario=scenario, kind=kind, **counts,
                                               weight=counts["pairs"] / 196))
    return expected


def assert_cell(text, expected, context):
    if isinstance(expected, str):
        assert text == expected, context
    elif isinstance(expected, int):
        assert Decimal(text) == expected, context
    else:
        displayed = Decimal(text)
        assert displayed.is_finite(), context
        # Half the last displayed decimal place; no relative tolerance that
        # could silently accept an incorrect integer denominator.
        tolerance = Decimal(10) ** displayed.as_tuple().exponent / 2
        assert abs(displayed - Decimal(str(expected))) <= tolerance + Decimal("1e-14"), context


def assert_html(nb, oracle):
    tables = parse_tables(nb)
    for name, records in oracle.items():
        expected = {tuple(r[k] for k in KEYS[name]): r for r in records}
        assert set(tables[name]) == set(expected), name
        for key, row in expected.items():
            assert set(tables[name][key]) == set(row), (name, key, "columns")
            for column, value in row.items():
                assert_cell(tables[name][key][column], value, (name, key, column))
    # Reconstruct from the visible credit and denominators, not the sidecar.
    for scenario in ("before", "after"):
        parts = [tables["components"][(scenario, kind)] for kind in ("within", "between")]
        assert sum(int(r["pairs"]) for r in parts) == 196
        pooled = sum(float(r["credit"]) for r in parts) / 196
        assert_cell(tables["summary"][(scenario,)]["pooled_oof_auc"], pooled,
                    (scenario, "HTML credit/196"))


@pytest.fixture(scope="module")
def saved():
    return nbformat.read(NOTEBOOK, as_version=4)


@pytest.fixture(scope="module")
def executed(saved):
    nb = deepcopy(saved)
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell('''
import socket
def denied(*args, **kwargs):
    raise AssertionError('AP612 network forbidden')
socket.socket.connect = socket.socket.connect_ex = denied
socket.create_connection = socket.getaddrinfo = denied
'''))
    return NotebookClient(nb, timeout=120, kernel_name="python3",
                          resources={"metadata": {"path": str(ROOT)}}).execute()


@pytest.mark.parametrize("output", ["saved", "executed"])
def test_rendered_tables(output, request, oracle):
    assert_html(request.getfixturevalue(output), oracle)


def test_html_row_order_is_not_identity(saved, oracle):
    nb = deepcopy(saved)
    for output in html_outputs(nb):
        html = output.data["text/html"]
        body = re.search(r"<tbody>(.*?)</tbody>", html, re.S).group(1)
        rows = re.findall(r"<tr>.*?</tr>", body, re.S)
        output.data["text/html"] = html.replace(body, "\n".join(reversed(rows)))
    assert_html(nb, oracle)


@pytest.mark.parametrize("mutation", ["metric_labels", "pairs", "score", "fold_auc"])
def test_html_corruption_rejected_with_correct_json(saved, oracle, mutation):
    nb = deepcopy(saved)
    outputs = html_outputs(nb)
    if mutation == "metric_labels":
        html = outputs[2].data["text/html"]
        outputs[2].data["text/html"] = (html.replace("macro_fold_auc", "TEMP")
            .replace("pooled_oof_auc", "macro_fold_auc").replace("TEMP", "pooled_oof_auc"))
    else:
        index, old, new = {"pairs": (3, "<td>54</td>", "<td>55</td>"),
                           "score": (0, "<td>0.091314</td>", "<td>0.191314</td>"),
                           "fold_auc": (1, "<td>0.25</td>", "<td>0.75</td>")}[mutation]
        html = outputs[index].data["text/html"]
        assert old in html, "Mutation must actually edit visible HTML"
        outputs[index].data["text/html"] = html.replace(old, new, 1)
    sidecars = lambda book: [o.data["application/json"] for c in book.cells
                            for o in c.get("outputs", []) if "application/json" in o.get("data", {})]
    assert sidecars(nb) == sidecars(saved)
    assert nb != saved
    with pytest.raises(AssertionError):
        assert_html(nb, oracle)
