"""Offline tests for the BGE-M3 cache measurement adapter."""
from __future__ import annotations

import importlib
import json
import sys

import numpy as np


class FakeEmbedder:
    """Deterministic fake with similar vectors for the same numeric question."""

    def encode(self, texts, **_kwargs):
        rows = []
        for text in texts:
            if "khác" in text:
                rows.append([0.0, 1.0, 0.0])
            elif "paraphrase" in text:
                rows.append([0.99, 0.10, 0.0])
            else:
                rows.append([1.0, 0.0, 0.0])
        return np.asarray(rows, dtype=np.float32)


def _module():
    return importlib.import_module("scripts.measure_cache_bge_m3")


def test_sentence_transformers_is_lazy_imported():
    module = _module()
    assert "sentence_transformers" not in module.__dict__
    assert callable(module.load_bge_m3)


def test_number_changed_pairs_are_deterministic_and_val_only(tmp_path):
    module = _module()
    val = tmp_path / "questions.jsonl"
    rows = [
        {"split": "test", "question": "Tính 999 + 1"},
        {"split": "val", "question": "Tính 12 + 3"},
        {"split": "val", "question": "Không có số"},
    ]
    val.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
    questions = module.load_val_questions(val)
    assert questions == ["Tính 12 + 3", "Không có số"]
    pairs = module.generate_number_changed_pairs(questions)
    assert pairs == [{"q1": "Tính 12 + 3", "q2": "Tính 13 + 3", "same": False}]


def test_missing_paraphrases_never_select_theta(tmp_path):
    module = _module()
    val = tmp_path / "questions.jsonl"
    val.write_text(json.dumps({"split": "val", "question": "Tính 12 + 3"}) + "\n",
                   encoding="utf-8")
    pairs = tmp_path / "pairs.jsonl"
    pairs.write_text(json.dumps({"q1": "Tính 12 + 3", "q2": "Tính 13 + 3", "same": False}) + "\n",
                      encoding="utf-8")
    report = module.run_measurement(FakeEmbedder(), val_path=val, pairs_path=pairs,
                                    thresholds=[0.8, 0.99], latency_repeats=2)
    assert report["pairs"]["status"] == "loaded"
    assert report["pairs"]["paraphrase_pairs"] == 0
    assert report["pairs"]["selected_theta"] is None
    assert report["pairs"]["selection_status"] == "missing_paraphrase_pairs"


def test_sweep_reports_true_and_false_hit_rates_and_latency(tmp_path):
    module = _module()
    pairs = [
        module.Pair("Tính 12 + 3", "Tính 12 + 3 paraphrase", True),
        module.Pair("Tính 12 + 3", "Tính 12 + 3 khác", False),
    ]
    rows = module.sweep_thresholds(pairs, FakeEmbedder(), [0.8])
    assert rows[0]["true_hits"] == 1
    assert rows[0]["false_hits"] == 0
    assert rows[0]["true_hit_rate"] == 1.0
    assert rows[0]["false_hit_rate"] == 0.0
    latency = module.measure_latency(FakeEmbedder(), "Tính 12 + 3", repeats=3)
    assert latency["hit"]["n"] == 3
    assert latency["miss"]["n"] == 3
    assert latency["hit_match_type"] == "semantic"
