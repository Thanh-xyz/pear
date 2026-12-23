"""Verify real saved notebook outputs numerically against the unchanged AP343 harness."""
import hashlib
import json
from pathlib import Path

from examples.self_consistency_vote_missingness_offline import run_example
from src.routers.cascade import _answer


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/self_consistency_vote_missingness_offline.ipynb"


def saved_output():
    notebook = json.loads(NOTEBOOK.read_text())
    code = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
    assert all(cell["execution_count"] is not None for cell in code)
    assert [cell["execution_count"] for cell in code] == list(range(1, len(code) + 1))
    outputs = [item for cell in code for item in cell["outputs"]]
    assert not any(item["output_type"] == "error" for item in outputs)
    assert any("image/png" in item.get("data", {}) for item in outputs)
    assert sum("text/html" in item.get("data", {}) for item in outputs) >= 3
    snapshots = [item["data"]["application/json"] for item in outputs
                 if "application/json" in item.get("data", {})]
    assert len(snapshots) == 1
    return snapshots[0]


def test_saved_results_match_harness_and_provenance():
    saved = saved_output()
    fresh = run_example()
    assert saved["tiers"] == fresh["rows"]
    assert saved["selection"] == fresh["selection"]
    assert saved["provenance"]["fixture_sha256"] == fresh["fixture_sha256"]
    assert saved["provenance"]["data_kind"] == "synthetic"
    assert saved["provenance"]["seed"] is None
    for path, digest in saved["provenance"]["source_sha256"].items():
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest
    assert saved["runs"] == [
        {"id": run["id"], **{key: run["result"][key]
                             for key in ("final_tier", "calls_count", "answer")}}
        for run in fresh["runs"]
    ]


def test_saved_per_call_values_and_selective_missingness():
    saved = saved_output()
    fresh = run_example()
    calls = saved["calls"]
    assert len(calls) == sum(run["result"]["calls_count"] for run in fresh["runs"])
    for run in fresh["runs"]:
        observed = [row for row in calls if row["id"] == run["id"]]
        assert len(observed) == len(run["result"]["trace"])
        tier_positions = {}
        for row, step in zip(observed, run["result"]["trace"]):
            tier = step["tier"]
            tier_positions[tier] = tier_positions.get(tier, 0) + 1
            assert row["tier"] == tier
            assert row["call_in_tier"] == tier_positions[tier]
            assert row["observed_text"] == step["response"]
            assert row["extracted_answer"] == _answer(step["response"])
            assert row["missing"] is (_answer(step["response"]) is None)
            assert row["review_status"] == "not_reviewed"
            controlled = run["id"] in ("drop_wrong", "drop_correct") and tier == "local"
            latent = fresh["fixture"]["latent_votes"][row["call_in_tier"] - 1] if controlled else None
            assert row["latent_answer_synthetic"] == latent
            assert row["latent_correct_synthetic"] is (None if latent is None else latent == "42")
    local = {row["id"]: row for row in saved["tiers"] if row["tier"] == "local"}
    a, b = (local[name] for name in ("drop_wrong", "drop_correct"))
    assert a["observed_calls"] == b["observed_calls"] == 3
    assert a["missing_votes"] == b["missing_votes"] == 1
    assert a["extractable_votes"] == b["extractable_votes"] == 2
    assert [a["accepted"], b["accepted"]] == [True, False]
    assert [a["observed_vote_accuracy"], b["observed_vote_accuracy"]] == [1, .5]
    pair = {run["id"]: run for run in saved["runs"]}
    assert [pair[name]["calls_count"] for name in ("drop_wrong", "drop_correct")] == [3, 6]
    assert [pair[name]["final_tier"] for name in ("drop_wrong", "drop_correct")] == ["local", "flash"]
