"""Read actual saved Run All evidence, not notebook source strings alone."""
import json
from hashlib import sha256
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def evidence():
    nb = json.loads((ROOT / "notebooks/cache_upsert_snapshot_offline.ipynb").read_text())
    cells = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert all(c["execution_count"] is not None for c in cells)
    assert not any(o["output_type"] == "error" for c in cells for o in c["outputs"])
    for cell in cells:
        for output in cell["outputs"]:
            for line in "".join(output.get("text", [])).splitlines():
                if line.startswith("AP706_EVIDENCE="):
                    return json.loads(line.split("=", 1)[1])
    pytest.fail("missing executed evidence")


def check_payload(p, revision):
    values = {"old": ("old", "local", [1, 0, 0]),
              "new": ("new", "pro", [0, 1, 0]),
              "control": ("control", "flash", [0, 0, 1])}
    answer, tier, vector = values[revision]
    assert (p["answer"], p["tier"], p["embedding"], p["metadata"]) == (
        answer, tier, vector, {"revision": revision})
    assert " ".join(p["question"].split()) == ("control 7" if revision == "control" else "seed 7")


def test_saved_ledger(evidence):
    rows = {r["id"]: r for r in evidence["ledger"]}
    expected = {"insert_seed": "old", "insert_control": "control", "before_exact": "old",
                "before_old_region": "old", "before_new_region": None, "replace_seed": "new",
                "after_exact": "new", "after_old_region": None, "after_new_region": "new",
                "control_exact": "control", "control_semantic": "control"}
    assert list(rows) == list(expected)
    for key, revision in expected.items():
        row = rows[key]
        assert row["entry_count"] == (1 if key == "insert_seed" else 2)
        assert row["review_status"] == "not_reviewed"
        if revision is None:
            assert row["payload"] is None and row["hit"] is False
        else:
            check_payload(row["payload"], revision)
        if row["operation"] == "lookup" and revision:
            assert row["hit"] is True
            assert row["match_type"] == ("exact" if "exact" in key else "semantic")
    state = evidence["active"]
    assert len(state["entries"]) == len(state["index"]) == len(state["matrix_entries"]) == 2
    assert state["matrix"] == [[0, 0, 1], [0, 1, 0]]
    for entry, vector in zip(state["matrix_entries"], state["matrix"]):
        assert entry["embedding"] == vector
    check_payload(state["index"]["seed 7"], "new")
    check_payload(state["index"]["control 7"], "control")


def test_saved_faults(evidence):
    assert [(r["id"], r["error"]) for r in evidence["faults"]] == [
        ("dimension", "ValueError"), ("encoder", "RuntimeError"), ("allocation", "MemoryError")]
    for row in evidence["faults"]:
        assert row["unchanged"] and row["entry_count"] == 2
        assert row["before"] == row["after"] == evidence["active"]
        check_payload(row["exact"], "new")
        check_payload(row["semantic"], "new")
        check_payload(row["control"], "control")


def test_saved_schedule(evidence):
    rows = evidence["schedule"]
    assert [r["id"] for r in rows] == ["reader_snapshot_acquired", "writer_published",
        "old_reader_finished", "new_exact", "new_old_region", "new_new_region", "new_control"]
    assert rows[1]["state"] == evidence["active"]
    for pos, revision, kind in ((2, "old", "semantic"), (3, "new", "exact"),
                                (5, "new", "semantic"), (6, "control", "semantic")):
        check_payload(rows[pos]["payload"], revision)
        assert rows[pos]["hit"] and rows[pos]["match_type"] == kind
    assert not rows[4]["hit"] and rows[4]["payload"] is None
    assert all(r["entry_count"] == 2 for r in rows[3:])


def test_live_replay_and_hashes(evidence):
    from notebooks.cache_upsert_snapshot_view import run_demo
    assert run_demo() == evidence
    assert evidence["source_sha256"] == sha256((ROOT / "src/cache.py").read_bytes()).hexdigest()
    assert evidence["fixture_sha256"] == sha256(json.dumps(
        evidence["fixtures"], sort_keys=True).encode()).hexdigest()


def test_network_guard():
    import socket
    from notebooks import cache_upsert_snapshot_view as view
    from unittest.mock import patch
    with patch.object(view, "_run_guarded", side_effect=lambda: socket.create_connection(("localhost", 9))):
        with pytest.raises(AssertionError, match="network disabled"):
            view.run_demo()
