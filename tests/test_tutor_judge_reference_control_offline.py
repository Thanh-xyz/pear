from copy import deepcopy

import pytest

from examples.tutor_judge_reference_control_offline import (
    build_reference_control, demo_packet, digest, summary_tables,
)
from eval.chain_eval import build_llm_judge_prompt
from eval.tutor_review_packet import build_tutor_review_packet, compute_packet_agreement


def test_exact_production_prompts_and_ledger():
    packet = demo_packet()
    result = build_reference_control(packet)
    assert len(result["conditions"]) == 4
    assert len({row["condition_id"] for row in result["conditions"]}) == 4
    for item, ledger in zip(packet["items"], result["ledger"]):
        rows = [r for r in result["conditions"] if r["pair_id"] == ledger["pair_id"]]
        hidden, shown = rows
        payload = item["payload"]
        for row in rows:
            for field in ("question", "response", "mode", "rubric", "rubric_version"):
                assert row[field] == payload[field]
            assert row["prompt_hash"] == digest(row["prompt"])
        assert hidden["common_hash"] == shown["common_hash"]
        assert hidden["prompt"] == build_llm_judge_prompt(
            payload["question"], payload["response"], mode=payload["mode"], gold_answer=None)
        assert shown["prompt"] == build_llm_judge_prompt(
            payload["question"], payload["response"], mode=payload["mode"],
            gold_answer=payload["gold_answer"])
        i = ledger["insertion_offset"]
        assert shown["prompt"] == hidden["prompt"][:i] + ledger["reference_block"] + hidden["prompt"][i:]
        assert ledger["prefix_hash"] == digest(hidden["prompt"][:i])
        assert ledger["suffix_hash"] == digest(hidden["prompt"][i:])
        assert ledger["reference_block_hash"] == digest(ledger["reference_block"])
    assert [len(t) for t in summary_tables(result)] == [4, 2]


def test_hidden_reference_no_leak_or_source_mutation():
    packet = demo_packet()
    # A sentinel not already in the question/response gives a meaningful leak test.
    samples = [dict(i["payload"], gold_answer="PRIVATE_REFERENCE_SENTINEL\nline2")
               for i in packet["items"]]
    packet = build_tutor_review_packet(samples, rubric_version="test-v1")
    before = deepcopy(packet)
    result = build_reference_control(packet)
    assert packet == before
    for row in result["conditions"]:
        if row["condition"] == "reference_hidden":
            assert "gold_answer" not in row
            assert "PRIVATE_REFERENCE_SENTINEL" not in row["prompt"]
        else:
            assert "PRIVATE_REFERENCE_SENTINEL\nline2" in row["prompt"]
    result["conditions"][0]["rubric"]["clarity"]["label_vi"] = "changed"
    assert packet == before
    assert result["conditions"][1]["rubric"] == before["items"][0]["payload"]["rubric"]


@pytest.mark.parametrize("side", ["human", "judge"])
def test_fixtures_rejected_from_real_agreement(side):
    packet = demo_packet()
    result = build_reference_control(packet)
    fixtures = result["fixture_responses"]
    assert all(r["reviewer_kind"] == "fixture" and r["review_status"] == "not_reviewed"
               for r in fixtures)
    # Use one rating per item, with correct payload identity, to test the gate
    # rather than rejection due to duplicate conditions or missing evidence hash.
    rows = []
    for item, fixture in zip(packet["items"], fixtures[::2]):
        rows.append(dict(fixture, payload_hash=item["payload_hash"]))
    other = [dict(r, reviewer_kind="judge" if side == "human" else "human",
                  review_status="reviewed") for r in rows]
    human, judge = (rows, other) if side == "human" else (other, rows)
    with pytest.raises(ValueError, match="reviewer_kind"):
        compute_packet_agreement(packet, human, judge, config="offline-fixture")
    assert result["real_agreement"] is None
    assert result["gold_anchoring"] is None
    assert result["usage"] is None and result["cost"] is None


@pytest.mark.parametrize("gold", ["", "   "])
def test_missing_reference_fails(gold):
    samples = [dict(i["payload"], gold_answer=gold) for i in demo_packet()["items"]]
    packet = build_tutor_review_packet(samples, rubric_version="test-v1")
    with pytest.raises(ValueError, match="nonblank"):
        build_reference_control(packet)


def test_tampered_packet_fails_and_empty_panel_fails():
    packet = demo_packet()
    packet["items"][0]["payload"]["response"] = "tampered"
    with pytest.raises(ValueError, match="hash"):
        build_reference_control(packet)
    with pytest.raises(ValueError, match="nonempty"):
        build_reference_control(build_tutor_review_packet([], rubric_version="test-v1"))


def test_deterministic_and_solution_not_redacted():
    first = build_reference_control(demo_packet())
    assert first == build_reference_control(demo_packet())
    assert "Cộng 2 với 3 được 5." in first["conditions"][0]["prompt"]
