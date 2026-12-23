from copy import deepcopy
from hashlib import sha256
import json

import pytest

from examples import llm_fewshot_label_permutation_offline as h


def test_payload_only_labels_and_source_not_mutated():
    source = deepcopy(h.FEW_SHOT_EXAMPLES)
    conditions = h.make_conditions()
    base = conditions["baseline"]
    assert conditions["identity"] == base
    assert sum(r["changed"] for r in h.validate_control(base, conditions["permuted"])) == 6
    for q in h.QUERIES:
        before = h.build_difficulty_prompt(q["question"], examples=base)
        after = h.build_difficulty_prompt(q["question"], examples=conditions["permuted"])
        # Compare actual serialized prompt blocks, not just source dictionaries.
        a, b = before.split("\n\n"), after.split("\n\n")
        assert len(a) == len(b) == 8
        assert a[0] == b[0] and a[-1] == b[-1]
        for old, new in zip(a[1:-1], b[1:-1], strict=True):
            old_question, old_json = old.rsplit("\n", 1)
            new_question, new_json = new.rsplit("\n", 1)
            assert old_question == new_question
            x, y = json.loads(old_json), json.loads(new_json)
            x.pop("difficulty")
            y.pop("difficulty")
            assert x == y
    h.run_experiment()
    assert h.FEW_SHOT_EXAMPLES == source


@pytest.mark.parametrize("mutation", ["question", "reason", "id", "order", "count", "histogram", "bool"])
def test_reject_confounded_controls(mutation):
    base = h.make_conditions()["baseline"]
    other = deepcopy(base)
    if mutation in ("question", "reason", "id"):
        other[0][mutation] += " changed"
    elif mutation == "order":
        other.reverse()
    elif mutation == "count":
        other.pop()
    else:
        other[0]["difficulty"] = True if mutation == "bool" else 2
    with pytest.raises(ValueError):
        h.validate_control(base, other)


def test_identity_tape_and_separate_change_flags():
    result = h.run_experiment()
    assert len(result["ledger"]) == len(result["observations"]) == 15
    assert len(result["paired"]) == 10
    identity = [p for p in result["paired"] if p["condition"] == "identity"]
    assert all(not p["tier_changed"] and not p["fallback_changed"] for p in identity)
    assert all(p["difficulty_changed"] is False for p in identity if p["difficulty_comparable"])
    for query in h.QUERIES:
        a, b = [next(c for c in result["ledger"]
                     if c["id"] == query["id"] and c["condition"] == arm)
                for arm in ("baseline", "identity")]
        assert a["prompt"] == b["prompt"] and a["response"] == b["response"]
    permuted = {p["id"]: p for p in result["paired"] if p["condition"] == "permuted"}
    within = permuted["AP540-probe-within-tier"]
    assert within["difficulty_changed"] and not within["tier_changed"]
    assert permuted["AP540-probe-cross-tier"]["tier_changed"]
    parse = permuted["AP540-probe-parse"]
    assert parse["difficulty_changed"] is None and parse["fallback_changed"]
    assert not parse["tier_changed"]  # Parse fallback and valid difficulty 5 both route to Pro.
    for call in result["ledger"]:
        assert call["prompt_sha256"] == sha256(call["prompt"].encode()).hexdigest()
        assert call["response"]["text"] == h.SCHEDULE[call["condition"]][call["id"]]["text"]
    for row in result["observations"]:
        assert all(row[k] is None for k in ("input_tokens", "output_tokens", "thinking_tokens",
                                            "cost_usd", "latency_s"))
    assert result["synthetic_only"] and "cannot establish" in result["scope"]
    json.dumps(result, allow_nan=False)
    assert h.paired_table(result).shape[0] == 10


def test_id_pairing_reordered_panel_and_determinism():
    normal = h.run_experiment()
    reversed_result = h.run_experiment(panel=tuple(reversed(h.QUERIES)))
    key = lambda p: (p["condition"], p["id"])
    assert sorted(normal["paired"], key=key) == sorted(reversed_result["paired"], key=key)
    assert normal == h.run_experiment()
    with pytest.raises(ValueError):
        h.run_experiment(panel=h.QUERIES[:-1] + (h.QUERIES[0],))


def test_fixture_fails_closed_and_returns_independent_responses():
    examples = h.make_conditions()["baseline"]
    client = h.ScheduledClient("baseline", examples)
    with pytest.raises(ValueError):
        client.generate("unregistered prompt")
    prompt = h.build_difficulty_prompt(h.QUERIES[0]["question"], examples=examples)
    first = client.generate(prompt)
    first["text"] = "mutated"
    assert client.generate(prompt)["text"] != "mutated"
    assert client.ledger[0]["response"]["text"] != "mutated"
