"""AP532 finite synthetic key-collision replay; never a production normalizer."""
from collections import Counter
from copy import deepcopy
import hashlib
import json
import re

import pandas as pd

from src.routers.cascade import majority_consensus

K = 3
MIN_VOTES = 2
SEED = 532  # provenance only: deterministic fixtures, no random sampling
PROVENANCE = "AP532 hand-authored synthetic finite strings v1; no model/val/test"


def fixture():
    cases = [
        ("negative", ["-1", "1", "2"], "-1", "lost minus sign"),
        ("fraction", ["1/2", "12", "3"], "1/2", "lost fraction slash"),
        ("solution-set", ["{1,2}", "{12}", "{3}"], "{1,2}", "lost set structure"),
        ("whitespace", [" 1/2 ", "1/2", "3"], "1/2", "harmless surrounding whitespace"),
        ("genuine-wrong", ["-2", " -2 ", "1"], "1", "genuine agreement can be wrong"),
    ]
    return [{"id": ident, "responses": responses, "reference": reference,
             "witness": witness, "k": K, "min_votes": MIN_VOTES,
             "data_kind": "synthetic", "review_status": "not_reviewed",
             "provenance": PROVENANCE}
            for ident, responses, reference, witness in cases]


def content_key(response):
    """Only trim surrounding whitespace; preserve every internal character.

    Deliberately incomplete equivalence: not a general mathematical normalizer.
    """
    if not isinstance(response, str) or not response.strip():
        raise ValueError("finite fixture requires nonempty string responses")
    return response.strip()


def lossy_key(response):
    """INTENTIONALLY UNSAFE negative control: erase signs and structure."""
    key = re.sub(r"[^0-9]", "", content_key(response))
    if not key:
        raise ValueError("negative control requires at least one digit")
    return key


def _opaque(key):
    # Reversible alphanumeric encoding prevents helper normalization from
    # introducing a second, uncontrolled transformation of the chosen key.
    return "key" + key.encode("utf-8").hex()


def run_example():
    cases = fixture()
    manifest = {"seed": SEED, "sampling": "none; deterministic hand-authored",
                "key_contract": "strip-only-v1 vs digits-only-unsafe-v1",
                "cases": deepcopy(cases)}
    digest = hashlib.sha256(json.dumps(manifest, sort_keys=True,
                                     ensure_ascii=False).encode()).hexdigest()
    rows, decisions, collisions = [], [], []
    for case in cases:
        for mode, normalizer in (("preserving", content_key), ("lossy", lossy_key)):
            keys = [normalizer(r) for r in case["responses"]]
            encoded = [_opaque(key) for key in keys]
            # No new majority/threshold implementation: same production helper.
            winner = majority_consensus(encoded, min_votes=case["min_votes"])
            decoded = dict(zip(encoded, keys)).get(winner)
            counts = Counter(keys)
            for index, (raw, key) in enumerate(zip(case["responses"], keys), 1):
                rows.append({"id": case["id"], "mode": mode, "vote_id": str(index),
                             "raw_response": raw, "content_key": content_key(raw),
                             "normalization_key": key, "helper_token": _opaque(key),
                             "reference": case["reference"], "k": K,
                             "min_votes": MIN_VOTES, "review_status": "not_reviewed",
                             "provenance": PROVENANCE})
            for key, count in counts.items():
                members = [content_key(raw) for raw, k in zip(case["responses"], keys) if k == key]
                if len(set(members)) > 1:
                    collisions.append({"id": case["id"], "mode": mode, "key": key,
                                       "votes_in_group": count, "distinct_content_keys": len(set(members)),
                                       "vote_ids": [str(i) for i, k in enumerate(keys, 1) if k == key],
                                       "members": members})
            winner_members = [content_key(raw) for raw, key in zip(case["responses"], keys)
                              if key == decoded]
            decisions.append({"id": case["id"], "mode": mode, "k": K,
                              "min_votes": MIN_VOTES, "max_votes": max(counts.values()),
                              "decision": "escalate" if winner is None else "accept",
                              "winning_key": decoded, "reference": case["reference"],
                              "distinct_contents_in_winner": len(set(winner_members)),
                              "genuine_agreement": winner is not None and len(set(winner_members)) == 1,
                              "collision_in_winner": len(set(winner_members)) > 1,
                              "reference_match": (winner_members[0] == content_key(case["reference"]))
                              if winner is not None and len(set(winner_members)) == 1 else None,
                              "review_status": "not_reviewed"})
    return {"data_kind": "synthetic", "review_status": "not_reviewed", "manifest": manifest,
            "fixture_sha256": digest, "votes": rows, "decisions": decisions,
            "collisions": collisions}


def tables(result):
    """Bounded 5-case tables; counts are votes per fixed batch, never accuracy."""
    decisions = pd.DataFrame(result["decisions"])
    paired = decisions.pivot(index="id", columns="mode", values=["max_votes", "decision"])
    paired.columns = [f"{field}_{mode}" for field, mode in paired.columns]
    paired["decision_changed"] = paired.decision_preserving != paired.decision_lossy
    return {"votes": pd.DataFrame(result["votes"]), "decisions": decisions,
            "collisions": pd.DataFrame(result["collisions"]), "paired": paired.reset_index()}


if __name__ == "__main__":
    print(json.dumps(run_example(), ensure_ascii=False, indent=2))
