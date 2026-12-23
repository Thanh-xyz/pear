"""AP713: check actual notebook HTML and cleanup, not a second AP194 matrix."""
from html.parser import HTMLParser
from pathlib import Path
from threading import enumerate as threads

import nbformat
from nbclient import NotebookClient
import pytest

from notebooks.proxy_completion_order_walkthrough_view import run_walkthrough, offline_only

ROOT = Path(__file__).resolve().parents[1]


class Tables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = {}
        self.current = self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.current = dict(attrs)["id"]
            self.tables[self.current] = []
        elif tag == "tr":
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
        elif tag == "tr" and self.current:
            self.tables[self.current].append(self.row)
        elif tag == "table":
            self.current = None


def records(table):
    return [dict(zip(table[0], row)) for row in table[1:]]


def test_executed_html():
    nb = nbformat.read(ROOT / "notebooks/proxy_completion_order_walkthrough_offline.ipynb", as_version=4)
    NotebookClient(nb, timeout=120, resources={"metadata": {"path": str(ROOT)}}).execute()
    parser = Tables()
    for cell in nb.cells:
        for output in cell.get("outputs", []):
            assert output.output_type != "error"
            parser.feed(output.get("data", {}).get("text/html", ""))
    ledger = records(parser.tables["identity-ledger"])
    assert len(ledger) == 6
    assert [r["question_id"] for r in ledger] == [f"Q{i}" for i in range(6)]
    assert [int(r["complete_rank"]) for r in ledger] == [6, 3, 5, 2, 4, 1]
    assert [r["persist_rank"] for r in ledger] == [r["complete_rank"] for r in ledger]
    for i, row in enumerate(ledger):
        assert row["answer"] == f"synthetic-answer-{i}"
        assert row["tier"] == ("local", "flash", "pro")[i % 3]
    assert ledger[3]["cost"] == ledger[4]["tokens_in"] == "unknown"
    coverage = records(parser.tables["coverage"])
    assert coverage[0] == dict(metric="cost (USD)", known_requests="5", denominator_requests="6",
                               known_subtotal="0.017", complete_total="unknown")
    assert coverage[1]["known_requests"] == "5"
    assert coverage[2]["complete_total"] == "135"
    for i, row in enumerate(records(parser.tables["checkpoints"]), 1):
        assert row["successful_responses"] == row["SQLite_rows"] == row["stats_requests"] == str(i)
    stats, = records(parser.tables["stats"])
    assert stats["total_requests"] == "6" and stats["total_cost_usd"] == "unknown"
    assert stats["unknown_cost_requests"] == "1" and stats["cache_hits"] == "0"


def test_failure_joins_workers_and_restores_guards():
    import socket
    original = socket.socket
    with pytest.raises(AssertionError, match="injected failure"):
        run_walkthrough(fail_after_entry=True)
    assert not any(t.name.startswith("AP713") for t in threads())
    assert socket.socket is original


def test_offline_guards():
    import socket
    import httpx
    from src.chains import chain
    with offline_only():
        for call in (lambda: socket.socket(), lambda: socket.getaddrinfo("example.org", 443),
                     lambda: httpx.get("https://example.org"), lambda: chain._default_client_factory("local")):
            with pytest.raises(AssertionError, match="forbidden"):
                call()
