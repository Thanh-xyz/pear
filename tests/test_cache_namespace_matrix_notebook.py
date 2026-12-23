"""Execute notebook cells in-process, with network and live factory forbidden."""
from pathlib import Path
from unittest.mock import Mock
import hashlib

import nbformat
import pandas as pd

from src.chains import chain

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/cache_namespace_matrix_offline.ipynb"


def test_notebook_executes_offline_and_reconciles(monkeypatch):
    forbidden = Mock(side_effect=AssertionError("Network/default factory forbidden"))
    for target in ("socket.socket.connect", "socket.socket.connect_ex", "socket.create_connection",
                   "socket.getaddrinfo", "socket.socket.bind", "socket.socket.listen"):
        monkeypatch.setattr(target, forbidden)
    monkeypatch.setattr(chain, "_default_client_factory", forbidden)
    monkeypatch.chdir(ROOT / "notebooks")
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    namespace = {"__name__": "__notebook__"}
    for index, cell in enumerate(nb.cells):
        if cell.cell_type == "code":
            exec(compile(cell.source, f"{NOTEBOOK.name}:cell{index}", "exec"), namespace)
    forbidden.assert_not_called()
    summary = namespace["summary"]
    assert summary["order"].tolist() == ["full→hint", "hint→full"]
    assert summary[["requests", "cache_hits", "model_generations", "factory_calls", "router_calls"]].values.tolist() == [[16, 8, 11, 11, 2]] * 2
    assert namespace["provenance"]["review_status"] == "not_reviewed"
    assert namespace["provenance"]["provider_price_usd"] is None
    for path, digest in namespace["provenance"]["source_sha256"].items():
        assert digest == hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
    for order, table in namespace["tables"].items():
        pd.testing.assert_frame_equal(table.drop(columns=["request_no", "control"]),
                                      pd.DataFrame(namespace["reports"][order]["rows"]))
        assert set(namespace["columns"]).issubset(table.columns)
        assert table.groupby("mode")["cached"].sum().to_dict() == {"full": 4, "hint": 4}
    assert namespace["grouped"]["requests"].sum() == 32


def test_saved_clean_run_outputs():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    code = [cell for cell in nb.cells if cell.cell_type == "code"]
    assert [cell.execution_count for cell in code] == list(range(1, len(code) + 1))
    assert all(output.output_type != "error" for cell in code for output in cell.outputs)
    outputs = [output for cell in code for output in cell.outputs]
    tables = [o for o in outputs if "text/html" in o.get("data", {})]
    assert len(tables) == 4  # summary, two request tables, grouped accounting
    assert any("32 synthetic requests" in o.get("text", "") for o in outputs)
