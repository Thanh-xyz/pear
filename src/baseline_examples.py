"""Explicit synthetic inputs for hand checks; never write these to response roots."""
from __future__ import annotations

from hashlib import sha256
import json

import pandas as pd

from src.answer_extract import grade
from src.data_adapters import content_hash
from src.labeling import LATENCY_SCOPE, TIERS


def synthetic_baseline_inputs():
    truth = [(True, True, False), (False, False, True), (False, True, True), (False, False, False)]
    data = [dict(id=f"synthetic-{split}-{i:03}", source="synthetic_fixture", split=split,
                 group_id=f"synthetic-{split}-{i}", question=f"{j}+1=?", gold=str(j+1), answer_type="number")
            for j, (split, i) in enumerate((split, i) for split in ("val", "test") for i in range(4))]
    digest = sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    identity = dict(dataset_version="synthetic-baseline-v1", dataset_sha256=digest,
                    dataset_manifest_sha256=sha256(b"synthetic in-memory fixture; not a release manifest").hexdigest())
    contract = {**identity, "tier_order": list(TIERS), "evidence_kind": "synthetic_fixture", "tiers": {
        t: dict(model="synthetic-" + t, generation_config_sha256=sha256(("synthetic-"+t).encode()).hexdigest()) for t in TIERS}}
    responses = {t: [] for t in TIERS}
    for j, row in enumerate(data):
        i = j % 4
        for tier, correct, factor in zip(TIERS, truth[i], [1, 2, 5]):
            text = "Đáp án: " + (row["gold"] if correct else "999")
            pred, checked = grade(text, row["gold"], row["answer_type"])
            costs = dict(local=.04 if i == 0 else .001, flash=.002 if i == 0 else .01, pro=.05)
            responses[tier].append({**identity, **contract["tiers"][tier],
                **{k: row[k] for k in ("id", "source", "split", "gold", "answer_type")},
                "question_content_sha256": content_hash(row), "tier": tier,
                "text": text, "pred": pred, "correct": checked, "error": None, "finish_reason": "STOP",
                "cost_usd": costs[tier], "latency_s": (i+1)*factor,
                "input_tokens": 10, "output_tokens": 10, "thinking_tokens": 0,
                "extra": {"latency_scope": LATENCY_SCOPE, "evidence_kind": "synthetic_fixture"}})
    return pd.DataFrame(data), identity, contract, responses
