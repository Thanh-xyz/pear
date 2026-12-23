"""AP667: reconcile actual HTML cells, not notebook namespace/marker presence.

The hand-counted fixture oracle complements the shared production helper; this
test does not implement or change cascade policy, thresholds, or adjudication.
"""
from copy import deepcopy
from html.parser import HTMLParser
import json
from pathlib import Path

import pandas as pd
import pytest


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/81_cascade_risk_coverage_offline.ipynb"
# policy -> accepted, observed wrong, observed known, calls, metadata seconds
ORACLE = {
    "k=2, min_votes=2": (5, 1, 3, 24, 42),
    "k=3, min_votes=2": (5, 1, 3, 36, 63),
    "k=3, min_votes=3": (4, 0, 2, 42, 81),
}


class _RenderedTables(HTMLParser):
    """Read literal displayed cells, retaining IDs/None/False as distinct text.

    No pandas HTML type inference (which could turn 001 into 1 or None into
    missing); pandas is used only after lossless extraction of cell text.
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables = []
        self.section = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.headers, self.rows = [], []
        elif tag in ("thead", "tbody"):
            self.section = tag
        elif tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            self.cell, self.parts = tag, []

    def handle_data(self, data):
        if self.cell is not None:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            text = "".join(self.parts).strip()
            if self.section == "thead" or tag == "td":
                self.row.append(text)
            self.cell = None
        elif tag == "tr":
            if self.section == "thead":
                self.headers = [h for h in self.row if h]
            elif self.section == "tbody":
                self.rows.append(self.row)
        elif tag == "table":
            assert len(self.headers) == len(set(self.headers)), "duplicate HTML column"
            assert all(len(r) == len(self.headers) for r in self.rows), "truncated HTML row"
            self.tables.append(pd.DataFrame(self.rows, columns=self.headers))
        elif tag in ("thead", "tbody"):
            self.section = None


def rendered_tables(notebook):
    tables = []
    for cell in notebook["cells"]:
        for output in cell.get("outputs", []):
            html = output.get("data", {}).get("text/html")
            if html is not None:
                parser = _RenderedTables()
                parser.feed("".join(html) if isinstance(html, list) else html)
                tables.extend(parser.tables)
    return tables


def _bool(text):
    assert text in ("True", "False"), f"invalid displayed boolean: {text!r}"
    return text == "True"


def validate_tables(summary, ledger):
    """Validate each policy by column name and independent displayed row data."""
    assert len(summary) == 3
    assert set(summary["policy"]) == set(ORACLE)
    assert len(ledger) == 21
    assert set(ledger["policy"]) == set(ORACLE)
    assert set(ledger["review_status"]) == {"not_reviewed"}
    assert set(ledger["split"]) == {"synthetic"}
    for policy, (accepted, wrong, known, calls, latency) in ORACLE.items():
        s = summary.loc[summary["policy"] == policy].iloc[0]
        rows = ledger.loc[ledger["policy"] == policy].to_dict("records")
        assert len(rows) == 7
        assert {r["id"] for r in rows} == {f"{i:03d}" for i in range(1, 8)}
        k, votes = policy.replace("k=", "").replace("min_votes=", "").split(", ")
        assert s["k"] == k and s["min_votes"] == votes
        cheap, observed, missing, explicit_unknown = [], [], [], []
        for r in rows:
            assert r["k"] == k and r["min_votes"] == votes
            assert r["correctness"] in ("True", "False", "None")
            matched = _bool(r["matched_correctness"])
            is_cheap = r["final_tier"] in ("local", "flash") and _bool(r["accepted_by_consensus"])
            assert _bool(r["cheap_acceptance"]) == is_cheap
            if not matched:
                assert r["correctness"] == "None", "missing observation became correctness"
                assert r["observation_group"] == "missing"
                missing.append(r)
            elif r["correctness"] == "None":
                assert r["observation_group"] == "explicit_unknown"
                explicit_unknown.append(r)
            else:
                assert r["observation_group"] == "known", "unknown coerced to False"
                observed.append(r)
            if is_cheap:
                cheap.append(r)
        known_cheap = [r for r in cheap if r["correctness"] in ("True", "False")]
        wrong_cheap = [r for r in known_cheap if r["correctness"] == "False"]
        assert (len(cheap), len(wrong_cheap), len(known_cheap)) == (accepted, wrong, known)
        assert {r["id"] for r in explicit_unknown} == {"005"}
        assert {r["id"] for r in missing} == {"007"}
        assert sum(r["correctness"] == "None" for r in cheap) == 2
        fractions = {
            "acceptance_coverage": (len(cheap), len(rows)),
            "observed_selective_risk": (len(wrong_cheap), len(known_cheap)),
            "cheap_correctness_coverage": (len(known_cheap), len(cheap)),
            "correctness_coverage": (len(observed), len(rows)),
        }
        for name, (numerator, denominator) in fractions.items():
            assert float(s[name + ".numerator"]) == numerator, name
            assert float(s[name + ".denominator"]) == denominator, name
            # HTML prints six decimal places; compare at display precision only.
            assert float(s[name + ".value"]) == pytest.approx(numerator / denominator, abs=5.1e-7), name
        for field, count in {
            "cheap_correctness_unknown": len(cheap) - len(known_cheap),
            "correctness_unknown": len(rows) - len(observed),
            "missing_observation_count": len(missing),
            "pro_fallback": sum(_bool(r["pro_fallback"]) for r in rows),
            "pro_consensus": sum(r["final_tier"] == "pro" and _bool(r["accepted_by_consensus"]) for r in rows),
        }.items():
            assert float(s[field]) == count, field
        for field, expected in (("calls_count", calls), ("latency_s", latency)):
            assert float(s[field]) == sum(float(r[field]) for r in rows) == expected, field
        for field in ("cost_usd", "known_cost_usd", "known_latency_s", "unknown_cost_count", "unknown_latency_count"):
            assert float(s[field]) == pytest.approx(sum(float(r[field]) for r in rows)), field


@pytest.fixture(scope="module", params=["saved", "clean_kernel"])
def notebook(request):
    import nbformat
    from nbclient import NotebookClient

    nb = nbformat.read(NOTEBOOK, as_version=4)
    if request.param == "clean_kernel":
        # Discard all saved outputs before execution, never write the notebook.
        for cell in nb.cells:
            if cell.cell_type == "code":
                cell.outputs = []
                cell.execution_count = None
        nb = NotebookClient(nb, timeout=120, kernel_name="python3",
                            resources={"metadata": {"path": str(ROOT)}}).execute()
    return nb


@pytest.fixture(scope="module")
def displayed(notebook):
    tables = rendered_tables(notebook)
    summaries = [t for t in tables if "observed_selective_risk.denominator" in t]
    ledgers = [t for t in tables if "matched_correctness" in t]
    assert len(summaries) >= 2, "full-cohort and cached summary HTML required"
    assert len(ledgers) >= 1, "row ledger HTML required"
    return summaries, ledgers


def test_actual_html_reconciles_every_displayed_copy(displayed, notebook):
    summaries, ledgers = displayed
    for summary in summaries:
        for ledger in ledgers:
            validate_tables(summary, ledger)
    # Scope is visible to readers; numbers alone must not imply real latency.
    text = json.dumps([c.get("outputs", []) for c in notebook.cells])
    for token in ("synthetic", "not_reviewed", "not_wall_clock"):
        assert token in text


@pytest.mark.parametrize("policy", list(ORACLE))
def test_negative_control_accepted_is_not_risk_denominator(displayed, policy):
    summary, ledger = displayed[0][0].copy(deep=True), displayed[1][0]
    mask = summary["policy"] == policy
    summary.loc[mask, "observed_selective_risk.denominator"] = summary.loc[mask, "acceptance_coverage.numerator"]
    with pytest.raises(AssertionError, match="observed_selective_risk"):
        validate_tables(summary, ledger)


@pytest.mark.parametrize("group", ["explicit_unknown", "missing"])
@pytest.mark.parametrize("policy", list(ORACLE))
def test_negative_control_unknown_is_not_false(displayed, group, policy):
    summary, ledger = displayed[0][0], displayed[1][0].copy(deep=True)
    ledger.loc[(ledger["observation_group"] == group) & (ledger["policy"] == policy), "correctness"] = "False"
    with pytest.raises(AssertionError):
        validate_tables(summary, ledger)


@pytest.mark.parametrize("column", ["calls_count", "latency_s"])
def test_negative_control_displayed_telemetry_corruption(displayed, column):
    summary, ledger = displayed[0][0], displayed[1][0].copy(deep=True)
    ledger.loc[0, column] = "999"
    with pytest.raises(AssertionError, match=column):
        validate_tables(summary, ledger)


def test_reconciliation_uses_names_not_table_row_column_order(displayed):
    summary, ledger = displayed[0][0], displayed[1][0]
    before = deepcopy((summary, ledger))
    validate_tables(summary.iloc[::-1, ::-1], ledger.iloc[::-1, ::-1])
    pd.testing.assert_frame_equal(summary, before[0])
    pd.testing.assert_frame_equal(ledger, before[1])
