"""Execute the offline walkthrough from a fresh kernel; audit rendered evidence."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

import nbformat
from nbclient import NotebookClient
import pytest


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/chain_checkpoint_resume_offline.ipynb"


@pytest.fixture(scope="module")
def executed():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    for cell in notebook.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    # Kernel command is the repo interpreter, not a potentially live user kernel.
    from jupyter_client import KernelManager
    import sys
    manager = KernelManager(kernel_name="python3")
    manager.kernel_spec.argv = [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"]
    NotebookClient(notebook, km=manager, timeout=120, resources={"metadata": {"path": str(ROOT)}}).execute()
    return notebook


def test_checkpoint_tables_from_actual_bytes_and_ledger(executed):
    outputs = [o for c in executed.cells if c.cell_type == "code" for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    evidence, = [o.data["application/json"] for o in outputs if "application/json" in o.get("data", {})]
    assert {r["split"] for r in evidence["rows"]} == {"val"}
    assert {r["review_status"] for r in evidence["rows"]} == {"not_reviewed"}
    expected_keys = [("val", r["id"], c) for r in evidence["rows"] for c in evidence["configs"]]
    reconstructed = []
    for snap in evidence["snapshots"]:
        raw, manifest = snap["checkpoint"].encode(), snap["manifest"].encode()
        assert hashlib.sha256(raw).hexdigest() == snap["checkpoint_sha256"]
        assert hashlib.sha256(manifest).hexdigest() == snap["manifest_sha256"]
        records = [json.loads(line) for line in raw.splitlines()]
        saved = {(r["split"], r["id"], r["config"]) for r in records}
        assert len(saved) == len(records)
        calls = Counter((x["split"], x["id"], x["config"]) for x in snap["ledger"])
        if manifest:
            binding = json.loads(manifest)
            assert all(r["manifest_sha256"] == binding["fingerprint"] for r in records)
            assert binding["payload"]["model_profile_sha256"] is None
        for key in expected_keys:
            count = calls[key]
            reconstructed.append(dict(scenario=snap["scenario"], stage=snap["stage"], split=key[0], id=key[1], config=key[2], status="durable" if key in saved else "generated_unwritten" if count else "pending", calls=count, reexecuted=max(0, count-1), pairs_denominator=4))
    assert evidence["tables"]["checkpoint"] == reconstructed
    assert len(reconstructed) == 32
    for mode, total_calls in [("after_flush", 4), ("before_write", 5)]:
        snaps = {s["stage"]: s for s in evidence["snapshots"] if s["scenario"] == mode}
        assert len(snaps["interrupted"]["checkpoint"].splitlines()) == 1
        assert len(snaps["interrupted"]["ledger"]) == (1 if mode == "after_flush" else 2)
        assert len(snaps["resumed"]["ledger"]) == total_calls
        assert snaps["resumed"]["checkpoint"].startswith(snaps["interrupted"]["checkpoint"])
        for field in ("checkpoint", "manifest", "ledger"):
            assert snaps["resumed"][field] == snaps["noop_resume"][field]
        counts = Counter((x["split"], x["id"], x["config"]) for x in snaps["resumed"]["ledger"])
        assert counts[expected_keys[0]] == 1
        assert counts[expected_keys[1]] == (1 if mode == "after_flush" else 2)
        assert [x for x in evidence["tables"]["ledger"] if x["scenario"] == mode] == snaps["resumed"]["ledger"]
    assert len(evidence["tables"]["guards"]) == 4
    for guard in evidence["tables"]["guards"]:
        assert guard["calls_before"] == guard["calls_after"]
        assert guard["unchanged_bytes"] is True
        assert "NEW output_jsonl" in guard["reason"]
        snap = next(s for s in evidence["snapshots"] if s["scenario"] == guard["scenario"] and s["stage"] == "resumed")
        assert guard["manifest_sha256"] == snap["manifest_sha256"]
        assert guard["manifest_fingerprint"] == json.loads(snap["manifest"])["fingerprint"]
    assert evidence["tables"]["hashes"] == [{k: s[k] for k in ("scenario", "stage", "checkpoint_sha256", "manifest_sha256")} for s in evidence["snapshots"]]
    # Check the displayed HTML itself, not only a private Python variable.
    html = [o.data["text/html"] for o in outputs if "text/html" in o.get("data", {})]
    assert len(html) == 4
    import html as html_module
    for rendered, name in zip(html, ("checkpoint", "ledger", "guards", "hashes")):
        rendered_rows = re.findall(r"<tr[^>]*>(.*?)</tr>", rendered, re.S)[1:]
        table = evidence["tables"][name]
        assert len(rendered_rows) == len(table)
        for rendered_row, row in zip(rendered_rows, table):
            values = [html_module.unescape(re.sub(r"<[^>]+>", "", text)).strip() for text in re.findall(r"<td[^>]*>(.*?)</td>", rendered_row, re.S)]
            assert values == [str(v) for v in row.values()]


def test_saved_notebook_outputs_are_present():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    assert all(c.execution_count is not None for c in notebook.cells if c.cell_type == "code")
    assert any("application/json" in o.get("data", {}) for c in notebook.cells if c.cell_type == "code" for o in c.outputs)
