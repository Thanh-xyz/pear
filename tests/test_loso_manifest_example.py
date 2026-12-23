"""Membership evidence for the synthetic-only four-source LOSO example."""
import json
from pathlib import Path
import runpy

import pandas as pd
import pytest

from examples import loso_manifest_offline as example


def test_four_folds_keep_eval_and_purge_all_shared_groups():
    frame = example.build_fixture()
    report = example.run_example(frame=frame)
    assert len(report["manifests"]) == 4
    assert {m["held_out_source"] for m in report["manifests"]} == set(frame.source)
    assert frame.groupby("group_id").source.nunique().max() == 4
    assert sorted(frame.groupby("group_id").source.nunique()).count(2) == 2
    for fold in report["manifests"]:
        train, evaluation, purged = (pd.DataFrame(fold[key]) for key in ("train", "eval", "purged"))
        assert set(train.source).isdisjoint(evaluation.source)
        assert set(train.group_id).isdisjoint(evaluation.group_id)
        assert set(purged.group_id) <= set(evaluation.group_id)
        assert not purged.source.eq(fold["held_out_source"]).any()
        assert fold["eval"] == example.members(frame.loc[frame.source.eq(fold["held_out_source"])])
        assert [fold[k] for k in ("n_train", "n_eval", "n_overlap_dropped")] == [5, 3, 4]
        assert fold["n_train"] + fold["n_eval"] + fold["n_overlap_dropped"] == len(frame)
        all_ids = [row["id"] for key in ("train", "eval", "purged") for row in fold[key]]
        assert len(all_ids) == len(set(all_ids)) == len(frame)
        assert set(all_ids) == set(frame.id)


def test_manifest_matches_actual_fit_evaluator_inputs_without_mutation(monkeypatch):
    real_helper = example.run_loso_ablation
    calls, observed = [], []

    def spy(frame, factory, *, evaluator):
        calls.append(True)

        def recording_factory():
            router = factory()
            original_fit = router.fit

            def fit(train):
                router.observed_train = example.members(train)
                return original_fit(train)

            router.fit = fit
            return router

        def recording_evaluator(router, evaluation):
            observed.append((router.observed_train, example.members(evaluation)))
            return evaluator(router, evaluation)

        return real_helper(frame, recording_factory, evaluator=recording_evaluator)

    monkeypatch.setattr(example, "run_loso_ablation", spy)
    frame = example.build_fixture()
    frame.index = [7] * len(frame)  # Membership must use IDs, not pandas indices.
    before = frame.copy(deep=True)
    report = example.run_example(frame=frame)
    assert calls == [True]
    assert len(observed) == 4
    for fold, (train, evaluation) in zip(report["manifests"], observed, strict=True):
        assert fold["train"] == train
        assert fold["eval"] == evaluation
    pd.testing.assert_frame_equal(frame, before)


def test_repeatable_json_and_verified_hashes(tmp_path):
    first, second = tmp_path / "first.json", tmp_path / "second.json"
    report = example.run_example(first)
    assert example.run_example(second) == report
    assert first.read_bytes() == second.read_bytes()
    assert json.loads(first.read_text(encoding="utf-8")) == report
    assert report["fixture_sha256"] == example.content_hash(report["fixture"])
    assert report["report_sha256"] == example.content_hash(
        {key: value for key, value in report.items() if key != "report_sha256"})
    for fold in report["manifests"]:
        assert fold["manifest_sha256"] == example.content_hash(
            {key: value for key, value in fold.items() if key != "manifest_sha256"})


def test_import_does_not_run_or_write(monkeypatch, tmp_path, capsys):
    import eval.ablation

    def forbidden(*args, **kwargs):
        pytest.fail("Import must not execute LOSO")

    monkeypatch.setattr(eval.ablation, "run_loso_ablation", forbidden)
    script = Path(example.__file__).resolve()
    monkeypatch.chdir(tmp_path)
    runpy.run_path(str(script), run_name="import_check")
    assert not list(tmp_path.iterdir())
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("invalid", ["duplicate_id", "numeric_id", "missing_group", "three_sources"])
def test_reject_ambiguous_membership(invalid):
    frame = example.build_fixture()
    if invalid == "duplicate_id":
        frame.loc[1, "id"] = frame.loc[0, "id"]
    elif invalid == "numeric_id":
        frame["id"] = range(len(frame))
    elif invalid == "missing_group":
        frame.loc[0, "group_id"] = None
    else:
        frame = frame.loc[frame.source.ne("synthetic-D")]
    with pytest.raises(ValueError):
        example.run_example(frame=frame)
