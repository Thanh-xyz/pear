"""AP145 synthetic notebook interface: no network, helper parity and saved outputs."""
import hashlib
import json
from pathlib import Path
import socket

import matplotlib
matplotlib.use("Agg")
import nbformat
import pandas as pd
import pytest

from examples.feature_ablation_paired_offline import run_example

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/65_feature_ablation_paired_offline.ipynb"


@pytest.fixture(scope="module")
def executed(tmp_path_factory):
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    namespace = {"AP145_OUTPUT_DIR": tmp_path_factory.mktemp("ap145")}
    with pytest.MonkeyPatch.context() as patch:
        def denied(*args, **kwargs):
            pytest.fail("AP145 must not use network")
        patch.setattr(socket.socket, "connect", denied)
        patch.setattr(socket, "create_connection", denied)
        for cell in notebook.cells:
            if cell.cell_type == "code":
                exec(compile(cell.source, str(NOTEBOOK), "exec"), namespace)
    return namespace


def test_helper_parity_and_unknown_metrics(executed):
    reference = run_example()
    assert executed["report"] == reference["report"]
    assert executed["run"]["outcomes"] == reference["outcomes"]
    table = executed["delta_table"]
    assert len(table) == 4
    for row in table.itertuples():
        comparison = reference["report"]["comparisons"][row.right]
        expected = comparison[row.metric]
        assert row.direction == "right - left"
        assert row.n_paired == 12
        assert row.n_eligible_pairs == expected["n_eligible_pairs"]
        assert row.n_eligible_groups == expected["n_eligible_groups"]
        assert row.n_excluded_pairs == 12 - expected["n_eligible_pairs"]
        for key in ("delta", "ci95_low", "ci95_high", "coverage_of_paired", "coverage_of_union"):
            actual = getattr(row, key)
            assert pd.isna(actual) if expected[key] is None else actual == expected[key]
    assert executed["pitfall_table"].n_paired.tolist() == [0]
    assert executed["pitfall_table"].paired_delta.isna().all()


def test_membership_and_artifact_contract(executed):
    membership = executed["membership"]
    assert len(membership) == 36 and membership.id.is_unique
    assert set(membership.review_status) == {"not_reviewed"}
    assert executed["scope"].set_index("split").loc["train", "n_groups"] == 12
    assert executed["scope"].set_index("split").loc["eval", "n_groups"] == 4
    assert sorted(executed["group_sizes"].query("split == 'eval'").n_rows) == [1, 2, 3, 6]
    directory = executed["output_dir"]
    assert (directory / "paired_accuracy_ci.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    for name, digest in json.loads((directory / "manifest.json").read_text()).items():
        assert hashlib.sha256((directory / name).read_bytes()).hexdigest() == digest
    saved = json.loads((directory / "deltas.json").read_text())
    assert all(r["delta"] is None for r in saved if r["metric"] == "cost")
    assert len(pd.read_csv(directory / "membership.csv")) == 36
    text = (directory / "report.md").read_text()
    assert "SYNTHETIC ONLY" in text and "week07 completion" in text
    ax = executed["ax"]
    assert "fraction" in ax.get_xlabel()
    assert "Synthetic" in ax.get_ylabel()
    assert ax.get_legend() is not None


def test_saved_clean_run_all():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    cells = [cell for cell in notebook.cells if cell.cell_type == "code"]
    assert [cell.execution_count for cell in cells] == list(range(1, len(cells) + 1))
    assert all(cell.outputs for cell in cells)
    assert not any(out.output_type == "error" for cell in cells for out in cell.outputs)
    assert any("image/png" in out.get("data", {}) for cell in cells for out in cell.outputs)
    source = "\n".join(cell.source for cell in cells)
    assert "run_example(" in source
    assert ".fit(" not in source and "np.quantile" not in source
