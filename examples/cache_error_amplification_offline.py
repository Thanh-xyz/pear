"""AP535: deterministic synthetic error attribution, using the real SemanticCache.

No inference, prices, usage or measured latency are claimed by this replay.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.cache import SemanticCache

SEED = 535  # Fixture identifier; no random sampling.
THRESHOLD = 0.95  # Fixed default, not tuned.
FIXTURES = {
    "sum": {"question": "sum 2 and 3", "alias": "add 2 and 3", "gold": "5", "vector": [1., 0.]},
    "product": {"question": "product 2 and 3", "alias": "multiply 2 and 3", "gold": "6", "vector": [0., 1.]},
}
SCHEDULES = {
    "low_reuse": {"groups": ["sum", "product", "sum", "product", "product", "product", "product", "product"], "repair_at": None, "bad_source": True},
    "high_reuse": {"groups": ["sum"] * 6 + ["product"] * 2, "repair_at": None, "bad_source": True},
    "high_reuse_repaired": {"groups": ["sum"] * 6 + ["product"] * 2, "repair_at": 3, "bad_source": True},
    "clean_control": {"groups": ["sum"] * 6 + ["product"] * 2, "repair_at": None, "bad_source": False},
}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False,
                                     separators=(",", ":")).encode()).hexdigest()


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def run_replay():
    """Cold cache per schedule; repairs are maintenance events, not requests.

    Metadata versions are assigned by this fixture writer, not by production cache.
    Every served hit is attributed using the actual returned entry metadata.
    """
    mapping = {f[key]: f["vector"] for f in FIXTURES.values() for key in ("question", "alias")}
    ledger, events, summaries, attribution = [], [], [], []
    for scenario, schedule in SCHEDULES.items():
        cache = SemanticCache(encoder=lambda text: mapping[text])
        versions = {}
        rows, writes = [], []

        def publish(group, answer, event_id, origin_request_id, kind):
            fixture = FIXTURES[group]
            versions[group] = versions.get(group, 0) + 1
            metadata = {"origin_entry_id": group, "entry_version": versions[group],
                        "origin_event_id": event_id, "origin_request_id": origin_request_id}
            entry = cache.put(fixture["question"], answer, "pro", metadata=metadata)
            writes.append({"scenario": scenario, **metadata, "kind": kind,
                           "answer": entry.answer, "gold": fixture["gold"],
                           "source_wrong": entry.answer != fixture["gold"],
                           "payload_sha256": digest({"answer": entry.answer, "tier": entry.tier, **metadata})})
            return entry

        for index, group in enumerate(schedule["groups"]):
            request_id = f"{scenario}:request-{index}"
            if index == schedule["repair_at"]:
                publish("sum", FIXTURES["sum"]["gold"], f"{scenario}:repair", None, "repair")
            fixture = FIXTURES[group]
            # Alternate canonical and alias to exercise exact AND semantic paths.
            question = fixture["question" if index % 2 == 0 else "alias"]
            lookup = cache.get(question)
            if lookup.hit:
                entry = lookup.entry
            else:
                answer = "wrong fixture answer" if group == "sum" and schedule["bad_source"] else fixture["gold"]
                entry = publish(group, answer, f"{scenario}:source-{index}", request_id, "miss_fill")
            metadata = entry.metadata
            rows.append({"scenario": scenario, "request_id": request_id, "position": index,
                         "question": question, "gold": fixture["gold"], "answer": entry.answer,
                         "tier": entry.tier, "hit": lookup.hit, "match_type": lookup.match_type,
                         **metadata,
                         "payload_sha256": digest({"answer": entry.answer, "tier": entry.tier, **metadata}),
                         "request_wrong": entry.answer != fixture["gold"],
                         "review_status": "not_reviewed"})

        frame = pd.DataFrame(rows)
        wrong_sources = sum(w["source_wrong"] for w in writes)
        wrong_hits = int((frame.hit & frame.request_wrong).sum())
        wrong_misses = int((~frame.hit & frame.request_wrong).sum())
        wrong_requests = int(frame.request_wrong.sum())
        assert wrong_requests == wrong_hits + wrong_misses
        assert len(frame) == cache.hits + cache.misses
        summaries.append({"scenario": scenario, "requests": len(frame), "hits": cache.hits,
                          "misses": cache.misses, "hit_rate": cache.hit_rate,
                          "wrong_entry_versions_inserted": wrong_sources,
                          "distinct_wrong_entry_ids": len({w["origin_entry_id"] for w in writes if w["source_wrong"]}),
                          "wrong_replay_hits": wrong_hits, "wrong_source_requests": wrong_misses,
                          "total_wrong_requests": wrong_requests,
                          "amplification_total_per_wrong_version": ratio(wrong_requests, wrong_sources),
                          "replay_hits_per_wrong_version": ratio(wrong_hits, wrong_sources),
                          "final_cache_size": len(cache)})
        for write in writes:
            served = frame[frame.origin_event_id == write["origin_event_id"]]
            assert all(served.payload_sha256 == write["payload_sha256"])
            attribution.append({**write, "served_requests": len(served),
                                "served_hits": int(served.hit.sum()),
                                "wrong_requests": int(served.request_wrong.sum()),
                                "wrong_hits": int((served.hit & served.request_wrong).sum())})
        ledger.extend(rows)
        events.extend(writes)
    return {"task_id": "AP535", "seed": SEED,
            "fixture_sha256": digest({"fixtures": FIXTURES, "schedules": SCHEDULES}),
            "assumptions": {"synthetic": True, "threshold": THRESHOLD,
                            "encoder": "fixed orthogonal fixture vectors; not learned embeddings",
                            "correctness": "literal fixture gold equality, independent of hit kind",
                            "amplification_denominator": "wrong inserted entry versions, including miss fills; zero => null",
                            "maintenance": "upsert before request 3; not a user request; no eviction",
                            "latency_ms": None, "usage": None, "api_price_usd": None,
                            "scope": "offline safety witness, not end-to-end benchmark"},
            "summary": summaries, "ledger": ledger, "events": events, "attribution": attribution}


def plot_summary(summary):
    import matplotlib.pyplot as plt

    frame = pd.DataFrame(summary).set_index("scenario")
    fig, ax = plt.subplots(figsize=(10, 4), constrained_layout=True)
    frame[["wrong_entry_versions_inserted", "wrong_replay_hits", "total_wrong_requests"]].plot.bar(ax=ax, rot=15)
    ax.set(ylabel="Count (sources or requests; see legend)", xlabel="Synthetic schedule",
           title="One source incident can affect multiple requests")
    return fig


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    result = run_replay()
    text = json.dumps(result, indent=2, allow_nan=False)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return result


if __name__ == "__main__":
    main()
