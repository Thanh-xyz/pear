"""Tests for eval/cache_eval.py (Week 5 SemanticCache threshold & latency eval)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from eval.cache_eval import (
    evaluate_cache_thresholds,
    generate_synthetic_pairs,
    load_cache_eval_pairs,
    main,
)


def _unit(vec: list[float]) -> list[float]:
    arr = np.asarray(vec, dtype=np.float32)
    return (arr / float(np.linalg.norm(arr))).tolist()


def test_evaluate_cache_thresholds_math_safety_eliminates_false_hits():
    v_base = _unit([1.0, 0.0, 0.0, 0.0])
    v_para_high = _unit([0.99, 0.14, 0.0, 0.0])  # cosine ~0.990
    v_adv_same = _unit([1.0, 0.0, 0.0, 0.0])  # cosine = 1.0, changed number

    pairs = [
        {
            "base_question": "Tính tổng 12 và 35",
            "query_question": "Hãy cộng 12 với 35 bằng bao nhiêu?",
            "is_paraphrase": True,
            "base_embedding": v_base,
            "query_embedding": v_para_high,
        },
        {
            "base_question": "Tính tổng 12 và 35",
            "query_question": "Tính tổng 12 và 36",
            "is_paraphrase": False,
            "base_embedding": v_base,
            "query_embedding": v_adv_same,
        },
    ]

    rows = evaluate_cache_thresholds(
        pairs,
        thresholds=(0.95, 0.995),
        require_same_numbers_options=(True, False),
    )
    assert len(rows) == 4

    by_key = {(r["require_same_numbers"], r["theta"]): r for r in rows}

    # At theta=0.95 with require_same_numbers=True:
    # paraphrase hits (tp=1), adversarial rejected (fp=0, tn=1)
    safe_95 = by_key[(True, 0.95)]
    assert safe_95["true_hit_rate"] == pytest.approx(1.0)
    assert safe_95["false_hit_rate"] == pytest.approx(0.0)
    assert safe_95["precision"] == pytest.approx(1.0)
    assert safe_95["recall"] == pytest.approx(1.0)
    assert safe_95["f1"] == pytest.approx(1.0)
    assert safe_95["number_mismatch_rejections"] == 1
    assert safe_95["hit_latency_ms_p50"] >= 0.0
    assert safe_95["hit_latency_ms_p95"] >= safe_95["hit_latency_ms_p50"]
    assert safe_95["miss_latency_ms_p50"] >= 0.0
    assert safe_95["miss_latency_ms_p95"] >= safe_95["miss_latency_ms_p50"]

    # At theta=0.95 with require_same_numbers=False:
    # both hit => false_hit_rate = 1.0, precision = 0.5
    unsafe_95 = by_key[(False, 0.95)]
    assert unsafe_95["true_hit_rate"] == pytest.approx(1.0)
    assert unsafe_95["false_hit_rate"] == pytest.approx(1.0)
    assert unsafe_95["precision"] == pytest.approx(0.5)
    assert unsafe_95["recall"] == pytest.approx(1.0)
    assert unsafe_95["f1"] == pytest.approx(2.0 / 3.0)
    assert unsafe_95["number_mismatch_rejections"] == 0
    assert unsafe_95["miss_latency_ms_p50"] is None

    # At theta=0.995 with require_same_numbers=True:
    # paraphrase (~0.990) misses => tp=0, fn=1, tn=1, fp=0
    safe_995 = by_key[(True, 0.995)]
    assert safe_995["true_hit_rate"] == pytest.approx(0.0)
    assert safe_995["false_hit_rate"] == pytest.approx(0.0)
    assert safe_995["precision"] is None
    assert safe_995["recall"] == pytest.approx(0.0)
    assert safe_995["hit_latency_ms_p50"] is None
    assert safe_995["miss_latency_ms_p50"] >= 0.0


def test_generate_synthetic_pairs_is_deterministic():
    p1 = generate_synthetic_pairs(n_pairs=10, seed=123)
    p2 = generate_synthetic_pairs(n_pairs=10, seed=123)
    assert len(p1) == 20
    assert sum(1 for p in p1 if p.is_paraphrase) == 10
    assert sum(1 for p in p1 if not p.is_paraphrase) == 10
    assert p1[0].base_question == p2[0].base_question
    assert np.allclose(p1[0].query_embedding, p2[0].query_embedding)


def test_synthetic_adversarial_queries_never_equal_any_base():
    pairs = generate_synthetic_pairs(n_pairs=250, seed=9)
    bases = {p.base_question for p in pairs}
    adversarial = {p.query_question for p in pairs if not p.is_paraphrase}
    assert not (bases & adversarial)


def test_paraphrase_hit_to_wrong_entry_is_not_true_positive():
    v = _unit([1.0, 0.0, 0.0, 0.0])
    pairs = [
        {"base_question": "Tính tổng 1 và 2", "query_question": "Tính 1 cộng 2", "is_paraphrase": True,
         "base_embedding": v, "query_embedding": v},
        {"base_question": "Tính tổng 3 và 4", "query_question": "Tính 3 cộng 4", "is_paraphrase": True,
         "base_embedding": v, "query_embedding": v},
    ]
    rows = evaluate_cache_thresholds(pairs, thresholds=(0.5,), require_same_numbers_options=(False,))
    assert rows[0]["tp"] == 1
    assert rows[0]["wrong_entry_hits"] == 1
    assert rows[0]["fn"] == 1
    assert rows[0]["precision"] == 1.0  # Legacy formula intentionally unchanged.
    assert rows[0]["correct_hit_precision"] == 0.5
    assert rows[0]["correct_hit_precision_denominator"] == 2


@pytest.mark.parametrize(
    "cases, expected",
    [
        # kind, query vector; counts are hand-computed (correct, wrong, false, miss).
        ([(True, [1, 0, 0]), (True, [1, 0, 0])], (1, 1, 0, 0, 0.5)),
        ([(True, [0, 0, 1]), (False, [0, 0, 1])], (0, 0, 0, 2, None)),
        ([(True, [0, 1, 0]), (True, [1, 0, 0])], (0, 2, 0, 0, 0.0)),
        ([(False, [1, 0, 0]), (False, [0, 1, 0])], (0, 0, 2, 0, 0.0)),
        ([(True, [1, 0, 0]), (True, [1, 0, 0]),
          (False, [1, 0, 0]), (False, [0, 0, 1])], (1, 1, 1, 1, 1 / 3)),
    ],
    ids=["wrong-entry-probe", "no-hit", "all-wrong-entry", "all-false-hit", "mixed"],
)
def test_pair_target_hit_count_table(cases, expected):
    pairs = [
        {
            "base_question": f"base {i % 2}",
            "query_question": f"query {i}",
            "is_paraphrase": is_para,
            "base_embedding": [1, 0, 0] if i % 2 == 0 else [0, 1, 0],
            "query_embedding": query_vec,
        }
        for i, (is_para, query_vec) in enumerate(cases)
    ]
    row = evaluate_cache_thresholds(
        pairs, thresholds=(1.0,), require_same_numbers_options=(False,)
    )[0]
    correct, wrong, false, miss, precision = expected
    assert (row["correct_entry_hits"], row["wrong_entry_hits"],
            row["false_hits"], row["misses"]) == (correct, wrong, false, miss)
    assert row["tp"] == correct
    assert row["fp"] == false
    assert row["evaluated_hits"] == correct + wrong + false
    assert row["correct_hit_precision_denominator"] == correct + wrong + false
    assert row["total_queries"] == row["evaluated_hits"] + miss
    assert row["misses"] == row["tn"] + row["fn"] - wrong
    assert row["correct_hit_precision"] == precision
    assert row["evaluation_protocol"] == "shared_cache_pair_target"


def test_empty_pairs_retain_explicit_error():
    with pytest.raises(ValueError, match="pairs must not be empty"):
        evaluate_cache_thresholds([], thresholds=(0.95,))


@pytest.mark.parametrize("theta, hits", [(0.0, 1), (1e-6, 0), (1.0, 1)])
def test_similarity_at_theta_is_inclusive(theta, hits):
    # Orthogonal vectors give exact zero; identical vectors give exact one.
    row = evaluate_cache_thresholds(
        [{"base_question": "base", "query_question": "query", "is_paraphrase": True,
          "base_embedding": [1, 0],
          "query_embedding": [1, 0] if theta == 1.0 else [0, 1]}],
        thresholds=(theta,), require_same_numbers_options=(False,),
    )[0]
    assert row["correct_entry_hits"] == hits
    assert row["misses"] == 1 - hits
    assert row["false_hit_rate"] is None  # Empty negative class.
    assert row["correct_hit_precision"] == (1.0 if hits else None)


def test_cli_synthetic_demo_creates_json_csv_and_png(tmp_path: Path):
    out_dir = tmp_path / "synthetic_out"
    rc = main(
        [
            "--synthetic-demo",
            "--n-pairs",
            "20",
            "--seed",
            "42",
            "--thresholds",
            "0.85,0.95,0.99",
            "--output-dir",
            str(out_dir),
        ]
    )
    assert rc == 0

    json_path = out_dir / "cache_eval_results.json"
    csv_path = out_dir / "cache_eval_results.csv"
    png_path = out_dir / "cache_theta_tradeoff.png"

    assert json_path.is_file()
    assert csv_path.is_file()
    assert png_path.is_file() and png_path.stat().st_size > 0

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["metadata"]["mode"] == "synthetic-demo"
    definitions = payload["metadata"]["metric_definitions"]
    assert definitions["label_scope"] == "pair_isolated"
    assert definitions["corpus_relevance_evaluated"] is False
    assert "heuristic" in definitions["limitations"]
    assert "excludes wrong_entry_hits" in definitions["precision"]
    assert len(payload["rows"]) == 6

    df = pd.read_csv(csv_path)
    assert len(df) == 6
    for row in payload["rows"]:
        assert row["correct_hit_precision_denominator"] == row["evaluated_hits"]
        assert row["total_queries"] == row["evaluated_hits"] + row["misses"]
    assert "correct_hit_precision" in df.columns
    assert set(df["evaluation_protocol"]) == {"shared_cache_pair_target"}
    assert set(df["require_same_numbers"].tolist()) == {True, False}
    safe_rows = df[df["require_same_numbers"] == True]  # noqa: E712
    assert (safe_rows["false_hit_rate"] == 0.0).all()


def test_load_and_cli_jsonl_input(tmp_path: Path):
    jsonl_path = tmp_path / "pairs.jsonl"
    v_base = _unit([1.0, 0.0, 0.0])
    v_para = _unit([0.98, 0.20, 0.0])
    v_adv = _unit([1.0, 0.0, 0.0])

    records = [
        {
            "base_question": "Tìm x biết x + 5 = 12",
            "query_question": "Giải phương trình x + 5 = 12",
            "is_paraphrase": True,
            "base_embedding": v_base,
            "query_embedding": v_para,
        },
        {
            "base_question": "Tìm x biết x + 5 = 12",
            "query_question": "Tìm x biết x + 6 = 12",
            "is_paraphrase": False,
            "base_embedding": v_base,
            "query_embedding": v_adv,
        },
    ]
    jsonl_path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n",
        encoding="utf-8",
    )

    loaded = load_cache_eval_pairs(jsonl_path)
    assert len(loaded) == 2

    out_dir = tmp_path / "jsonl_out"
    rc = main(
        [
            "--input",
            str(jsonl_path),
            "--thresholds",
            "0.90,0.95",
            "--output-dir",
            str(out_dir),
        ]
    )
    assert rc == 0
    assert (out_dir / "cache_eval_results.json").is_file()
    assert (out_dir / "cache_eval_results.csv").is_file()
    assert (out_dir / "cache_theta_tradeoff.png").is_file()


def test_load_cache_eval_pairs_rejects_missing_fields(tmp_path: Path):
    bad_path = tmp_path / "bad.jsonl"
    bad_path.write_text(json.dumps({"base_question": "1 + 1"}) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Missing required pair fields"):
        load_cache_eval_pairs(bad_path)
