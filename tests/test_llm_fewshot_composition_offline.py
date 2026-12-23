from copy import deepcopy
from hashlib import sha256
import json
import socket

import pytest

from examples import llm_fewshot_composition_offline as h
from src.routers import llm_router


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("live/default client forbidden")
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(llm_router, "_default_client_factory", forbidden)


def test_real_router_and_exact_six_prompt_ledger(monkeypatch):
    original = llm_router.build_difficulty_prompt
    calls = []
    def record(question, *, examples):
        calls.append(len(examples))
        return original(question, examples=examples)
    monkeypatch.setattr(llm_router, "build_difficulty_prompt", record)
    result = h.run_experiment()
    assert calls == [6] * 12
    assert len(result["ledger"]) == len(result["observations"]) == 12
    for call in result["ledger"]:
        examples = [h.EXAMPLES[i] for i in h.COMPOSITIONS[call["composition"]]]
        query = next(q for q in h.QUERIES if q["id"] == call["id"])
        assert call["prompt"] == original(query["question"], examples=examples)
        assert call["prompt"].count("Ví dụ: ") == call["example_count"] == 6
        assert call["prompt_sha256"] == sha256(call["prompt"].encode()).hexdigest()
        assert call["example_ids"] == [e["id"] for e in examples]
        assert call["response"]["text"] == h.SCHEDULE[call["composition"]][call["id"]]["text"]


def test_composition_positions_provenance_and_expected_audit():
    result = h.run_experiment()
    assert [r["position"] for r in result["manifest"]["replacements"]] == [4, 6]
    assert result["audits"]["balanced_222"]["status"] == "PASS"
    skew = result["audits"]["easy_heavy_411"]
    assert skew["difficulty_distribution"] == {"easy": 4, "medium": 1, "hard": 1}
    assert [f["code"] for f in skew["findings"]] == ["difficulty_distribution"]
    for group in ("train", "eval"):
        for entry in result["manifest"][group]:
            assert entry["split"] == ("train" if group == "train" else "eval")
            assert entry["source"] == "synthetic/AP528/v1"
            assert entry["review_status"] == "not_reviewed"
            raw = {k: v for k, v in entry.items() if k not in ("record_sha256", "question_sha256")}
            assert entry["record_sha256"] == h.digest(raw)


@pytest.mark.parametrize("field", ["id", "question", "group_id"])
def test_overlap_rejected(field):
    train = deepcopy(list(h.EXAMPLES))
    train[0][field] = h.QUERIES[0][field]
    with pytest.raises(ValueError, match=field):
        h.validate_panel(train, h.QUERIES)
    train = deepcopy(list(h.EXAMPLES))
    train[1][field] = train[0][field]
    with pytest.raises(ValueError, match=field):
        h.validate_panel(train, h.QUERIES)


def test_paired_decomposition_and_failures():
    result = h.run_experiment()
    assert h.comparison_summary(result)["changed"].tolist() == [2, 1, 2]
    assert h.comparison_summary(result)["denominator"].tolist() == [3, 6, 6]
    within = next(r for r in result["paired"] if r["id"].endswith("within"))
    assert within["difficulty_changed"] and not within["tier_changed"]
    for row in result["observations"]:
        assert row["fallback"] == (row["difficulty"] is None)
        assert all(row[k] is None for k in ("cost_usd", "latency_s", "input_tokens", "output_tokens", "thinking_tokens"))
        if row["fallback"]:
            assert row["tier"] == 2
        else:
            assert row["tier"] == llm_router.difficulty_to_tier(row["difficulty"])
        if row["id"].endswith("client"):
            assert row["error"] == "client_error" and not row["parse_error"]
    assert sum(r["parse_error"] for r in result["observations"]) == 2
    assert sum(r["error"] is not None for r in result["observations"]) == 2


def test_order_immutability_and_json():
    panel = deepcopy(list(h.QUERIES))
    before = deepcopy((h.EXAMPLES, h.QUERIES, h.SCHEDULE, panel))
    result = h.run_experiment(panel=panel)
    reverse = h.run_experiment(panel=list(reversed(panel)))
    assert result["observations"] != reverse["observations"]
    for key in ("observations", "ledger", "paired"):
        sort = lambda rows: sorted(rows, key=lambda r: (r.get("composition", ""), r["id"]))
        assert sort(result[key]) == sort(reverse[key])
    assert (h.EXAMPLES, h.QUERIES, h.SCHEDULE, panel) == before
    assert json.loads(json.dumps(result, allow_nan=False)) == result
    result["ledger"][0]["response"]["text"] = "changed copy"
    fresh = h.run_experiment()
    assert fresh["ledger"][0]["response"]["text"] != "changed copy"
    assert fresh["fixture_sha256"] == reverse["fixture_sha256"]


def test_prompt_tampering_and_unregistered_inputs():
    with pytest.raises(ValueError):
        h.ScheduledClient("unknown")
    client = h.ScheduledClient("balanced_222")
    with pytest.raises(ValueError, match="locked"):
        client.generate(llm_router.build_difficulty_prompt(h.QUERIES[0]["question"], examples=h.EXAMPLES[:5]))
    with pytest.raises(ValueError):
        h.run_experiment(panel=[])
