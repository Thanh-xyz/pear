from pathlib import Path
import sys
import tempfile

import nbformat
from nbclient import NotebookClient
from jupyter_client import KernelManager

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/tutor_mode_confounded_agreement_offline.ipynb"


def test_clean_run_all_in_memory():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    # Temporary kernelspec; never install into user/global Jupyter configuration.
    with tempfile.TemporaryDirectory(prefix="ap461-kernel-") as directory:
        from jupyter_client.kernelspec import KernelSpec
        km = KernelManager()
        km._kernel_spec = KernelSpec(argv=[sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
                                     display_name="AP461 temporary", language="python", resource_dir=directory)
        client = NotebookClient(nb, km=km, timeout=120, resources={"metadata": {"path": str(ROOT)}})
        try:
            client.execute()
        finally:
            if km.has_kernel:
                km.shutdown_kernel(now=True)
    outputs = [o for c in nb.cells if c.cell_type == "code" for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    assert any("image/png" in o.get("data", {}) for o in outputs)
    assert sum("text/html" in o.get("data", {}) for o in outputs) >= 2
    text = "\n".join(str(o) for o in outputs)
    assert "permutation_invariant" in text and "fixture_sha256" in text
    assert "not_reviewed" in text and "0.8" in text
