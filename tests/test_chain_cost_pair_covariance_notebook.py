"""Execute the presentation with a fresh kernel; verify numbers, not image bytes."""
from pathlib import Path

import nbformat
from nbclient import NotebookClient


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/chain_cost_pair_covariance_offline.ipynb"


def test_notebook_executes_and_reconciles_required_tables():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    notebook.cells.append(nbformat.v4.new_code_cell("""
assert len(manifest_table) == 8
assert manifest_table.n_variants.sum() == 16
assert len(marginal_table) == 4 and marginal_table.n_ids.eq(16).all()
assert marginal_table.sorted_cost_multiset_synthetic_usd.nunique() == 1
assert list(variance_table.index) == ['neighbor_pairs', 'reverse_pairs']
assert np.allclose(variance_table.mean_delta, 0)
assert np.allclose(variance_table.sample_covariance, [76 / 15, -5.6])
assert np.allclose(variance_table.sample_variance_delta, [16 / 15, 22.4])
assert np.allclose(variance_table.sample_variance_delta, variance_table.variance_from_covariance)
assert np.allclose(variance_table.exact_cluster_bootstrap_mean_variance, [.125, 2.625])
assert np.isclose(variance_ratio, 21)
assert interval_table.seed.eq(541).all() and interval_table.n_bootstrap.eq(2000).all()
assert (interval_table.ci95_low <= 0).all() and (interval_table.ci95_high >= 0).all()
assert interval_table.loc['reverse_pairs', 'width_synthetic_usd_per_question'] > interval_table.loc['neighbor_pairs', 'width_synthetic_usd_per_question']
assert len(fixture_sha256) == 64 and len(source_hashes) == 2
assert provenance.review_status.eq('not_reviewed').all()
assert len(fig_scatter.axes) == 2 and len(fig_ci.axes) == 1
assert 'synthetic USD/question' in fig_ci.axes[0].get_xlabel()
assert all(ax.get_xlabel() and ax.get_ylabel() and ax.get_legend() for ax in fig_scatter.axes)
"""))
    executed = NotebookClient(notebook, timeout=180, kernel_name="python3", resources={"metadata": {"path": str(ROOT)}}).execute()
    outputs = [out for cell in executed.cells if cell.cell_type == "code" for out in cell.outputs]
    assert not any(out.output_type == "error" for out in outputs)
    assert sum("image/png" in out.get("data", {}) for out in outputs) == 2
    html = "\n".join(out.get("data", {}).get("text/html", "") for out in outputs)
    for column in ("variant_ids", "sorted_cost_multiset_synthetic_usd", "sample_covariance", "variance_from_covariance", "ci95_low", "fixture_sha256"):
        assert column in html


def test_committed_presentation_has_saved_clean_outputs():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    code = [cell for cell in notebook.cells if cell.cell_type == "code"]
    assert all(cell.execution_count is not None for cell in code)
    assert all(out.output_type != "error" for cell in code for out in cell.outputs)
    assert sum("image/png" in out.get("data", {}) for cell in code for out in cell.outputs) == 2
