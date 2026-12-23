"""Network-blocked paired decision/telemetry contract tests."""
from copy import deepcopy
import json
import socket

import pytest

from examples import llm_judge_backend_disagreement_offline as demo
import src.routers.llm_router as runtime


@pytest.fixture(autouse=True)
def prohibit_live(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("network/default client forbidden")
    monkeypatch.setattr(socket.socket, "connect", fail)
    monkeypatch.setattr(socket, "create_connection", fail)
    monkeypatch.setattr(runtime, "_default_client_factory", fail)


def test_paired_fixture_and_denominators():
    result = demo.run_experiment()
    rows = {r["id"]: r for r in result["paired"]}
    c = result["comparison"]
    assert c["all_pairs_denominator"] == 6
    assert c["valid_pairs_denominator"] == 4
    assert c["excluded_invalid_pairs"] == 2
    assert c["difficulty_agreements_valid"] == 2
    assert c["difficulty_agreement_rate_valid"] == 0.5
    assert c["tier_disagreements_all"] == c["tier_disagreements_valid"] == 1
    assert c["tier_disagreement_rate_all"] == 1 / 6
    assert c["tier_disagreement_rate_valid"] == 1 / 4
    assert c["both_fallback_pairs"] == 1
    for key, n in (("tier_matrix_all", 6), ("tier_matrix_valid", 4),
                   ("difficulty_matrix_valid", 4)):
        assert c[key]["denominator"] == sum(map(sum, c[key]["counts"])) == n
    assert rows["same-tier"]["left"]["difficulty"] != rows["same-tier"]["right"]["difficulty"]
    assert rows["same-tier"]["left"]["tier"] == rows["same-tier"]["right"]["tier"] == 0
    assert rows["different-tier"]["left"]["tier"] == 0
    assert rows["different-tier"]["right"]["tier"] == 1
    assert rows["one-parse"]["left"]["parse_error"] is True
    assert rows["one-parse"]["right"]["parse_error"] is False
    assert rows["one-parse"]["left"]["tier"] == rows["one-parse"]["right"]["tier"] == 2
    assert rows["both-parse"]["left"]["difficulty"] is None
    assert rows["both-parse"]["right"]["difficulty"] is None


def test_exactly_one_request_same_prompts_independent_telemetry():
    r = demo.run_experiment()
    ids = sorted(q["id"] for q in demo.QUERIES)
    for backend in ("local", "flash"):
        ledger = r["ledger_by_backend"][backend]
        assert [c["id"] for c in ledger] == ids
        overhead = r["overhead_by_backend"][backend]
        assert overhead["n_calls"] == 6
        assert overhead["total_router_cost_usd"] is None
        assert overhead["unknown_cost_calls"] == 1
        assert overhead["n_parse_errors"] == (2 if backend == "local" else 1)
        for call in ledger:
            assert call["response_sha256"] == demo.digest(demo.RESPONSES[backend][call["id"]])
    for row in r["paired"]:
        assert row["left"]["prompt_sha256"] == row["right"]["prompt_sha256"]
        for side, backend in (("left", "local"), ("right", "flash")):
            expected = demo.RESPONSES[backend][row["id"]]
            for field in ("cost_usd", "latency_s", "input_tokens", "output_tokens", "thinking_tokens"):
                assert row[side][field] == expected[field]
    assert r["overhead_by_backend"]["local"]["known_router_cost_usd"] == pytest.approx(.015)
    assert r["overhead_by_backend"]["flash"]["known_router_cost_usd"] == pytest.approx(.045)
    assert r["paired"][0]["left"] is not r["paired"][0]["right"]
    r["paired"][0]["left"]["difficulty"] = 99
    assert demo.run_experiment()["paired"][0]["left"]["difficulty"] == 3


def test_order_and_display_name_invariance():
    baseline = demo.run_experiment()
    ids = [q["id"] for q in demo.QUERIES]
    assert demo.run_experiment(query_order=ids[::-1]) == baseline
    assert demo.run_experiment(query_order=ids[2:] + ids[:2]) == baseline
    renamed = demo.run_experiment(backend_names=("flash", "local"))
    assert renamed["comparison"] == baseline["comparison"]
    assert renamed["paired"] == baseline["paired"]
    swapped = [{"id": r["id"], "left": r["right"], "right": r["left"]}
               for r in baseline["paired"]]
    summary = demo.summarize_pairs(swapped)
    for key, value in baseline["comparison"].items():
        if "matrix" not in key:
            assert summary[key] == value
        else:
            assert summary[key]["counts"] == [list(col) for col in zip(*value["counts"])]


def test_manifest_hashes_serialization_and_no_mutation():
    before = deepcopy(demo.RESPONSES)
    result = demo.run_experiment()
    m = result["manifest"]
    assert m["questions_sha256"] == demo.digest(demo.QUERIES)
    assert m["few_shot_sha256"] == demo.digest(demo.EXAMPLES)
    assert m["response_schedule_sha256"] == demo.digest(demo.RESPONSES)
    assert demo.RESPONSES == before
    assert json.loads(json.dumps(result, allow_nan=False)) == result
    assert demo.summarize_pairs([])["difficulty_agreement_rate_valid"] is None


@pytest.mark.parametrize("order", [[], ["agree"] * 6, ["missing"] * 6])
def test_reject_bad_id_scope(order):
    with pytest.raises(ValueError):
        demo.run_experiment(query_order=order)
