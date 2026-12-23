"""Notebook is a thin, executed presentation of the shared offline example."""
from pathlib import Path

import nbformat


def test_notebook_contract_and_saved_outputs():
    path = Path("notebooks/cache_bootstrap_undefined_replicates_offline.ipynb")
    nb = nbformat.read(path, as_version=4)
    nbformat.validate(nb)
    source = "\n".join(c.source for c in nb.cells)
    assert "examples.cache_bootstrap_undefined_replicates_offline" in source
    for token in ("synthetic", "not_reviewed", "None", "conditional", "safety", "seed"):
        assert token in source
    code = [c for c in nb.cells if c.cell_type == "code"]
    assert all(c.execution_count is not None for c in code)
    outputs = [o for c in code for o in c.get("outputs", [])]
    assert not any(o.output_type == "error" for o in outputs)
    assert any("image/png" in o.get("data", {}) for o in outputs)
    assert any("text/html" in o.get("data", {}) for o in outputs)
    assert "bootstrap_cache_groups(" not in source  # no copied metric/audit logic
