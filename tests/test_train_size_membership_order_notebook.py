"""AP717 real fit observations and both fresh/saved rendered table evidence."""
import json
from html.parser import HTMLParser
from pathlib import Path

import nbformat
from nbclient import NotebookClient

from notebooks.train_size_membership_order_view import (
    CHECKS, build_evidence, digest, fixture, membership, negative_control,
    orders, payload, presentation, reconcile,
)

NOTEBOOK = Path("notebooks/train_size_membership_order_offline.ipynb")


class Cells(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.row, self.cell = [], [], None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            self.cell = ""

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.row.append(self.cell.strip())
            self.cell = None
        elif tag == "tr":
            self.rows.append(self.row)


def test_real_fit_membership_and_input_order():
    ledger, checks = build_evidence()
    train, held = fixture()
    assert "label" not in train and "label" not in held
    assert len(ledger) == 24 and checks[CHECKS].all().all()
    assert train.groupby("group_id", sort=False).size().nunique() == 4
    assert len(train) == 50 and len(membership(train.group_id)) == 20
    assert digest(membership([0])) != digest(membership(["0"]))
    for seed in (7, 42):
        for order, incoming in orders(train).items():
            part = ledger.loc[(ledger.seed == seed) & ledger.order.eq(order)]
            assert part.n_train_groups.tolist() == [2, 5, 10, 20]
            previous = set()
            for row in part.itertuples():
                assert previous < set(row.members)
                previous = set(row.members)
                expected = incoming.loc[incoming.group_id.map(lambda v: membership([v])[0]).isin(row.members)]
                assert row.fit_ids == expected.id.tolist()
                assert row.fit_index == expected.index.tolist()
                assert row.n_train_rows == len(expected)
    assert ledger.auc.isna().all() and ledger.apgr.isna().all()
    assert set(ledger.review_status) == {"not_reviewed"}
    assert ledger.loc[ledger.fraction.eq(1)].fit_ids.map(tuple).nunique() == 3


def test_negative_control_reconciliation():
    ledger, _ = build_evidence()
    before = json.dumps(payload(*build_evidence()), sort_keys=True)
    negative = negative_control(ledger)
    assert negative["detected"] and negative["changed_groups"] == 1
    assert {"membership_invariant", "whole_groups_and_order", "hash_matches"} <= set(negative["failed_checks"])
    assert reconcile(ledger)[CHECKS].all().all()
    assert before == json.dumps(payload(*build_evidence()), sort_keys=True)


def verify_outputs(notebook):
    codes = [cell for cell in notebook.cells if cell.cell_type == "code"]
    assert codes and all(cell.execution_count is not None for cell in codes)
    outputs = [out for cell in codes for out in cell.outputs]
    assert not any(out.output_type == "error" for out in outputs)
    ledger, checks = build_evidence()
    assert [out.data["application/json"] for out in outputs
            if "application/json" in out.get("data", {})] == [payload(ledger, checks)]
    parser = Cells()
    for out in outputs:
        parser.feed(out.get("data", {}).get("text/html", ""))
    expected_rows = [[str(value) for value in row]
                     for row in presentation(ledger).itertuples(index=False, name=None)]
    expected_checks = [[str(v) for v in row]
                       for row in checks.itertuples(index=False, name=None)]
    # Pandas formats float columns to a common precision in HTML.
    for row in expected_rows:
        row[2] = f"{float(row[2]):.2f}"
    for row in expected_checks:
        row[2] = f"{float(row[2]):.2f}"
    for row in expected_rows + expected_checks:
        assert parser.rows.count(row) == 1
    assert len(parser.rows) == 50  # 24 + 24 records, two header rows


def test_saved_outputs():
    verify_outputs(nbformat.read(NOTEBOOK, as_version=4))


def test_clean_kernel_run_all_outputs():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    for cell in notebook.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    NotebookClient(notebook, timeout=120, kernel_name="python3",
                   resources={"metadata": {"path": str(Path.cwd())}}).execute()
    verify_outputs(notebook)
