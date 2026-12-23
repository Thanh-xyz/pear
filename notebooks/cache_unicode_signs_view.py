"""AP475 deterministic presentation harness; numeric rules come from src.cache."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import unicodedata

import numpy as np
import pandas as pd

from src.cache import SemanticCache, extract_number_signature


# name, stored question, query, expected guarded path, expected mismatch
CASES = [
    ("positive_exact", "Tính 2 + 3", "Tính 2 + 3", "exact", False),
    ("ascii_exact", "Tính -2 + 3", "Tính -2 + 3", "exact", False),
    ("unicode_exact", "Tính −2 + 3", "Tính −2 + 3", "exact", False),
    ("positive_paraphrase", "Tính 2 + 3", "Hãy tính 2 + 3", "semantic", False),
    ("ascii_paraphrase", "Tính -2 + 3", "Hãy tính -2 + 3", "semantic", False),
    ("unicode_paraphrase", "Tính −2 + 3", "Hãy tính −2 + 3", "semantic", False),
    ("ascii_to_positive", "Tính -2 + 3", "Tính 2 + 3", "miss", True),
    ("unicode_to_positive", "Tính −2 + 3", "Tính 2 + 3", "miss", True),
    ("positive_to_unicode", "Tính 2 + 3", "Tính −2 + 3", "miss", True),
    ("positive_to_ascii", "Tính 2 + 3", "Tính -2 + 3", "miss", True),
    ("ascii_to_unicode", "Tính -2 + 3", "Tính −2 + 3", "miss", True),
    ("unicode_to_ascii", "Tính −2 + 3", "Tính -2 + 3", "miss", True),
    ("attached_changed", "Xét x12 và a_2", "Xét x13 và a_2", "miss", True),
    ("attached_same", "Xét x12 và a_2", "Hãy xét x12 và a_2", "semantic", False),
    ("decimal_comma", "Tính −2,5 + 3", "Hãy tính −2.5 + 3", "semantic", False),
    ("spaced_minus_limit", "Tính 2 + 3", "Tính − 2 + 3", "semantic", False),
    ("en_dash_limit", "Tính 2 + 3", "Tính –2 + 3", "semantic", False),
    ("same_numbers_limit", "Tính 2 + 3", "Tính 2 × 3", "semantic", False),
]


def sign_codepoints(text):
    """Display only: not a second numeric parser."""
    return "; ".join(
        f"{c} U+{ord(c):04X} {unicodedata.name(c, 'UNKNOWN')}"
        for c in dict.fromkeys(text)
        if c in "-−–—－+×"
    ) or "none"


def run_example():
    rows, counters = [], []
    for guard in (True, False):
        for name, stored, query, expected_path, expected_rejection in CASES:
            calls = []

            def encode(text):
                calls.append(text)
                return np.array([1.0, 0.0])

            # One candidate per fresh cache: no tie-order confounding.
            cache = SemanticCache(encoder=encode, require_same_numbers=guard,
                                  threshold=0.95)
            answer = "Payload nguyên văn: −2,5 / -2.5"
            entry = cache.put(stored, answer, tier="local",
                              metadata={"review_status": "not_reviewed"})
            before = (entry.question, entry.answer, entry.numbers,
                      entry.metadata, entry.embedding.tobytes())
            result = cache.get(query)
            after = (entry.question, entry.answer, entry.numbers,
                     entry.metadata, entry.embedding.tobytes())
            path = result.match_type or "miss"
            expected = expected_path if guard else (
                "exact" if stored == query else "semantic")
            assert path == expected
            assert result.rejected_number_mismatch == (guard and expected_rejection)
            assert result.similarity == 1.0
            assert len(calls) == (1 if path == "exact" else 2)
            assert before == after and len(cache) == 1
            assert result.entry is (entry if result.hit else None)
            # Exercise defensive metadata reads without modifying the entry.
            detached = entry.metadata
            detached["review_status"] = "changed_local_copy"
            assert entry.metadata == before[3]
            rows.append({
                "case": name, "guard": guard, "stored_question": stored,
                "stored_answer": entry.answer,
                "query": query, "stored_sign_codepoints": sign_codepoints(stored),
                "query_sign_codepoints": sign_codepoints(query),
                "stored_signature": list(entry.numbers),
                "query_signature": list(extract_number_signature(query)),
                "attempted_path": "exact" if path == "exact" else "semantic",
                "match_type": result.match_type, "path": path,
                "hit": result.hit, "rejected_number_mismatch": result.rejected_number_mismatch,
                "cosine_or_exact_score": result.similarity,
                "encoder_calls": len(calls), "entry_unchanged": before == after,
                "review_status": "not_reviewed",
            })
            counters.append({"case": name, "guard": guard, "lookups": 1,
                             "hits": cache.hits, "misses": cache.misses,
                             "number_mismatch_rejections": cache.number_mismatch_rejections})
    frame, raw = pd.DataFrame(rows), pd.DataFrame(counters)
    totals = raw.groupby("guard", sort=False).sum(numeric_only=True).reset_index()
    for total in totals.to_dict("records"):
        subset = frame[frame.guard == total["guard"]]
        assert total["lookups"] == len(subset) == total["hits"] + total["misses"]
        assert total["hits"] == int(subset.hit.sum())
        assert total["number_mismatch_rejections"] == int(subset.rejected_number_mismatch.sum())
    root = Path(__file__).resolve().parents[1]
    return {"seed": None, "fixture_sha256": sha256(json.dumps(CASES, ensure_ascii=False).encode()).hexdigest(),
            "cache_sha256": sha256((root / "src/cache.py").read_bytes()).hexdigest(),
            "harness_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
            "rows": rows, "counters": totals.to_dict("records")}
