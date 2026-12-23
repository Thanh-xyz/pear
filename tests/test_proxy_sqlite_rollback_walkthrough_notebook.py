"""AP711 regression: actual executed HTML plus negative accounting controls."""
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path
import sqlite3
import tempfile

import nbformat
from nbclient import NotebookClient
import pytest

from notebooks.proxy_sqlite_rollback_walkthrough_view import (
    assert_accounting, run_walkthrough,
)

ROOT = Path(__file__).resolve().parents[1]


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


@pytest.fixture(scope="module")
def executed():
    nb = nbformat.read(ROOT / "notebooks/proxy_sqlite_rollback_walkthrough_offline.ipynb", as_version=4)
    nb.cells.insert(0, nbformat.v4.new_code_cell('''import socket
_socket = socket.socket
class OfflineSocket(_socket):
    def __init__(self, family=socket.AF_INET, *args, **kwargs):
        assert family not in (socket.AF_INET, socket.AF_INET6), "network forbidden"
        super().__init__(family, *args, **kwargs)
def denied(*args, **kwargs):
    raise AssertionError("network forbidden")
socket.socket = OfflineSocket
socket.getaddrinfo = denied
socket.create_connection = denied
'''))
    NotebookClient(nb, timeout=180, resources={"metadata": {"path": str(ROOT)}}).execute()
    parser = Tables()
    for cell in nb.cells:
        for output in cell.get("outputs", []):
            assert output.output_type != "error"
            html = output.get("data", {}).get("text/html")
            if html:
                parser.feed(html)
    return {key: [dict(zip(table[0], row)) for row in table[1:]]
            for key, table in parser.tables.items()}


def check_events(events):
    assert len(events) == 24
    for row in events:
        seed = int(not row["case"].startswith("empty"))
        stage = row["stage"]
        failure = int(stage != "before_abort")
        recovery = int(stage in ("after_recovery", "after_reopen"))
        assert int(row["attempted"]) == seed + failure + recovery
        assert int(row["successful"]) == int(row["persisted"]) == seed + recovery
        assert int(row["failed"]) == failure
        assert row["in_transaction"] == "False"
        assert row["review_status"] == "not_reviewed"


def test_executed_tables(executed):
    check_events(executed["events"])
    snapshots = executed["snapshots"]
    assert len(snapshots) == 28
    assert {r["question_hash"] for r in snapshots} == {"committed-seed", "committed-recovery"}
    for event in executed["events"]:
        case, stage = event["case"], event["stage"]
        rows = [r for r in snapshots if (r["case"], r["stage"]) == (case, stage)]
        assert len(rows) == int(event["persisted"])
        metrics = {(r["metric"], r["tier"]): r["value"] for r in executed["metrics"]
                   if (r["case"], r["stage"]) == (case, stage)}
        assert int(metrics["total_requests", "all"]) == len(rows)
        assert int(metrics["tier_counts", "pro"]) == 0
        unknown = int(case.startswith("unknown"))
        assert int(metrics["unknown_cost_requests", "all"]) == unknown
        if unknown or not rows:
            assert metrics["total_cost_usd", "all"] == "NULL"
        recovered = stage in ("after_recovery", "after_reopen")
        assert int(metrics["cache_hits", "all"]) == int(recovered)
        if rows:
            assert float(metrics["cache_hit_rate", "all"]) == pytest.approx(int(recovered) / len(rows))
            assert float(metrics["latency_ms_p50", "all"]) == (20 if len(rows) == 2 else 30 if recovered else 10)
            assert float(metrics["latency_ms_p95", "all"]) == pytest.approx(29 if len(rows) == 2 else 30 if recovered else 10)
        else:
            assert metrics["cache_hit_rate", "all"] == "NULL"
    for case in {r["case"] for r in snapshots}:
        groups = [[{k: v for k, v in r.items() if k != "stage"} for r in snapshots
                   if r["case"] == case and r["stage"] == stage]
                  for stage in ("before_abort", "after_abort", "after_recovery", "after_reopen")]
        assert groups[0] == groups[1]
        assert groups[2] == groups[3]


def test_negative_rendered_failed_row_counted_as_persisted(executed):
    events = deepcopy(executed["events"])
    next(r for r in events if r["stage"] == "after_abort")["persisted"] = "99"
    with pytest.raises(AssertionError):
        check_events(events)


def test_temporary_databases_and_closed_connections(monkeypatch, tmp_path):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    real_connect = sqlite3.connect
    connections = []

    def connect(path, *args, **kwargs):
        assert Path(path).resolve().is_relative_to(tmp_path.resolve())
        assert Path(path).parent.name.startswith("ap711-")
        db = real_connect(path, *args, **kwargs)
        connections.append(db)
        return db

    monkeypatch.setattr(sqlite3, "connect", connect)
    results = run_walkthrough()
    assert connections
    for db in connections:
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            db.execute("SELECT 1")
    assert not list(tmp_path.iterdir())
    bad = deepcopy(results[1])
    bad["stats"]["total_requests"] += 1
    with pytest.raises(AssertionError):
        assert_accounting(bad["event"], bad["rows"], bad["stats"])
