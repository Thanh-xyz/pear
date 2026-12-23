import json

import pandas as pd
import pytest

from examples.learning_curve_eval_panel_control_offline import (
    FRACTIONS, analyze_panels, build_fixture, run_example,
)


def test_reference_values_and_manifest_alignment():
    frame, panels = build_fixture()
    before = frame.copy(deep=True)
    report = analyze_panels(frame, panels)
    table = pd.DataFrame(report["metrics"])
    assert table.loc[table.panel == "changing_panel", "auc"].tolist() == [.125, .25, .75, .875]
    assert table.loc[table.panel == "common_panel", "auc"].tolist() == [.5] * 4
    assert report["fractions"] == list(FRACTIONS)
    assert len(frame) == 20
    pd.testing.assert_frame_equal(frame, before)
    lookup = frame.set_index("id")
    for manifest, metric in zip(report["manifests"], report["metrics"], strict=True):
        assert len(manifest["ids"]) == metric["n_samples"]
        assert len(manifest["group_ids"]) == metric["n_groups"]
        assert metric["n_positive"] == metric["n_negative"] == metric["n_samples"] // 2
        assert metric["n_samples"] == (4 if metric["panel"] == "common_panel" else 8)
        for member in manifest["members"]:
            assert lookup.loc[member["id"], "group_id"] == member["group_id"]
    common = [m for m in report["manifests"] if m["panel"] == "common_panel"]
    assert len({m["scores_sha256"] for m in common}) == 1
    assert len({m["membership_sha256"] for m in common}) == 1


def test_row_and_panel_order_invariant():
    frame, panels = build_fixture()
    assert analyze_panels(frame, panels) == analyze_panels(
        frame.iloc[::-1], {f: list(reversed(ids)) for f, ids in reversed(list(panels.items()))})


@pytest.mark.parametrize("where", ["fixture", "panel"])
def test_duplicates_rejected(where):
    frame, panels = build_fixture()
    if where == "fixture":
        frame = pd.concat([frame, frame.iloc[:1]])
    else:
        panels[.1].append(panels[.1][0])
    with pytest.raises(ValueError, match="Duplicate"):
        analyze_panels(frame, panels)


@pytest.mark.parametrize("kind", ["empty", "single_class"])
def test_undefined_common_panel(kind):
    frame, panels = build_fixture()
    # Moving panels remain valid and two-class; only their intersection degenerates.
    for fraction in FRACTIONS:
        panels[fraction] = [i for i in panels[fraction] if not i.startswith("common")]
        if kind == "single_class":
            panels[fraction].append("common-a-0")
    report = analyze_panels(frame, panels)
    for metric in report["metrics"]:
        if metric["panel"] == "common_panel":
            assert metric["auc"] is None
            assert metric["status"] == "undefined"
            assert metric["reason"] == ("empty_panel" if kind == "empty" else "single_class")
        else:
            assert metric["status"] == "defined"
    json.dumps(report, allow_nan=False)


def test_empty_individual_panel():
    frame, panels = build_fixture()
    panels[.1] = []
    report = analyze_panels(frame, panels)
    assert report["metrics"][0]["auc"] is None
    assert report["metrics"][0]["reason"] == "empty_panel"


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), "0.3", True])
def test_invalid_score(bad):
    frame, panels = build_fixture()
    frame["score"] = frame.score.astype(object)
    frame.loc[0, "score"] = bad
    with pytest.raises(ValueError, match="scores"):
        analyze_panels(frame, panels)


def test_unknown_ids_rejected():
    frame, panels = build_fixture()
    panels[.1].append("absent")
    with pytest.raises(ValueError, match="Unknown"):
        analyze_panels(frame, panels)


def test_serialized_outputs(tmp_path):
    report = run_example(tmp_path)
    assert json.loads((tmp_path / "replay.json").read_text()) == report
    assert len(pd.read_csv(tmp_path / "metrics.csv")) == 8


def test_notebook_imports_helper_without_reimplementing_auc():
    from pathlib import Path
    notebook = json.loads(Path("notebooks/learning_curve_eval_panel_control_offline.ipynb").read_text())
    code = "\n".join("".join(c["source"]) for c in notebook["cells"] if c["cell_type"] == "code")
    assert "examples.learning_curve_eval_panel_control_offline import" in code
    assert "roc_auc_score" not in code
