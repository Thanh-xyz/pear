"""Replay the UI's current ten questions using synthetic in-process inference."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json

from demo import app as demo_app
from examples.offline_demo import create_offline_demo


def run_tour(mode: str = "full", *, include_public: bool = False) -> dict:
    """Create a fresh RAM cache/store per call; default to a content-free manifest.

    Difficulty is editorial fixture metadata, never a router gold label.
    Provider latency/pricing are unknown, even when in-process timings exist.
    Explicit include_public adds only the question and public answer for replay,
    never internal trace content (including in full mode).
    """
    if mode not in ("full", "hint"):
        raise ValueError("mode must be full or hint")
    questions = demo_app.DEMO_QUESTIONS
    if ([q["id"] for q in questions] != [f"{i:02d}" for i in range(1, 11)]
            or Counter(q["difficulty"] for q in questions)
            != {"easy": 3, "medium": 4, "hard": 3}
            or questions[-1]["question"] != questions[0]["question"]):
        raise ValueError("UI demo question contract changed; review the rehearsal")

    turns = []
    with create_offline_demo() as client:
        initial_requests = client.get_stats()["total_requests"]
        if initial_requests != 0 or client.synthetic_generation.calls:
            raise RuntimeError("Tour must start with a fresh store and generator")
        for question in questions:
            before = len(client.synthetic_generation.calls)
            result = client.ask(question["question"], mode=mode, model="auto")
            turns.append({
                "id": question["id"],
                "question_sha256": sha256(question["question"].encode("utf-8")).hexdigest(),
                "synthetic_difficulty": question["difficulty"],
                "mode": result["mode"],
                "requested_model": "auto",
                "tier": result["tier"],
                "cached": result["cached"],
                "generator_calls_delta": len(client.synthetic_generation.calls) - before,
                # Deliberately retain only step/tier, never generated trace content.
                "trace": [{key: step[key] for key in ("step", "tier") if key in step}
                          for step in result["trace"]],
                "cost_usd": None,
                "latency_ms": None,
            })
            if include_public:
                turns[-1].update(question=question["question"], answer=result["answer"])
        if turns[0]["cached"] or turns[0]["generator_calls_delta"] <= 0:
            raise RuntimeError("First question must exercise cold-cache generation")
        if not turns[-1]["cached"] or turns[-1]["generator_calls_delta"] != 0:
            raise RuntimeError("Repeated question 10 must replay without generation")
        total_calls = len(client.synthetic_generation.calls)
        total_requests = client.get_stats()["total_requests"]

    return {
        "schema_version": 1,
        "notice": "SYNTHETIC rehearsal, not mathematical quality, real routing or video evidence. "
                  "Difficulty is editorial metadata; provider pricing/latency unknown.",
        "source": "demo.app.DEMO_QUESTIONS",
        "mode": mode,
        "initial_store_requests": initial_requests,
        "total_requests": total_requests,
        "generator_calls": total_calls,
        "cache_hits": sum(turn["cached"] for turn in turns),
        "turns": turns,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("full", "hint", "both"), default="both")
    args = parser.parse_args(argv)
    modes = ("full", "hint") if args.mode == "both" else (args.mode,)
    print(json.dumps({"tours": [run_tour(mode) for mode in modes]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
