"""AP716: actual rendered HTML, clean-kernel replay and ownership events."""
from html.parser import HTMLParser
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

from notebooks.proxy_instance_lifecycle_view import offline_only, run_walkthrough

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/proxy_instance_lifecycle_offline.ipynb"


class Tables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables, self.current, self.cell = {}, None, None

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


@pytest.mark.parametrize("execute", [False, True], ids=["saved-output", "clean-kernel"])
def test_html(execute):
    nb = nbformat.read(NOTEBOOK, as_version=4)
    if execute:
        NotebookClient(nb, timeout=120, resources={"metadata": {"path": str(ROOT)}}).execute()
    parser = Tables()
    for cell in nb.cells:
        if cell.cell_type == "code":
            assert cell.execution_count is not None
        for output in cell.get("outputs", []):
            assert output.output_type != "error"
            parser.feed(output.get("data", {}).get("text/html", ""))
    replies = records(parser.tables["responses"])
    assert len(replies) == 11
    assert all(r["tokens"] == r["cost_usd"] == "unknown" for r in replies)
    assert all(r["review_status"] == "not_reviewed" for r in replies)
    counts = records(parser.tables["counts"])
    assert len(counts) == 15
    for row in counts:
        assert row["ledger_requests"] == row["response_requests"] == row["stats_requests"]
        assert row["denominator_requests"] == ("3" if row["app_id"].endswith("A") else
                                                "2" if row["app_id"].endswith("B") else "1")
    for scenario in ("injected", "owned"):
        actual = {(r["app_id"], r["tier"]): int(r["stats_requests"]) for r in counts}
        assert [actual[(scenario + "-A", t)] for t in ("local", "flash", "pro")] == [2, 1, 0]
        assert [actual[(scenario + "-B", t)] for t in ("local", "flash", "pro")] == [0, 0, 2]
    health = records(parser.tables["health"])
    before = {r["app_id"]: r for r in health if r["phase"] == "before_request"}
    for app_id in ("unused", "owned-A", "owned-B"):
        assert before[app_id]["pipeline_configured"] == before[app_id]["store_configured"] == "False"
    assert before["store-only"]["pipeline_configured"] == "False"
    assert before["store-only"]["store_configured"] == "True"
    events = records(parser.tables["events"])
    assert len(events) == 15  # 5 store ctor + 5 pipeline ctor + 5 store close
    assert not any(e["resource"] == "pipeline" and e["action"] == "close" for e in events)
    for e in events:
        if e["action"] == "close":
            assert (e["phase"] == "caller_cleanup") == (e["owner"] == "caller")
    lifecycle = records(parser.tables["lifecycle"])
    for r in lifecycle:
        if r["phase"] == "entered_before_request" and r["app_id"].startswith("owned"):
            assert r["constructors"] == r["closes"] == "0"
        if r["phase"] == "after_both_exit" and r["resource"] == "store":
            assert r["closes"] == ("1" if r["app_id"].startswith("owned") else "0")
    assert records(parser.tables["controls"]) == [dict(mutation="app_id", detected="True"),
                                                  dict(mutation="owner", detected="True")]


def test_repeatable_and_restored():
    import socket
    original = socket.socket
    first, second = run_walkthrough(), run_walkthrough()
    for name in first:
        assert first[name].equals(second[name])
    assert socket.socket is original


def test_offline_guards_restore_on_failure():
    import socket
    import httpx
    from src.chains import chain
    original = socket.socket
    with pytest.raises(RuntimeError):
        with offline_only():
            from proxy.store import RequestStore
            from proxy.pipeline import ProxyPipeline
            for call in (lambda: socket.socket(), lambda: socket.getaddrinfo("example.org", 443),
                         lambda: httpx.get("https://example.org"),
                         lambda: chain._default_client_factory("local"),
                         lambda: RequestStore(":memory:"), lambda: ProxyPipeline()):
                with pytest.raises(AssertionError, match="forbidden"):
                    call()
            raise RuntimeError("synthetic failure")
    assert socket.socket is original
