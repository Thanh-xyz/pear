"""Check real callbacks and parsed, executed HTML; not notebook source strings."""
import json
from html.parser import HTMLParser
from pathlib import Path

from notebooks.ablation_dataframe_contract_walkthrough_view import build_evidence, presentation


def test_matrix_contracts_and_callback_membership():
    matrix, ledger = build_evidence()
    assert len(matrix) == 65 and matrix.run_id.is_unique
    assert matrix.intervention.value_counts().to_dict() == {
        "duplicate": 25, "wrong_container": 25, "valid": 9,
        "duplicate_custom_group": 5, "duplicate_custom_source": 1}
    for row in matrix.itertuples():
        valid = row.intervention == "valid"
        assert row.observed == row.expected == ("accepted" if valid else "rejected")
        calls = {"train_size": 2, "feature": 1, "loso": 2}[row.api] if valid else 0
        assert row.factory == row.fit == row.evaluate == row.result_rows == calls
        raw = ledger.loc[ledger.run_id.eq(row.run_id)]
        assert raw.event.tolist() == ["factory", "fit", "evaluate"] * calls
        if valid:
            assert raw.loc[raw.event.eq("evaluate"), "membership_checked"].all()
            assert not row.error_message
        elif row.intervention == "wrong_container":
            argument = "df" if row.api == "loso" else ("eval_df" if row.side == "evaluation" else "train_df")
            assert row.error_type == "TypeError"
            assert row.error_message == f"{argument} must be a pandas DataFrame"
        else:
            assert row.error_type == "ValueError"
            assert row.error_message == f"{row.side} frame has duplicate column names: [{row.detail!r}]"
        assert row.input_unchanged and row.before_sha256 == row.after_sha256
        assert row.review_status == "not_reviewed"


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


def test_saved_execution_json_and_html_match_real_evidence():
    notebook = json.loads(Path("notebooks/ablation_dataframe_contract_walkthrough_offline.ipynb").read_text())
    codes = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
    assert codes and all(cell["execution_count"] is not None for cell in codes)
    outputs = [output for cell in codes for output in cell["outputs"]]
    assert not any(output["output_type"] == "error" for output in outputs)
    matrix, ledger = build_evidence()
    payloads = [out["data"]["application/json"] for out in outputs
                if "application/json" in out.get("data", {})]
    expected = {"matrix": matrix.to_dict("records"), "ledger": ledger.to_dict("records")}
    assert payloads == [json.loads(json.dumps(expected))]
    parser = Rows()
    parser.feed("".join("".join(out.get("data", {}).get("text/html", [])) for out in outputs))
    for index, row in enumerate(presentation(matrix).itertuples(index=False, name=None)):
        assert parser.rows.count([str(index)] + [str(value) for value in row]) == 1
    assert len(ledger) == 45
