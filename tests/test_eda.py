"""EDA invariants: real denominators, train-only sampling, no inferred metrics."""
from hashlib import sha256
import json

import pandas as pd
import pytest

from scripts.eda_dataset import main
from src.eda import structure_figures, structure_summary, structure_tables, train_samples


@pytest.fixture
def frame():
    return pd.DataFrame([
        dict(id="001", source="math_vi", split="train", answer_type="expr", question="Tính α + 1", group_id="g1", level=2, gold="1", review_status="assistant_reviewed"),
        dict(id="002", source="math_vi", split="test", answer_type="expr", question="Test reserved", group_id="g2", level=3, gold="2", review_status="not_reviewed"),
        dict(id="003", source="vigsm8k", split="train", answer_type="number", question="Một hai ba", group_id="g3", level=None, gold="003", review_status="not_reviewed"),
        dict(id="004", source="vigsm8k", split="val", answer_type="number", question="Val reserved", group_id="g4", level=None, gold="4", review_status="not_reviewed"),
    ])


def test_composition_counts_and_unknown_metrics(frame):
    original = frame.copy(deep=True)
    summary = structure_summary(frame, {"dataset_sha256": "pinned"})
    assert summary["rows"] == summary["unique_ids"] == summary["known_groups"] == 4
    assert summary["group_leakage_groups"] == summary["structural_finding_records"] == 0
    assert summary["dataset_sha256"] == "pinned"
    assert all(summary[k] is None for k in ["model_accuracy", "model_cost_usd", "model_latency_s", "routing_label_distribution"])
    table = structure_tables(frame)["source_split"]
    assert table.loc["math_vi"].to_dict() == dict(train=1, val=0, test=1, total=2)
    pd.testing.assert_frame_equal(frame, original)
    json.dumps(summary, allow_nan=False)


def test_length_units_and_train_only_denominator(frame):
    table = structure_tables(frame)["train_lengths"].set_index(["source", "metric"])
    assert table.loc[("math_vi", "question_chars"), "mean"] == len("Tính α + 1")
    assert table.loc[("math_vi", "question_whitespace_units"), "mean"] == 4
    assert table.loc[("vigsm8k", "question_whitespace_units"), "mean"] == 3
    assert table["rows"].eq(1).all() and table["scope"].eq("train").all()


def test_group_leakage_missing_and_findings_are_separate(frame):
    frame.loc[1, "group_id"] = "g1"
    frame.loc[2, "group_id"] = " "
    frame.loc[3, "group_id"] = None
    frame.loc[3, "id"] = "003"
    s = structure_summary(frame, {})
    assert s["group_leakage_groups"] == 1
    assert s["structural_finding_records"] == 6  # 2 duplicate + 2 missing + 2 crossing
    assert s["structural_finding_ids"] == 3


def test_missing_math_level_is_explicit(frame):
    frame.loc[0, "level"] = None
    levels = structure_tables(frame)["math_levels"]
    assert levels.loc["unknown", "train"] == 1
    levels = structure_tables(frame.drop(columns="level"))["math_levels"]
    assert levels.loc["unknown"].sum() == 2


def test_sample_is_deterministic_train_only_and_not_reviewed(frame):
    sample = train_samples(frame, per_source=10)
    pd.testing.assert_frame_equal(sample, train_samples(frame.sample(frac=1, random_state=7), per_source=10))
    assert sample["id"].tolist() == ["001", "003"]
    assert sample["split"].eq("train").all() and sample["sample_review_status"].eq("not_reviewed").all()
    assert "gold" not in sample and "review_status" not in sample
    assert frame.loc[0, "review_status"] == "assistant_reviewed"
    assert train_samples(frame[frame.split.ne("train")]).empty


@pytest.mark.parametrize("count", [0, -1, 1.5, True])
def test_bad_sample_size(frame, count):
    with pytest.raises(ValueError, match="positive integer"):
        train_samples(frame, per_source=count)


@pytest.mark.parametrize("defect", ["empty", "split", "question", "missing_identity", "missing_column"])
def test_invalid_structure_fails_closed(frame, defect):
    if defect == "empty": frame = frame.iloc[:0]
    elif defect == "split": frame.loc[0, "split"] = "unknown"
    elif defect == "question": frame.loc[0, "question"] = None
    elif defect == "missing_identity": frame.loc[0, "source"] = None
    else: frame = frame.drop(columns="group_id")
    with pytest.raises(ValueError):
        structure_tables(frame)


def test_figures_contain_real_counts_and_zero_baselines(frame):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    figures = structure_figures(frame)
    assert len(figures) == 3
    ax = figures["source_split"].axes[0]
    assert sum(p.get_width() for p in ax.patches) == 4
    assert ax.get_xlim()[0] == 0
    assert figures["math_levels"].axes[0].get_ylim()[0] == 0
    assert "TRAIN only" in figures["train_question_lengths"].axes[0].get_title()
    for f in figures.values(): plt.close(f)


def test_no_math_or_train_is_represented_without_fabrication(frame):
    frame = frame.loc[frame.split.eq("val")]
    tables = structure_tables(frame)
    assert tables["math_levels"].empty and tables["train_lengths"].empty
    json.dumps(structure_summary(frame, {}), allow_nan=False)


def test_cli_export_identity_immutability_and_no_overwrite(frame, tmp_path, capsys):
    data = tmp_path / "dataset.jsonl"
    data.write_text("".join(json.dumps(r) + "\n" for r in frame.drop(columns="level").to_dict("records")))
    manifest = dict(version="test-v2", files=[dict(path=data.name, size_bytes=data.stat().st_size, sha256=sha256(data.read_bytes()).hexdigest())])
    data.with_name("manifest.json").write_text(json.dumps(manifest))
    before = data.read_bytes()
    out = tmp_path / "eda"
    assert main(["--data", str(data), "--output-dir", str(out)]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary == json.loads((out / "summary.json").read_text())
    assert summary["dataset_sha256"] == sha256(before).hexdigest()
    with pytest.raises(ValueError, match="overwrite"):
        main(["--data", str(data), "--output-dir", str(out)])
    assert data.read_bytes() == before
    with pytest.raises(SystemExit):
        main(["--data", str(data), "--figures"])
