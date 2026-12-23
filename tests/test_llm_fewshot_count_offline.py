"""Offline count-only ablation contracts; network/default clients fail closed."""
from copy import deepcopy
from hashlib import sha256
import json
import socket

import pytest

from examples import llm_fewshot_count_offline as harness
from src.routers import llm_router


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network/default client forbidden")
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(llm_router, "_default_client_factory", forbidden)


def test_real_router_prompt_and_exact_request_budget(monkeypatch):
    original = llm_router.build_difficulty_prompt
    calls = []
    def record(question, *, examples):
        calls.append((question, len(examples)))
        return original(question, examples=examples)
    monkeypatch.setattr(llm_router, "build_difficulty_prompt", record)
    result = harness.run_experiment()
    assert len(calls) == len(result["ledger"]) == len(result["observations"]) == 12
    assert [count for _, count in calls] == [n for n in harness.COUNTS for _ in harness.QUERIES]
    for entry in result["ledger"]:
        prefix, query = entry["prompt"].rsplit("Đề bài cần đánh giá:\n", 1)
        assert prefix.count("Ví dụ: ") == entry["count"]
        rendered_questions = [line.removeprefix("Ví dụ: ") for line in prefix.splitlines()
                              if line.startswith("Ví dụ: ")]
        assert rendered_questions == [e["question"] for e in harness.EXAMPLES[:entry["count"]]]
        assert query == next(q["question"] for q in harness.QUERIES if q["id"] == entry["id"])
        assert entry["prompt_sha256"] == sha256(entry["prompt"].encode()).hexdigest()
        assert entry["response"]["text"] == harness.SCHEDULE[entry["count"]][entry["id"]]
    assert all(s["n_calls"] == s["recorded_requests"] == s["expected_requests"] == 3
               for s in result["summaries"])


def test_nested_train_only_manifest():
    manifest = harness.run_experiment()["manifest"]
    train, evaluation = manifest["train"], manifest["eval"]
    assert all(e["split"] == "train" and e["source"] == "synthetic" for e in train)
    assert all(q["split"] == "eval" and q["source"] == "synthetic" for q in evaluation)
    for field in ("id", "question_sha256"):
        assert not {e[field] for e in train} & {q[field] for q in evaluation}
        assert len({e[field] for e in train + evaluation}) == 9
    for entry, source in zip(train + evaluation, list(harness.EXAMPLES) + list(harness.QUERIES), strict=True):
        assert entry == harness.manifest_entry(source)
    for config, count in zip(manifest["configs"], (0, 2, 4, 6), strict=True):
        assert config["example_ids"] == [e["id"] for e in train[:count]]
        assert config["eval_ids"] == [q["id"] for q in evaluation]
    assert [e["difficulty"] for e in harness.EXAMPLES] == [1, 2, 3, 3, 4, 5]


def test_reproducible_immutable_and_json_round_trip():
    assert harness.digest(harness.EXAMPLES) == "e32ccb88256cf476eff21f8ffff65a82e0294132b55782e9f018b1218962fe79"
    assert harness.digest(harness.QUERIES) == "cb1cfc36407449780b7e87eb7fc2f7cc96578c8913fc468b3073114251fceb2f"
    assert harness.digest(harness.SCHEDULE) == "b19f4ce4c6e182f4687b8f4f3adf27184eb8f91f4f12e3fca9567e1a6e33a111"
    before = deepcopy((harness.EXAMPLES, harness.QUERIES, harness.SCHEDULE))
    result = harness.run_experiment()
    assert harness.run_experiment() == result
    assert (harness.EXAMPLES, harness.QUERIES, harness.SCHEDULE) == before
    assert json.loads(json.dumps(result, allow_nan=False)) == result
    assert harness.observation_table(result).to_dict("records") == result["observations"]
    result["ledger"][0]["response"]["text"] = "mutated output"
    assert (harness.EXAMPLES, harness.QUERIES, harness.SCHEDULE) == before


def test_difficulty_tiers_parse_and_missing_overhead():
    result = harness.run_experiment()
    for row in result["observations"]:
        expected = json.loads(harness.SCHEDULE[row["count"]][row["id"]])["difficulty"]
        assert row["difficulty"] == expected
        assert row["tier"] == llm_router.difficulty_to_tier(expected)
        assert row["parse_error"] is False and row["error"] is None
        for field in ("cost_usd", "input_tokens", "output_tokens", "thinking_tokens"):
            assert row[field] is None
        assert row["latency_s"] == (None if row["id"] == "count-eval-green" else (row["count"] + 1) / 1000)
    for summary in result["summaries"]:
        assert summary["total_router_cost_usd"] is None
        assert summary["unknown_cost_calls"] == 3
        assert summary["n_parse_errors"] == 0
    lengths = [next(r["prompt_bytes"] for r in result["observations"] if r["count"] == n)
               for n in harness.COUNTS]
    assert lengths == sorted(set(lengths))


def test_unregistered_count_rejected():
    with pytest.raises(ValueError):
        harness.ScheduledClient(3)
