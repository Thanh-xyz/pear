"""AP710: runtime values, accounting, HTML and saved clean-kernel outputs."""
import json
from pathlib import Path

import pytest

from notebooks.cache_caller_alias_walkthrough_view import run_demo, tables

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def evidence():
    return run_demo()


def test_interventions_and_payloads(evidence):
    rows = evidence["matrix"]
    assert len(rows) == 21
    assert sum(r["outcome"] == "rejected" for r in rows) == 12
    for row in rows:
        assert row["before"] == row["after_exact"] == row["after_semantic"]
        assert row["before"]["answer"] == "synthetic-original"
        assert row["before"]["metadata"]["nested"]["items"] == ["synthetic-original"]
        assert row["before"]["embedding"] == [1., 0.]
        assert row["review_status"] == "not_reviewed"
        if row["outcome"] == "detached_copy_only":
            assert row["external_before"] != row["external_after"]
    for row in evidence["controls"]:
        assert row["before"] == row["after_exact"] == row["after_semantic"]
        assert row["before"]["answer"] == "synthetic-control"


def test_ledger_and_sensitivity(evidence):
    assert len(evidence["ledger"]) == 184
    for row in evidence["counters"]:
        actual = [r for r in evidence["ledger"] if r["case"] == row["case"]]
        assert row["ledger_lookups"] == len(actual) == row["hits"] + row["misses"]
        assert sum(r["hit"] for r in actual) == row["hits"]
    positive = evidence["positive_control"]
    for mode in ("exact", "semantic"):
        assert positive["before"][mode]["answer"] == "synthetic-original"
        assert positive["after"][mode]["answer"] == "synthetic-replaced"
        assert positive["after"][mode]["tier"] == "pro"


def test_html_is_complete(evidence):
    matrix, controls, accounting = tables(evidence)
    for frame in (matrix, controls, accounting):
        html = frame.to_html(index=False, escape=True)
        assert html.count("<tr") == len(frame) + 1
        assert "..." not in html
    html = matrix.to_html(index=False)
    assert all(r["case"] in html for r in evidence["matrix"])
    assert 'synthetic-original' in html and 'caller-edited' in html


def test_saved_notebook_executed():
    notebook = json.loads((ROOT / "notebooks/cache_caller_alias_walkthrough_offline.ipynb").read_text())
    cells = [c for c in notebook["cells"] if c["cell_type"] == "code"]
    assert all(c["execution_count"] is not None for c in cells)
    outputs = [o for c in cells for o in c["outputs"]]
    assert not any(o["output_type"] == "error" for o in outputs)
    html = "".join("".join(o.get("data", {}).get("text/html", [])) for o in outputs)
    assert "input:metadata_dict" in html and "semantic:tier" in html
    assert html.count('<table') == 3
    assert "ledger_lookups" in html and "after_semantic" in html
    text = "".join("".join(o.get("text", [])) for o in outputs)
    assert "184 actual lookups" in text and "PASS: synthetic caller isolation only" in text
