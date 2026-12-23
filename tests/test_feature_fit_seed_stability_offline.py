import json
import socket

import numpy as np
import pytest

from examples import feature_fit_seed_stability_offline as harness


@pytest.fixture(autouse=True)
def offline():
    with harness.network_blocked():
        yield


@pytest.fixture(scope="module")
def result():
    return harness.run_example()


def test_repeat_and_loop_order_invariance(result):
    assert harness.run_example() == result
    assert harness.run_example(seeds=reversed(harness.SEEDS), configs=reversed(harness.CONFIGS)) == result


def test_actual_fit_manifest_and_locked_inputs(result):
    assert len(result["fit_manifest"]) == len(result["metrics"]) == 15
    assert len(result["predictions"]) == 180
    assert len(result["paired_deltas"]) == 10
    assert result["fixture_sha256"] == harness.digest(result["fixture"])
    for config in harness.CONFIGS:
        cells = [x for x in result["fit_manifest"] if x["config"] == config]
        assert len({x["fit_input_sha256"] for x in cells}) == 1
        assert len({x["eval_features_sha256"] for x in cells}) == 1
        for cell in cells:
            assert cell["fit_calls"] == 1
            assert cell["parameters"] == dict(harness.RecordingForest(
                random_state=cell["seed"], **harness.HEAD_PARAMS).get_params())
            assert cell["fit_input_sha256"] == harness.digest(cell["fit_inputs"])
            assert cell["fit_inputs"]["y"] == [r["gold"] for r in result["fixture"]["train"]]
            assert len(cell["fit_inputs"]["X"]) == 24
    assert {x["membership_sha256"] for x in result["fit_manifest"]} == {result["membership_sha256"]}


def test_eval_label_negative_control(result):
    train, evaluation, embeddings = harness.make_fixture()
    evaluation["gold"] = "unseen_eval_only_label"
    changed = harness.run_example(train, evaluation, embeddings)
    for key in ("predictions", "fit_manifest", "preprocessing", "membership"):
        assert changed[key] == result[key]
    assert all(row["accuracy"] == 0 for row in changed["metrics"])
    assert changed["metrics"] != result["metrics"]


def test_prediction_variation_is_real(result):
    # Seeds reach a stochastic fitted head, not merely a report field.
    cells = result["predictions"]
    sequences = {tuple(x["prediction"] for x in cells if x["seed"] == seed
                       and x["config"] == "embedding_only") for seed in harness.SEEDS}
    assert len(sequences) > 1


def test_summary_reconciliation(result):
    lookup = {(r["seed"], r["config"]): r["accuracy"] for r in result["metrics"]}
    for summary in result["delta_summary"]:
        values = [lookup[s, summary["config"]] - lookup[s, "embedding_only"] for s in harness.SEEDS]
        assert summary["mean"] == pytest.approx(np.mean(values))
        assert summary["min"] == min(values) and summary["max"] == max(values)
        signs = [np.sign(v) for v in values if v]
        assert summary["sign_changes_nonzero_sorted_seed"] == sum(a != b for a, b in zip(signs, signs[1:]))
        assert summary["positive"] + summary["zero"] + summary["negative"] == 5
    for row in result["paired_deltas"]:
        assert row["delta_accuracy"] == lookup[row["seed"], row["config"]] - lookup[row["seed"], row["baseline"]]


@pytest.mark.parametrize("column", ["id", "group_id", "question"])
def test_overlap_rejected(column):
    train, evaluation, embeddings = harness.make_fixture()
    evaluation.loc[0, column] = train.loc[0, column]
    with pytest.raises(ValueError, match="overlap"):
        harness.run_example(train, evaluation, embeddings)


def test_json_artifact_and_network_guard(tmp_path, result):
    manifest = harness.write_artifacts(tmp_path, result)
    raw = (tmp_path / "stability.json").read_bytes()
    assert harness.hashlib.sha256(raw).hexdigest() == manifest["stability.json"]
    assert json.loads(raw, parse_constant=lambda x: pytest.fail(x)) == result
    with pytest.raises(ValueError):
        harness.canonical({"invalid": float("nan")})
    with pytest.raises(ValueError):
        harness.canonical({"invalid": float("inf")})
    with pytest.raises(RuntimeError, match="network disabled"):
        socket.create_connection(("example.invalid", 443))


def test_requires_locked_cells():
    with pytest.raises(ValueError, match="five unique"):
        harness.run_example(seeds=(11, 11, 23, 37, 53))
    with pytest.raises(ValueError, match="configuration"):
        harness.run_example(configs=harness.CONFIGS[:2])
