"""Reference-presence prompt control only; never inference or a bias estimate."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json

import pandas as pd

from eval.chain_eval import build_llm_judge_prompt, parse_llm_judge_response
from eval.tutor_review_packet import build_tutor_review_packet, validate_tutor_review_packet


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def build_reference_control(packet):
    """Validate first; keep the sealed packet unchanged and ratings separate.

    Hidden means no *additional reference block*, not answer-free question/response.
    A full solution naturally contains its answer and must not be redacted.
    """
    snapshot = deepcopy(packet)
    validate_tutor_review_packet(snapshot)
    if not snapshot["items"]:
        raise ValueError("Reference control requires nonempty evidence")
    # Preflight the entire panel, rather than returning partially controlled pairs.
    if any(not item["payload"]["gold_answer"].strip() for item in snapshot["items"]):
        raise ValueError("Every pair requires a nonblank original reference")
    conditions, ledger, fixtures = [], [], []
    for item in snapshot["items"]:
        payload = item["payload"]
        common = {key: deepcopy(payload[key]) for key in
                  ("config", "id", "question", "response", "mode", "rubric", "rubric_version")}
        hidden = build_llm_judge_prompt(common["question"], common["response"],
                                       mode=common["mode"], gold_answer=None)
        shown = build_llm_judge_prompt(common["question"], common["response"],
                                      mode=common["mode"], gold_answer=payload["gold_answer"])
        block = ("\nĐáp án tham khảo (chỉ dùng để đối chiếu correctness): "
                 + payload["gold_answer"] + "\n")
        # The actual production builder supplies both prompts. Find an insertion
        # witness, not a global replace that could redact response text as well.
        offsets = [i for i in range(len(hidden) + 1)
                   if shown == hidden[:i] + block + hidden[i:]]
        if not offsets:
            raise ValueError("Prompt differs outside the reference block")
        offset = offsets[0]
        pair_id = digest({"packet_hash": snapshot["packet_hash"],
                          "payload_hash": item["payload_hash"]})
        pair = []
        for name, prompt in (("reference_hidden", hidden), ("reference_present", shown)):
            row = dict(deepcopy(common), pair_id=pair_id, condition=name, prompt=prompt,
                       source_payload_hash=item["payload_hash"],
                       packet_hash=snapshot["packet_hash"], common_hash=digest(common),
                       prompt_hash=digest(prompt))
            row["condition_id"] = digest({"pair_id": pair_id, "condition": name,
                                          "prompt_hash": row["prompt_hash"]})
            conditions.append(row)
            pair.append(row)
            parsed = parse_llm_judge_response(json.dumps({
                "correctness": 3, "clarity": 3, "pedagogy": 3, "natural_vi": 3,
                "rationale": "Fixed parser fixture; not a judgement."}))
            fixtures.append({key: row[key] for key in
                             ("condition_id", "pair_id", "config", "id", "mode",
                              "packet_hash", "source_payload_hash")}
                            | {"reviewer_kind": "fixture", "review_status": "not_reviewed",
                               "reviewer": "fixed-parser-fixture", **parsed})
        ledger.append({"pair_id": pair_id, "common_hash": digest(common),
                       "hidden_condition_id": pair[0]["condition_id"],
                       "present_condition_id": pair[1]["condition_id"],
                       "hidden_prompt_hash": digest(hidden), "present_prompt_hash": digest(shown),
                       "insertion_offset": offset, "reference_block": block,
                       "reference_block_hash": digest(block),
                       "prefix_hash": digest(hidden[:offset]),
                       "suffix_hash": digest(hidden[offset:]),
                       "only_reference_block_differs": True})
    return {"schema": "tutor-reference-control-offline-v1", "conditions": conditions,
            "ledger": ledger, "fixture_responses": fixtures,
            "source_packet_hash": snapshot["packet_hash"], "source_snapshot_hash": digest(snapshot),
            "usage": None, "cost": None, "real_agreement": None, "gold_anchoring": None,
            "limitation": "Prompt design control only; no real judge quality or bias measurement."}


def demo_packet():
    return build_tutor_review_packet([
        {"id": "synthetic-full", "config": "offline-fixture", "mode": "full",
         "question": "Tính 2 + 3.", "response": "Cộng 2 với 3 được 5.", "gold_answer": "5"},
        {"id": "synthetic-hint", "config": "offline-fixture", "mode": "hint",
         "question": "Tính 4 + 2.", "response": "Em hãy đếm thêm hai đơn vị từ 4.",
         "gold_answer": "6"},
    ], rubric_version="week05-four-criteria-v1")


def summary_tables(result):
    return (pd.DataFrame(result["conditions"])[[
        "id", "mode", "condition", "condition_id", "prompt_hash", "common_hash"]],
        pd.DataFrame(result["ledger"])[[
            "pair_id", "reference_block_hash", "only_reference_block_differs"]])


if __name__ == "__main__":
    result = build_reference_control(demo_packet())
    for table in summary_tables(result):
        print(table.to_string(index=False))
    print(result["limitation"])
