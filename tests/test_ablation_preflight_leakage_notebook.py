"""Independent expectations plus regression on executed notebook output."""
import json
from html.parser import HTMLParser
from pathlib import Path

import pandas as pd

from notebooks.ablation_preflight_leakage_view import build_evidence, presentation

NOTEBOOK = Path("notebooks/ablation_preflight_leakage_offline.ipynb")


def test_matrix_against_independent_expectations_and_event_ledger():
    matrix, ledger, witness = build_evidence()
    assert len(matrix) == 38
    assert matrix.run_id.is_unique
    blocked = {"id_within", "id_cross", "exact", "nfc", "whitespace", "later_fold", "group_exhaustion"}
    for row in matrix.itertuples():
        reject = row.intervention in blocked or (row.intervention == "group" and row.api != "loso")
        assert row.expected == row.observed == ("rejected" if reject else "accepted")
        expected_calls = 0 if reject else (2 if row.api == "loso" else 1)
        assert row.expected_calls_each == expected_calls
        raw = ledger.loc[ledger.run_id.eq(row.run_id)]
        assert raw.event.tolist() == ["factory", "fit", "evaluate"] * expected_calls
        for event in ("factory", "fit", "evaluate"):
            assert getattr(row, event) == raw.event.eq(event).sum() == expected_calls
        assert row.output_rows == expected_calls
        assert row.input_unchanged
        if reject:
            fragment = ("ID" if row.intervention.startswith("id_") else
                        "group" if row.intervention.startswith("group") else "content overlap")
            assert fragment in row.error
        else:
            for offset in range(0, len(raw), 3):
                assert set(raw.iloc[offset + 1].ids).isdisjoint(raw.iloc[offset + 2].ids)
    assert matrix.review_status.eq("not_reviewed").all()
    assert matrix.loc[matrix.run_id.eq("loso/group"), "purged_rows_across_folds"].item() == 2
    assert witness.outside_subset.item()
    assert witness.collision_id.item() not in witness.selected_ids.item().split(",")
    assert len(witness.selected_ids.item().split(",")) == 1
    assert witness.full_train_rows.item() == 8


def test_saved_output_is_real_complete_and_matches_fresh_api_run():
    notebook = json.loads(NOTEBOOK.read_text())
    codes = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
    assert codes and all(cell["execution_count"] is not None for cell in codes)
    assert not any(output["output_type"] == "error" for cell in codes for output in cell["outputs"])
    outputs = [output for cell in codes for output in cell["outputs"]]
    payloads = [output["data"]["application/json"] for output in outputs
                if "application/json" in output.get("data", {})]
    assert len(payloads) == 1
    matrix, ledger, witness = build_evidence()
    expected = json.loads(json.dumps({"matrix": matrix.to_dict("records"),
                                     "ledger": ledger.to_dict("records"),
                                     "witness": witness.to_dict("records")}))
    assert payloads[0] == expected
    html = "".join("".join(output.get("data", {}).get("text/html", [])) for output in outputs)
    class Rows(HTMLParser):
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

    parser = Rows()
    parser.feed(html)
    expected_rows = [[str(index)] + [str(value) for value in row]
                     for index, row in enumerate(presentation(matrix).itertuples(index=False, name=None))]
    for row in expected_rows:
        assert parser.rows.count(row) == 1
