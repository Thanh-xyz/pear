"""AP666: reconcile actual HTML cells with an independent pair-credit oracle.

No harness metrics, notebook namespace, sklearn AUC or saved marker is used as
the oracle. Both a fresh kernel's MIME output and the committed MIME output
must satisfy the same contract. Notebook/harness files are never rewritten.
"""
from html.parser import HTMLParser
from itertools import combinations, product
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/isotonic_ranking_ties_offline.ipynb"
MAPPINGS = ("score_before", "strict_affine", "isotonic")


class TableParser(HTMLParser):
    """Keep every cell as text (in particular identity columns, never numbers)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables = []
        self.rows = None
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            assert self.rows is None, "nested table"
            self.rows = []
        elif tag == "tr" and self.rows is not None:
            self.row = []
        elif tag in ("th", "td") and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("th", "td") and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None
        elif tag == "table" and self.rows is not None:
            header, *body = self.rows
            assert header[0] == ""  # pandas display index, not an identity
            assert len(header) == len(set(header))
            assert all(len(row) == len(header) for row in body), "truncated HTML"
            self.tables.append(pd.DataFrame(
                [row[1:] for row in body], columns=header[1:], dtype=str))
            self.rows = None


def parse_tables(html_outputs):
    parser = TableParser()
    for html in html_outputs:
        parser.feed(html)
    parser.close()
    assert len(parser.tables) == 5, "exactly five rendered tables required"
    return parser.tables


def html_outputs(notebook):
    outputs = [o for c in notebook.cells if c.cell_type == "code"
               for o in c.get("outputs", [])]
    assert not any(o.output_type == "error" for o in outputs)
    return [o.data["text/html"] for o in outputs
            if "text/html" in o.get("data", {})]


@pytest.fixture(scope="module")
def rendered():
    saved = nbformat.read(NOTEBOOK, as_version=4)
    fresh = nbformat.read(NOTEBOOK, as_version=4)
    # Explicitly discard stored results before executing in a new process/kernel.
    for cell in fresh.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    NotebookClient(fresh, timeout=120, kernel_name="python3",
                   resources={"metadata": {"path": str(ROOT)}}).execute()
    code = [c for c in fresh.cells if c.cell_type == "code"]
    assert [c.execution_count for c in code] == list(range(1, len(code) + 1))
    return {"saved": html_outputs(saved), "fresh": html_outputs(fresh)}


def assert_rendered_contract(html):
    partition, fit, scores, summary, ledger = parse_tables(html)
    assert list(partition.partition) == ["fit", "evaluation"]
    assert list(partition.rows) == ["8", "4"]
    assert list(partition.positive) == list(partition.negative) == ["4", "2"]
    assert set(partition.data_kind) == {"synthetic"}
    assert set(partition.review_status) == {"not_reviewed"}
    assert len(fit) == 8 and len(scores) == 4
    assert fit.id.is_unique and scores.id.is_unique
    assert all(isinstance(x, str) for x in [*fit.id, *scores.id])
    assert set(fit.id).isdisjoint(scores.id)
    assert set(fit.id) == {f"fit-{i}" for i in range(8)}
    assert set(scores.id) == {f"eval-{i}" for i in range(4)}
    assert list(fit.label) == ["0", "0", "1", "0", "1", "0", "1", "1"]
    assert list(fit.score.astype(float)) == [.1, .2, .3, .4, .6, .7, .8, .9]
    scores = scores.set_index("id", verify_integrity=True)
    assert list(scores.label) == ["0", "1", "0", "1"]
    assert set(scores.data_kind) == {"synthetic"}
    assert list(scores.score_before.astype(float)) == [.35, .45, .55, .65]
    assert list(scores.strict_affine.astype(float)) == [.3875, .4625, .5375, .6125]
    assert list(scores.isotonic.astype(float)) == [.5] * 4
    positive = list(scores.index[scores.label == "1"])
    negative = list(scores.index[scores.label == "0"])
    expected_pairs = set(product(positive, negative))
    assert len(positive) == len(negative) == 2
    assert len(expected_pairs) == len(ledger) == 4
    assert set(zip(ledger.id_positive, ledger.id_negative)) == expected_pairs
    ledger = ledger.set_index(["id_positive", "id_negative"], verify_integrity=True)
    auc = {}
    for mapping in MAPPINGS:
        credit = 0
        ties = 0
        for p, n in expected_pairs:
            ps, ns = float(scores.loc[p, mapping]), float(scores.loc[n, mapping])
            row = ledger.loc[(p, n)]
            assert float(row[mapping + "_positive"]) == ps
            assert float(row[mapping + "_negative"]) == ns
            relation = "win" if ps > ns else "loss" if ps < ns else "tie"
            assert row[mapping + "_relation"] == relation
            credit += {"win": 1, "loss": 0, "tie": .5}[relation]
            ties += relation == "tie"
        # Only displayed evaluation rows define this denominator, never fit rows.
        auc[mapping] = credit / len(expected_pairs)
        assert auc[mapping] == (.5 if mapping == "isotonic" else .75)
        assert ties == (4 if mapping == "isotonic" else 0)
    assert set(summary.mapping) == {"strict_affine", "isotonic"}
    summary = summary.set_index("mapping", verify_integrity=True)
    for mapping in ("strict_affine", "isotonic"):
        row = summary.loc[mapping]
        assert row.data_kind == "synthetic"
        assert int(row.n_rows) == len(scores)
        assert int(row.n_positive_negative_pairs) == len(expected_pairs)
        assert float(row.auc_before) == auc["score_before"]
        assert float(row.auc_after) == auc[mapping]
        assert float(row.auc_delta) == auc[mapping] - auc["score_before"]
        all_ties = cross_ties = inversions = 0
        for i, j in combinations(scores.index, 2):
            before = float(scores.loc[i, "score_before"]) - float(scores.loc[j, "score_before"])
            after = float(scores.loc[i, mapping]) - float(scores.loc[j, mapping])
            new_tie = before != 0 and after == 0
            all_ties += new_tie
            cross_ties += new_tie and scores.loc[i, "label"] != scores.loc[j, "label"]
            inversions += before * after < 0
        assert int(row.new_ties_all_pairs) == all_ties
        assert int(row.new_ties_positive_negative) == cross_ties
        assert int(row.order_inversions) == inversions


@pytest.mark.parametrize("source", ["saved", "fresh"])
def test_rendered_pair_credit_oracle(rendered, source):
    assert_rendered_contract(rendered[source])


@pytest.mark.parametrize("source", ["saved", "fresh"])
@pytest.mark.parametrize("table,column,value", [
    (2, "score_before", "0.99"),
    (2, "strict_affine", "0.99"),
    (2, "isotonic", "0.99"),
    (4, "score_before_positive", "0.99"),
    (4, "strict_affine_negative", "0.99"),
    (4, "isotonic_positive", "0.99"),
    (4, "score_before_relation", "loss"),
    (4, "strict_affine_relation", "loss"),
    (4, "isotonic_relation", "win"),
    (3, "auc_before", "0.50"),
    (3, "auc_after", "0.50"),
    (3, "auc_delta", "0.25"),
    (3, "n_positive_negative_pairs", "16"),
    (0, "rows", "12"),
    (1, "id", "eval-0"),
    (4, "id_negative", "eval-2"),
])
def test_corrupted_html_cells_rejected(rendered, source, table, column, value):
    tables = parse_tables(rendered[source])
    assert tables[table].loc[0, column] != value
    tables[table].loc[0, column] = value
    # The mutation is serialized back to HTML and reparsed by the real checker.
    mutated_html = [frame.to_html() for frame in tables]
    with pytest.raises(AssertionError):
        assert_rendered_contract(mutated_html)
