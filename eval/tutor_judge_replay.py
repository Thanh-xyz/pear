"""Fixed-response offline plumbing, not a Tutor quality evaluation or live client.

Only the concrete fixture client is accepted: arbitrary generate callbacks (which
could perform inference) are deliberately outside this replay adapter's contract.
"""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
import re

from eval.chain_eval import build_llm_judge_prompt, parse_llm_judge_response
from eval.tutor_review_packet import validate_tutor_review_packet

Identity = tuple[str, str, str, str]


@dataclass(frozen=True)
class FixtureResponse:
    text: str = ""
    error: str | None = None


def replay_identity(item: dict) -> Identity:
    """Use explicit evidence identity, never a list index or just sample ID."""
    payload = item["payload"]
    return (payload["config"], payload["id"], payload["mode"], item["payload_hash"])


class FixtureJudgeClient:
    """An immutable-by-copy fixed schedule; no network, environment or API client.

    Exception values simulate transport failure. Missing entries are item errors,
    not zero scores. Calls include evidence identity and the actual rubric prompt.
    """

    def __init__(self, responses: Mapping[Identity, FixtureResponse | Exception]):
        if not isinstance(responses, Mapping):
            raise TypeError("Schedule responses must be a Mapping")
        snapshot = dict(responses)
        for identity in snapshot:
            if (not isinstance(identity, tuple) or len(identity) != 4
                    or any(not isinstance(part, str) or not part.strip()
                           for part in identity[:2])
                    or not isinstance(identity[2], str)
                    or identity[2] not in ("full", "hint")
                    or not isinstance(identity[3], str)
                    or re.fullmatch(r"[0-9a-f]{64}", identity[3]) is None):
                raise ValueError("Schedule keys require Identity(config, id, mode, payload_hash)")
        # Validate every payload before copying or publishing the schedule. Do not
        # coerce values or inspect their truthiness (including empty error text).
        for value in snapshot.values():
            if type(value) is FixtureResponse:
                if not isinstance(value.text, str):
                    raise ValueError("FixtureResponse.text must be str")
                if value.error is not None and not isinstance(value.error, str):
                    raise ValueError("FixtureResponse.error must be str or None")
            elif not isinstance(value, Exception):
                raise ValueError("Schedule requires FixtureResponse or Exception values")
        self._responses = deepcopy(snapshot)
        self.calls: list[dict] = []

    def generate(self, identity: Identity, prompt: str) -> FixtureResponse:
        self.calls.append({"identity": identity, "prompt": prompt})
        response = self._responses[identity]
        if isinstance(response, Exception):
            raise response
        return response


def replay_tutor_judge(packet: dict, *, client: FixtureJudgeClient,
                       reference: dict | None = None) -> dict:
    """Validate the ENTIRE evidence packet before any fixture call.

    Success means parser/transport success only. Scores remain fixture-only and
    cannot enter either real side of compute_packet_agreement. No retries, live
    fallback, usage estimate, or automatic review of the evidence packet.
    """
    if type(client) is not FixtureJudgeClient:
        raise TypeError("An explicit concrete FixtureJudgeClient is required")
    snapshot = deepcopy(packet)
    validate_tutor_review_packet(snapshot, reference=reference)
    records = []
    for item in snapshot["items"]:
        payload = item["payload"]
        record = {field: payload[field] for field in ("config", "id", "mode")}
        record.update(payload_hash=item["payload_hash"], packet_hash=snapshot["packet_hash"],
                      rubric_version=payload["rubric_version"], reviewer_kind="fixture",
                      reviewer="fixed-offline-replay", review_status="not_reviewed",
                      status="error", error=None, scores=None, rationale=None)
        prompt = build_llm_judge_prompt(payload["question"], payload["response"],
                                       mode=payload["mode"], gold_answer=payload["gold_answer"])
        try:
            response = client.generate(replay_identity(item), prompt)
        except Exception:
            # Do not copy arbitrary exception/error bodies into reports.
            record["error"] = "client_exception"
        else:
            if response.error is not None:
                record["error"] = "response_error"
            else:
                try:
                    parsed = parse_llm_judge_response(response.text)
                except ValueError:
                    record["error"] = "invalid_rubric_response"
                else:
                    record.update(status="success", scores=parsed["scores"],
                                  rationale=parsed["rationale"])
        records.append(record)
    success = sum(record["status"] == "success" for record in records)
    return {"schema": "tutor-judge-fixture-replay-v1", "packet_hash": snapshot["packet_hash"],
            "reviewer_kind": "fixture", "total": len(records), "success": success,
            "error": len(records) - success, "usage": None, "cost": None,
            "records": records}
