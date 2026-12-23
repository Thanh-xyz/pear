"""Reconcile persisted, executed display tables against the actual event ledger."""
import json
from html.parser import HTMLParser
from pathlib import Path

import numpy as np
import pytest

from notebooks.phobert_singleflight_walkthrough_view import run_walkthrough

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/phobert_singleflight_walkthrough_offline.ipynb"


class TableCells(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag == "td":
            self.cell = ""

    def handle_data(self, text):
        if self.cell is not None:
            self.cell += text

    def handle_endtag(self, tag):
        if tag == "td":
            self.row.append(self.cell.strip())
            self.cell = None
        elif tag == "tr" and self.row:
            self.rows.append(self.row)


def reconcile(tables):
    events, results, summary = (tables[k] for k in ("ledger", "results", "summary"))
    assert len(summary) == 9 and len(results) == 21
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))
    for row in summary:
        subset = [e for e in events if all(e[k] == row[k] for k in ("backend", "scenario"))]
        assert row["callers"] == row["joined_threads"] and row["alive_threads"] == 0
        for metric, event in [("load_attempts", "load_start"), ("load_successes", "load_success"),
                              ("load_errors", "load_error"), ("caller_ok", "call_ok"),
                              ("caller_errors", "call_error")]:
            assert row[metric] == sum(e["event"] == event for e in subset)
        if row["scenario"] == "independent":
            assert row["instances"] == row["load_successes"] == 2
            assert {e["instance"] for e in subset if e["event"] == "both_loaders_entered"} == {"A", "B"}
            starts = [e["seq"] for e in subset if e["event"] == "load_start"]
            finishes = [e["seq"] for e in subset if e["event"] == "load_success"]
            assert max(starts) < min(finishes)
        else:
            assert row["callers"] == 3 and row["load_successes"] == 1
            checkpoint = next(e["seq"] for e in subset if e["event"] == "all_contenders_observed")
            assert len({e["caller"] for e in subset if e["event"] == "lock_attempt" and e["seq"] < checkpoint}) == 3
            assert checkpoint < min(e["seq"] for e in subset if e["event"] in {"load_success", "load_error"})
            failed = row["scenario"] == "failure_retry"
            assert row["load_attempts"] == 1 + int(failed)
            assert row["caller_errors"] == int(failed)
            if failed:
                assert next(e for e in subset if e["event"] == "load_error")["flight"] == 1
                assert next(e for e in subset if e["event"] == "load_success")["flight"] == 2
        for result in [r for r in results if all(r[k] == row[k] for k in ("backend", "scenario"))]:
            assert result["matches_question"] and result["review_status"] == "not_reviewed"
            assert any(e["event"] == "inference" and all(e[k] == result[k] for k in
                       ("caller", "instance", "flight", "question")) for e in subset)
            value = float(result["question"])
            np.testing.assert_allclose([result[f"p{i}"] for i in (1, 2, 3)],
                                       1 / (1 + np.exp(-np.array([value, -value, value / 2]))))
        assert row["caller_ok"] == sum(all(r[k] == row[k] for k in ("backend", "scenario")) for r in results)


def test_live_helper_ledger():
    reconcile({name: frame.to_dict("records") for name, frame in run_walkthrough().items()})


def test_saved_executed_tables():
    notebook = json.loads(NOTEBOOK.read_text())
    cells = [c for c in notebook["cells"] if c["cell_type"] == "code"]
    assert cells and all(c["execution_count"] is not None for c in cells), "Run All and save outputs first"
    outputs = [o for c in cells for o in c["outputs"]]
    assert not any(o["output_type"] == "error" for o in outputs)
    payloads = [o["data"]["application/json"] for o in outputs if "application/json" in o.get("data", {})]
    assert len(payloads) == 1
    tables = payloads[0]
    reconcile(tables)
    html = ["".join(o["data"]["text/html"]) for o in outputs if "text/html" in o.get("data", {})]
    assert len(html) == 3
    # nbformat may sort JSON object keys; HTML uses the DataFrame column order.
    columns = {
        "ledger": "seq backend scenario instance caller flight event question".split(),
        "results": "backend scenario instance caller flight question p1 p2 p3 matches_question review_status".split(),
        "summary": "backend scenario callers instances load_attempts load_successes load_errors caller_ok caller_errors joined_threads alive_threads".split(),
    }
    for name, content in zip(("ledger", "results", "summary"), html):
        assert f"{name}: {len(tables[name])} rows" in content
        parser = TableCells()
        parser.feed(content)
        assert len(parser.rows) == len(tables[name])
        for actual, expected in zip(parser.rows, tables[name]):
            assert len(actual) == len(expected)
            for text, key in zip(actual, columns[name]):
                value = expected[key]
                if isinstance(value, float):
                    assert float(text) == pytest.approx(value, abs=1e-6)
                else:
                    assert text == str(value)
