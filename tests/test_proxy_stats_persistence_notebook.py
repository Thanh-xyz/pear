"""Regression against actual executed HTML, not notebook source strings."""
from html.parser import HTMLParser
from pathlib import Path
import socket

import nbformat
from nbclient import NotebookClient
import pytest

from notebooks.proxy_stats_persistence_view import run_walkthrough


ROOT = Path(__file__).resolve().parents[1]


class Tables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = {}
        self.current = None
        self.cell = None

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


@pytest.fixture(scope="module")
def executed():
    notebook = nbformat.read(ROOT / "notebooks/proxy_stats_persistence_offline.ipynb", as_version=4)
    # Guard the separate kernel too; Unix sockets for its event loop remain allowed.
    guard = nbformat.v4.new_code_cell('''import socket
_socket = socket.socket
class OfflineSocket(_socket):
    def __init__(self, family=socket.AF_INET, *args, **kwargs):
        assert family not in (socket.AF_INET, socket.AF_INET6), "network forbidden"
        super().__init__(family, *args, **kwargs)
def denied(*args, **kwargs):
    raise AssertionError("DNS/network forbidden")
socket.socket = OfflineSocket
socket.getaddrinfo = denied
socket.create_connection = denied
''')
    notebook.cells.insert(0, guard)
    NotebookClient(notebook, timeout=180, resources={"metadata": {"path": str(ROOT)}}).execute()
    parser = Tables()
    for cell in notebook.cells:
        for output in cell.get("outputs", []):
            assert output.output_type != "error"
            html = output.get("data", {}).get("text/html")
            if html:
                parser.feed(html)
    return parser.tables


def records(table):
    return [dict(zip(table[0], row)) for row in table[1:]]


def test_executed_metrics_and_reopen(executed):
    rows = records(executed["metrics"])
    assert len(rows) == 20
    expected = {
        "empty": (0, 1, "NULL", "0", "NULL", "50", "NULL", "50"),
        "zero": (1, 2, "0", "0", "0", "25", "0", "47.5"),
        "unknown": (1, 2, "NULL", "0", "NULL", "50", "NULL", "50"),
        "mixed": (3, 4, "0.25", "0.25", "5", "10", "9.5", "46"),
        "complete": (3, 4, "1", "1", "10", "20", "28", "47"),
    }
    for case, (n, after_n, known, after_known, p50, after_p50, p95, after_p95) in expected.items():
        group = [r for r in rows if r["case"] == case]
        assert [r["stage"] for r in group] == ["before_close", "after_reopen", "after_append", "after_second_reopen"]
        for a, b in ((group[0], group[1]), (group[2], group[3])):
            assert {k: v for k, v in a.items() if k != "stage"} == {k: v for k, v in b.items() if k != "stage"}
        for row, count, subtotal, median, tail in ((group[0], n, known, p50, p95), (group[2], after_n, after_known, after_p50, after_p95)):
            assert row["requests (count)"] == str(count)
            assert row["known subtotal (USD)"] == subtotal
            assert row["p50 (ms; known latencies)"] == median
            assert row["p95 (ms; known latencies)"] == tail
            missing = case in ("unknown", "mixed")
            assert row["unknown cost (requests)"] == str(int(missing))
            assert row["total (USD; NULL=unknown)"] == ("NULL" if missing else subtotal)
            assert row["latency denominator (requests)"] == str(count - int(missing))
            hits = (int(case in ("mixed", "complete")) + int(row is group[2]))
            assert row["cache hits (count)"] == str(hits)
            rate = row["hit rate (hits/all requests)"]
            assert rate == "NULL" if count == 0 else float(rate) == pytest.approx(hits / count)
            savings = row["savings (USD; synthetic baseline)"]
            if missing or not count:
                assert savings == "NULL"
                assert row["savings (% of baseline)"] == "NULL"
            else:
                assert float(savings) == pytest.approx(count - float(subtotal))
                assert float(row["savings (% of baseline)"]) == pytest.approx(100 * float(savings) / count)


def test_executed_tiers_and_committed_rows(executed):
    tiers = records(executed["tiers"])
    assert len(tiers) == 60
    initial = {"empty": (0, 0, 0), "zero": (1, 0, 0), "unknown": (0, 0, 1),
               "mixed": (1, 1, 1), "complete": (1, 1, 1)}
    for row in tiers:
        counts = list(initial[row["case"]])
        if row["stage"] in ("after_append", "after_second_reopen"):
            counts[0] += 1
        count = counts[("local", "flash", "pro").index(row["tier"])]
        assert row["requests (count)"] == str(count)
        share = row["share (% of all requests)"]
        assert share == "NULL" if not sum(counts) else float(share) == pytest.approx(100 * count / sum(counts))
    ledger = records(executed["ledger"])
    assert len(ledger) == 13
    for case, counts in initial.items():
        group = [r for r in ledger if r["case"] == case]
        assert len(group) == sum(counts) + 1
        assert len({r["id"] for r in group}) == len(group)
        assert sum(r["synthetic request"] == f"AP697-synthetic-{sum(counts)}" for r in group) == 1
        assert group[-1]["cost (USD; SQL NULL preserved)"] == "0"
        assert group[-1]["latency (ms; SQL NULL preserved)"] == "50"
    mixed = [r for r in ledger if r["case"] == "mixed"]
    assert [r["cost (USD; SQL NULL preserved)"] for r in mixed] == ["0", "0.25", "NULL", "0"]
    assert [r["latency (ms; SQL NULL preserved)"] for r in mixed] == ["0", "10", "NULL", "50"]


def test_view_uses_only_temporary_sqlite_and_closes(monkeypatch):
    import sqlite3
    import tempfile
    real_connect = sqlite3.connect
    connections, paths = [], []

    def connect(path, *args, **kwargs):
        path = Path(path)
        assert path.parent.parent == Path(tempfile.gettempdir())
        assert path.parent.name.startswith("ap697-")
        result = real_connect(path, *args, **kwargs)
        connections.append(result)
        paths.append(path)
        return result

    def denied(*args, **kwargs):
        raise AssertionError("network forbidden")

    monkeypatch.setattr(sqlite3, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket.socket, "bind", denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)
    run_walkthrough()
    assert paths and all(not path.exists() for path in paths)
    for connection in connections:
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            connection.execute("SELECT 1")
