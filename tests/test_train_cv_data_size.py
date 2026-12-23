"""Synthetic-only tests: never open any real held-out labels or APIs."""
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

SPEC = importlib.util.spec_from_file_location("train_cv_data_size", Path(__file__).resolve().parents[1] / "scripts/train_cv_data_size.py")
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)


def fixture():
    rng = np.random.default_rng(7)
    n = 60
    y = np.tile([False, True], n // 2)
    frame = pd.DataFrame(dict(id=[f"id{i}" for i in range(n)], group_id=[f"g{i//2}" for i in range(n)], correct_local=y, correct_flash=True, correct_pro=True))
    x = rng.normal(size=(n, 4))
    x[:, 0] += y * 2
    return frame, x


def test_nested_and_seeded():
    indices = np.arange(100)
    small = m.nested_subset(indices, .1, 42)
    large = m.nested_subset(indices, .5, 42)
    np.testing.assert_array_equal(small, large[:10])
    assert set(m.nested_subset(indices, 1, 42)) == set(indices)
    with pytest.raises(ValueError):
        m.nested_subset(indices, 0, 42)


@pytest.mark.parametrize("bad", [None, 0, "false"])
def test_missing_not_wrong(bad):
    frame, _ = fixture()
    frame["correct_local"] = frame.correct_local.astype(object)
    frame.loc[0, "correct_local"] = bad
    with pytest.raises(ValueError, match="nonboolean"):
        m.validate_labels(frame)


def test_duplicates_rejected():
    frame, _ = fixture()
    frame.loc[0, "id"] = frame.loc[1, "id"]
    with pytest.raises(ValueError, match="Duplicate"):
        m.validate_labels(frame)


def test_cv_no_group_leakage_deterministic(monkeypatch):
    frame, x = fixture()
    original = m.nested_subset
    calls = []
    def spy(train, fraction, seed):
        selected = original(train, fraction, seed)
        # Group siblings must either both belong to fold train or neither.
        train_groups = set(frame.group_id.iloc[train])
        assert all((i in train) == (frame.group_id.iloc[i] in train_groups) for i in range(len(frame)))
        assert set(selected) <= set(train)
        calls.append(1)
        return selected
    monkeypatch.setattr(m, "nested_subset", spy)
    a = m.run_cv(frame, x, fractions=(.1, .5, 1.), seeds=(42, 43), folds=3, bootstrap_repeats=20)
    b = m.run_cv(frame, x, fractions=(.1, .5, 1.), seeds=(42, 43), folds=3, bootstrap_repeats=20)
    assert a == b
    assert len(calls) == 36
    assert a["n_groups"] == 30
    assert a["apgr"] is None
    assert a["results"][-1]["seed_auc_sd"] == 0
    assert len(a["fold_records"]) == 18


def test_target_or_group_insufficiency():
    frame, x = fixture()
    frame["correct_local"] = True
    with pytest.raises(ValueError, match="Insufficient"):
        m.run_cv(frame, x)


def test_output_roundtrip(tmp_path):
    import json
    frame, x = fixture()
    result = m.run_cv(frame, x, fractions=(.5, 1.), seeds=(42, 43), folds=3, bootstrap_repeats=20)
    result["input_sha256"] = {"synthetic": "test"}
    m.write_outputs(result, tmp_path)
    saved = json.loads((tmp_path / "data_size.json").read_text())
    assert "TRAIN-CV" in saved["scope"]
    assert (tmp_path / "train_cv_data_size.png").stat().st_size > 1000
    assert "KHÔNG phải val/test" in (tmp_path / "TRAIN_CV_REPORT.md").read_text()
