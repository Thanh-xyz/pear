"""Prior-only sensitivity on a frozen synthetic semantic-cache lookup batch."""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import math
from numbers import Real

import pandas as pd

from eval.cache_eval import evaluate_cache_thresholds
from examples.cache_distractor_offline import THETA, compatible_pairs
from src.cache import SemanticCache, normalize_math_text


def fixture_pairs():
    """Two paraphrases, two adversarials; all four outcome kinds represented."""
    pairs = deepcopy(compatible_pairs())
    # Same-number adversarial demonstrates that the guard is not a proof.
    pairs[2]["query_question"] = "Nhân 1 với 2"
    return pairs


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                             allow_nan=False).encode()).hexdigest()


def corpus_for(pairs):
    """Evaluator's first-seen normalized-base insertion order, kept verbatim."""
    corpus, seen = [], set()
    for pair in pairs:
        key = normalize_math_text(pair["base_question"])
        if key not in seen:
            seen.add(key)
            corpus.append({k: pair[k] for k in
                           ("base_question", "base_embedding", "base_answer", "tier")})
    return corpus


def project_prevalence(prevalence, rates):
    """Expected hit mass per request, not legacy precision or a count."""
    if (isinstance(prevalence, bool) or not isinstance(prevalence, Real)
            or not math.isfinite(prevalence) or not 0 <= prevalence <= 1):
        raise ValueError("prevalence must be finite and within [0, 1]")
    c, w, f = (rates[k] for k in ("correct_given_paraphrase",
                                 "wrong_given_paraphrase", "false_given_adversarial"))
    if any(isinstance(v, bool) or not isinstance(v, Real)
           or not math.isfinite(v) or not 0 <= v <= 1 for v in (c, w, f)):
        raise ValueError("conditional rates must be finite within [0, 1]")
    if c + w > 1:
        raise ValueError("paraphrase hit probabilities sum to more than one")
    p = float(prevalence)
    correct, wrong, false = p * c, p * w, (1 - p) * f
    hits = correct + wrong + false
    return {"paraphrase_weight": p, "adversarial_weight": 1 - p,
            "expected_correct_entry_hits_per_request": correct,
            "expected_wrong_entry_hits_per_request": wrong,
            "expected_adversarial_false_hits_per_request": false,
            "expected_hits_per_request": hits,
            "correct_entry_precision": correct / hits if hits else None}


def run_example():
    pairs = fixture_pairs()
    corpus = corpus_for(pairs)
    corpus_hash = fingerprint(corpus)
    reference = evaluate_cache_thresholds(
        pairs, thresholds=(THETA,), require_same_numbers_options=(True,))[0]
    cache = SemanticCache(threshold=THETA, require_same_numbers=True)
    for entry in corpus:
        cache.put(entry["base_question"], entry["base_answer"], entry["tier"],
                  embedding=entry["base_embedding"])
    observations = []
    for pair in pairs:
        hit = cache.get(pair["query_question"], embedding=pair["query_embedding"])
        returned = hit.entry.normalized if hit.entry else None
        outcome = ("miss" if not hit.hit else "false_hit" if not pair["is_paraphrase"]
                   else "correct_entry" if returned == normalize_math_text(pair["base_question"])
                   else "wrong_entry")
        observations.append({"query": pair["query_question"],
                             "is_paraphrase": pair["is_paraphrase"],
                             "returned": returned, "outcome": outcome})
    for outcome, field in (("miss", "misses"), ("false_hit", "false_hits"),
                           ("correct_entry", "correct_entry_hits"),
                           ("wrong_entry", "wrong_entry_hits")):
        assert sum(o["outcome"] == outcome for o in observations) == reference[field]
    rates = {"correct_given_paraphrase": reference["correct_entry_hits"] / reference["n_paraphrase"],
             "wrong_given_paraphrase": reference["wrong_entry_hits"] / reference["n_paraphrase"],
             "false_given_adversarial": reference["false_hits"] / reference["n_adversarial"]}
    native = reference["n_paraphrase"] / reference["total_queries"]
    rows = [dict(project_prevalence(p, rates), theta=THETA, corpus_sha256=corpus_hash,
                 conditional_rates=dict(rates)) for p in (0, .1, .25, .5, .75, .9, 1)]
    assert math.isclose(project_prevalence(native, rates)["correct_entry_precision"],
                        reference["correct_hit_precision"])
    # Count integer replicas of the already-frozen lookup outcomes. No lookup,
    # corpus rebuild or query reordering occurs during this prior-only check.
    replicas = []
    for para_copies, adv_copies in ((1, 3), (3, 1), (2, 3)):
        expanded = [o for o in observations for _ in
                    range(para_copies if o["is_paraphrase"] else adv_copies)]
        p = sum(o["is_paraphrase"] for o in expanded) / len(expanded)
        hits = sum(o["outcome"] != "miss" for o in expanded)
        correct = sum(o["outcome"] == "correct_entry" for o in expanded)
        precision = correct / hits if hits else None
        assert math.isclose(precision, project_prevalence(p, rates)["correct_entry_precision"])
        replicas.append({"paraphrase_copies": para_copies, "adversarial_copies": adv_copies,
                         "requests": len(expanded), "hits": hits, "correct": correct,
                         "prevalence": p, "counted_precision": precision})
    assert fingerprint(corpus_for(pairs)) == corpus_hash
    return {"task_id": "AP297", "synthetic": True, "theta": THETA,
            "require_same_numbers": True, "corpus": corpus, "corpus_sha256": corpus_hash,
            "fixture_sha256": fingerprint(pairs), "lookup_sha256": fingerprint(observations),
            "observations": observations, "conditional_rates": rates,
            "native_prevalence": native,
            "native_correct_hit_precision": reference["correct_hit_precision"],
            "evaluation_protocol": reference["evaluation_protocol"],
            "rows": rows, "replication_checks": replicas}


def main():
    report = run_example()
    print(pd.DataFrame(report["rows"]).drop(columns=["conditional_rates"]).to_string(index=False))
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
