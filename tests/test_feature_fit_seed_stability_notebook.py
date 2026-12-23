"""AP259: fresh-kernel outputs and fixed-membership cached-view contracts."""
from copy import deepcopy
import json
from pathlib import Path

import pandas as pd
import pytest

from examples import feature_fit_seed_stability_offline as harness

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/85_feature_fit_seed_stability_offline.ipynb"


@pytest.fixture(scope="module")
def executed():
    import nbformat
    from nbclient import NotebookClient

    nb = nbformat.read(NOTEBOOK, as_version=4)
    return NotebookClient(nb, timeout=120, kernel_name="python3",
                          resources={"metadata": {"path": str(ROOT / "notebooks")}}).execute()


def test_clean_kernel_and_saved_outputs(executed):
    import nbformat

    for nb in (executed, nbformat.read(NOTEBOOK, as_version=4)):
        cells = [c for c in nb.cells if c.cell_type == "code"]
        assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
        outputs = [o for c in cells for o in c.outputs]
        assert not any(o.output_type == "error" for o in outputs)
        assert sum("image/png" in o.get("data", {}) for o in outputs) == 1
        assert any("text/html" in o.get("data", {}) for o in outputs)
        text = json.dumps(outputs)
        for expected in ("fixture_sha256", "membership_sha256", "source_variant_diagnostic_only",
                         "not_reviewed", "Synthetic", "fit_input_sha256", "delta_accuracy"):
            assert expected in text


@pytest.fixture(scope="module")
def oracle():
    return harness.run_example()


@pytest.fixture
def namespace(monkeypatch):
    import matplotlib
    matplotlib.use("Agg")

    calls = {"run": 0, "fit": 0}
    run, fit = harness.run_example, harness.RecordingForest.fit

    def run_spy(*args, **kwargs):
        assert not args and not kwargs  # Default fixture, seeds and configs only.
        calls["run"] += 1
        return run(*args, **kwargs)

    def fit_spy(self, *args, **kwargs):
        calls["fit"] += 1
        return fit(self, *args, **kwargs)

    def forbidden(*args, **kwargs):
        raise AssertionError("artifact writes forbidden in notebook")

    monkeypatch.setattr(harness, "run_example", run_spy)
    monkeypatch.setattr(harness.RecordingForest, "fit", fit_spy)
    monkeypatch.setattr(harness, "write_artifacts", forbidden)
    monkeypatch.chdir(ROOT / "notebooks")
    ns = {}
    with harness.network_blocked():
        for cell in json.loads(NOTEBOOK.read_text(encoding="utf-8"))["cells"]:
            if cell["cell_type"] == "code":
                exec(compile("".join(cell["source"]), str(NOTEBOOK), "exec"), ns)
    ns["_calls"] = calls
    return ns


def test_tables_match_helper_and_manifest(namespace, oracle):
    ns = namespace
    assert ns["cached"] == oracle
    assert ns["_calls"] == {"run": 1, "fit": 15}
    for name, key in (("metrics_table", "metrics"), ("paired_delta_table", "paired_deltas"),
                      ("metric_summary_table", "metric_summary"), ("delta_summary_table", "delta_summary")):
        pd.testing.assert_frame_equal(ns[name], pd.DataFrame(oracle[key]))
    assert ns["metadata_table"].iloc[0].cost_usd is None
    assert ns["metadata_table"].iloc[0].usage is None
    assert ns["metadata_table"].iloc[0].source_variant_diagnostic_only
    assert ns["metadata_table"].iloc[0].review_status == "not_reviewed"
    assert ns["membership_table"].set_index("split").rows.to_dict() == {"train": 24, "eval": 12}
    assert oracle["fixture_sha256"] == harness.digest(oracle["fixture"])
    assert oracle["membership_sha256"] == harness.digest(oracle["membership"])
    train_ids = [row["id"] for row in oracle["membership"]["train"]]
    eval_ids = {row["id"] for row in oracle["membership"]["eval"]}
    assert not set(train_ids) & eval_ids
    for record, shown in zip(oracle["fit_manifest"], ns["fit_manifest_table"].to_dict("records")):
        assert record["membership_sha256"] == shown["membership_sha256"] == oracle["membership_sha256"]
        assert record["fit_inputs"]["train_ids"] == train_ids
        assert record["fit_input_sha256"] == shown["fit_input_sha256"] == harness.digest(record["fit_inputs"])
        assert shown["parameters"] == harness.canonical(record["parameters"])
        assert shown["fit_calls"] == 1 and shown["train_rows"] == 24
        assert record["parameters"]["random_state"] == shown["seed"]
        assert shown["feature_columns"] == len(record["fit_inputs"]["feature_names"])
        predictions = [r for r in oracle["predictions"]
                       if r["seed"] == shown["seed"] and r["config"] == shown["config"]]
        assert {r["id"] for r in predictions} == eval_ids
    for _, cells in ns["fit_manifest_table"].groupby("config"):
        assert set(cells.seed) == set(harness.SEEDS)
        assert cells.fit_input_sha256.nunique() == cells.eval_features_sha256.nunique() == 1


def test_paired_delta_and_plot_units(namespace):
    ns = namespace
    lookup = ns["metrics_table"].set_index(["seed", "config"]).accuracy
    assert len(ns["paired_delta_table"]) == 10
    for row in ns["paired_delta_table"].itertuples():
        assert row.baseline == "embedding_only"
        assert row.delta_accuracy == lookup[row.seed, row.config] - lookup[row.seed, row.baseline]
    left, right = ns["axes"]
    assert left.get_ylim() == (0, 100)
    assert "%" in left.get_ylabel() and "percentage points" in right.get_ylabel()
    for axis in (left, right):
        assert "fit seed" in axis.get_xlabel()
        assert [t.get_text() for t in axis.get_xticklabels()] == [str(s) for s in harness.SEEDS]
        assert axis.get_legend() is not None
    for line, config in zip(left.lines, harness.CONFIGS):
        expected = ns["metrics_table"].query("config == @config").sort_values("seed").accuracy * 100
        assert list(line.get_ydata()) == list(expected)
    for line, config in zip(right.lines, harness.CONFIGS[1:]):
        expected = ns["paired_delta_table"].query("config == @config").sort_values("seed").delta_accuracy * 100
        assert list(line.get_ydata()) == list(expected)


@pytest.mark.parametrize("filters", [
    {}, {"seed": 11}, {"config": "embedding_manual"},
    {"seed": 23, "config": "embedding_manual_source"},
    {"seed": 0}, {"config": "absent"}, {"config": ""},
    {"seed": 11, "config": "embedding_only"},
])
def test_filters_do_not_refit_or_mutate(namespace, monkeypatch, filters):
    ns = namespace
    before = deepcopy(ns["cached"])
    tables = {name: ns[name].copy(deep=True) for name in ("metrics_table", "paired_delta_table")}

    def forbidden(*args, **kwargs):
        raise AssertionError("filter must not rerun or refit")

    monkeypatch.setattr(harness, "run_example", forbidden)
    monkeypatch.setattr(harness.RecordingForest, "fit", forbidden)
    with harness.network_blocked():
        for name, original in tables.items():
            expected = original
            for key, value in filters.items():
                expected = expected.loc[expected[key].eq(value)]
            selected = ns["filter_cached"](ns[name], **filters)
            pd.testing.assert_frame_equal(selected, expected)
            selected.loc[:, "seed"] = -1
            selected.loc[:, "config"] = "view-only"
            pd.testing.assert_frame_equal(ns[name], original)
    assert ns["cached"] == before
    assert ns["_calls"] == {"run": 1, "fit": 15}
