"""Inspect saved outputs as well as the shared deterministic harness."""
from pathlib import Path

import nbformat

from examples.tutor_rater_assignment_offline import run_example


def test_notebook_imports_harness_and_has_executed_outputs():
    path = Path(__file__).resolve().parents[1] / "notebooks/tutor_rater_assignment_offline.ipynb"
    nb = nbformat.read(path, as_version=4)
    nbformat.validate(nb)
    cells = [c for c in nb.cells if c.cell_type == "code"]
    source = "\n".join(c.source for c in cells)
    assert "from examples.tutor_rater_assignment_offline import run_example" in source
    assert "def analyze_panel" not in source
    assert all(c.execution_count is not None and c.outputs for c in cells)
    assert not any(o.output_type == "error" for c in cells for o in c.outputs)
    rendered = "\n".join(o.get("text", "") + o.get("data", {}).get("text/plain", "")
                         for c in cells for o in c.outputs)
    assert run_example()["result_hash"] in rendered
    assert "not_identifiable_no_pairs" in rendered
    assert "PASS: synthetic descriptive witness only" in rendered
