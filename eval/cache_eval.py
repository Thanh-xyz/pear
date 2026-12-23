"""Offline threshold sweep and latency evaluation for SemanticCache (Week 5).

Evaluates cosine threshold ``theta`` across paraphrase pairs (same numbers)
and adversarial near-duplicate pairs (changed numbers), comparing
``require_same_numbers=True`` vs ``False`` using ``src.cache.SemanticCache``.

Retrieval uses a shared cache, but labels are pair-isolated targets, not
corpus-wide relevance judgments. A different normalized base is an off-target
entry under this protocol, not necessarily a mathematically incorrect answer.
The number-signature guard is a heuristic, not an equivalence proof.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
import math
from numbers import Real
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.cache import SemanticCache, normalize_math_text

DEFAULT_THRESHOLDS: tuple[float, ...] = (
    0.80,
    0.85,
    0.90,
    0.92,
    0.94,
    0.95,
    0.96,
    0.97,
    0.98,
    0.99,
)

_REQUIRED_PAIR_FIELDS = (
    "base_question",
    "query_question",
    "is_paraphrase",
    "base_embedding",
    "query_embedding",
)

EVALUATION_PROTOCOL = "shared_cache_pair_target"
METRIC_DEFINITIONS = {
    "label_scope": "pair_isolated",
    "retrieval_scope": "shared_cache_all_unique_normalized_bases",
    "corpus_relevance_evaluated": False,
    "correct_entry_hits": "tp: paraphrase hit to its normalized base question",
    "wrong_entry_hits": "paraphrase hit to another entry; subset of fn, not fp",
    "false_hits": "fp: any hit on a pair labeled non-paraphrase",
    "misses": "all queries with no cache hit = tn + fn - wrong_entry_hits",
    "evaluated_hits": "tp + wrong_entry_hits + fp; excludes only misses",
    "correct_hit_precision": "tp / evaluated_hits; null when evaluated_hits = 0",
    "correct_hit_precision_denominator": "evaluated_hits",
    "precision": "legacy tp / (tp + fp); excludes wrong_entry_hits; null if denominator = 0",
    "recall": "legacy tp / (tp + fn); fn includes wrong_entry_hits",
    "f1": "legacy harmonic mean of legacy precision and recall",
    "limitations": (
        "Pair-isolated labels applied to shared-cache retrieval, not corpus relevance. "
        "Off-target entries may be mathematically equivalent; negative queries may "
        "be relevant to another base. No answer-equivalence adjudication. "
        "Number guard is a heuristic, not a mathematical safety guarantee."
    ),
}


@dataclass(frozen=True)
class CacheEvalPair:
    """Single evaluation pair comparing a query against a base cached question."""

    base_question: str
    query_question: str
    is_paraphrase: bool
    base_embedding: np.ndarray
    query_embedding: np.ndarray
    base_answer: str = "cached_answer"
    tier: str = "local"


def _coerce_embedding(vec: Any, field_name: str) -> np.ndarray:
    message = f"{field_name} must be a non-empty finite numeric 1D vector (no booleans)"
    try:
        raw = np.asarray(vec, dtype=object)
        if raw.ndim != 1 or raw.size == 0 or any(
            isinstance(value, (bool, np.bool_)) or not isinstance(value, Real)
            for value in raw
        ):
            raise ValueError(message)
        with np.errstate(over="ignore", invalid="ignore"):
            arr = np.array(raw, dtype=np.float32, copy=True)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(message) from exc
    if not np.all(np.isfinite(arr)):
        raise ValueError(message)
    return arr


def _coerce_pair(item: CacheEvalPair | Mapping[str, Any]) -> CacheEvalPair:
    if isinstance(item, CacheEvalPair):
        item = {name: getattr(item, name) for name in (*_REQUIRED_PAIR_FIELDS, "base_answer", "tier")}
    if not isinstance(item, Mapping):
        raise TypeError(f"Expected Mapping or CacheEvalPair, got {type(item).__name__}")
    missing = [k for k in _REQUIRED_PAIR_FIELDS if k not in item]
    if missing:
        raise ValueError(f"Missing required pair fields: {missing}")
    unknown = set(item) - set(_REQUIRED_PAIR_FIELDS) - {"base_answer", "tier"}
    if unknown:
        raise ValueError(f"Unknown pair fields: {sorted(unknown, key=str)}")

    for name in ("base_question", "query_question", "base_answer", "tier"):
        if name in item and not isinstance(item[name], str):
            raise ValueError(f"{name} must be a string")
    base_q = item["base_question"].strip()
    query_q = item["query_question"].strip()
    if not base_q or not query_q:
        raise ValueError("base_question and query_question must be non-empty strings")

    is_para_raw = item["is_paraphrase"]
    if not isinstance(is_para_raw, bool):
        raise ValueError(f"is_paraphrase must be bool, got {type(is_para_raw).__name__}")

    base_emb = _coerce_embedding(item["base_embedding"], "base_embedding")
    query_emb = _coerce_embedding(item["query_embedding"], "query_embedding")
    if base_emb.shape != query_emb.shape:
        raise ValueError(
            f"Embedding dim mismatch: base={base_emb.shape[0]}, query={query_emb.shape[0]}"
        )

    return CacheEvalPair(
        base_question=base_q,
        query_question=query_q,
        is_paraphrase=is_para_raw,
        base_embedding=base_emb,
        query_embedding=query_emb,
        base_answer=str(item.get("base_answer", "cached_answer")),
        tier=str(item.get("tier", "local")),
    )


def _unique_json_object(items: list[tuple[str, Any]]) -> dict[str, Any]:
    obj: dict[str, Any] = {}
    for key, value in items:
        if key in obj:
            raise ValueError(f"Duplicate JSON key: {key}")
        obj[key] = value
    return obj


def _reject_json_constant(value: str) -> Any:
    raise ValueError(f"Non-finite JSON constant: {value}")


def _check_pair_dimension(pair: CacheEvalPair, first: CacheEvalPair) -> None:
    if pair.base_embedding.shape != first.base_embedding.shape:
        raise ValueError("Embedding dim mismatch across evaluation pairs")


def load_cache_eval_pairs(path: str | Path) -> list[CacheEvalPair]:
    """Load evaluation pairs from a UTF-8 JSONL file."""
    src_path = Path(path)
    if not src_path.is_file():
        raise FileNotFoundError(f"Input JSONL file not found: {src_path}")

    pairs: list[CacheEvalPair] = []
    with src_path.open("r", encoding="utf-8") as fh:
        for line_no, raw_line in enumerate(fh, start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                obj = json.loads(
                    line, object_pairs_hook=_unique_json_object,
                    parse_constant=_reject_json_constant,
                )
                pair = _coerce_pair(obj)
                if pairs:
                    _check_pair_dimension(pair, pairs[0])
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(f"Invalid evaluation pair at {src_path}:{line_no}: {exc}") from exc
            pairs.append(pair)
    if not pairs:
        raise ValueError(f"No evaluation pairs found in {src_path}")
    return pairs


def generate_synthetic_pairs(
    *,
    n_pairs: int = 100,
    dim: int = 64,
    seed: int = 42,
) -> list[CacheEvalPair]:
    """Generate a deterministic offline dataset of paraphrase and number-changed pairs.

    For each of ``n_pairs`` base math problems:
    - 1 paraphrase query (same numbers, slightly perturbed embedding with cosine ~0.86-0.99)
    - 1 adversarial query (one number changed, very high cosine ~0.97-0.999)
    """
    if n_pairs <= 0:
        raise ValueError("n_pairs must be positive")
    if dim < 4:
        raise ValueError("dim must be >= 4")

    rng = np.random.default_rng(seed)
    pairs: list[CacheEvalPair] = []
    seen_triplets: set[tuple[str, int, int]] = set()
    used_questions: set[str] = set()

    templates = (
        (
            "Một cửa hàng có {a} quyển vở, bán đi {b} quyển. Hỏi còn lại bao nhiêu quyển?",
            "Cửa hàng ban đầu có {a} quyển vở và đã bán {b} quyển, tính số vở còn lại.",
            "Một cửa hàng có {a} quyển vở, bán đi {b_adv} quyển. Hỏi còn lại bao nhiêu quyển?",
        ),
        (
            "Tính tổng của {a} và {b} rồi nhân với {c}.",
            "Hãy cộng {a} với {b}, sau đó lấy kết quả nhân cho {c}.",
            "Tính tổng của {a} và {b_adv} rồi nhân với {c}.",
        ),
        (
            "Hình chữ nhật có chiều dài {a} cm và chiều rộng {b} cm. Tính diện tích.",
            "Cho hình chữ nhật dài {a} cm, rộng {b} cm. Diện tích hình chữ nhật là bao nhiêu?",
            "Hình chữ nhật có chiều dài {a} cm và chiều rộng {b_adv} cm. Tính diện tích.",
        ),
    )

    for idx in range(n_pairs):
        base_tpl, para_tpl, adv_tpl = templates[idx % len(templates)]
        # Retry sampled values to avoid duplicate instances and cross-base collisions.
        for _attempt in range(10000):
            a = int(rng.integers(10, 200))
            b = int(rng.integers(2, min(a, 80)))
            triplet = (base_tpl, a, b)
            b_adv = b + 1
            base_q = base_tpl.format(a=a, b=b, c=0)
            para_q = para_tpl.format(a=a, b=b, c=0)
            adv_q = adv_tpl.format(a=a, b=b, b_adv=b_adv, c=0)
            candidate_texts = {normalize_math_text(q) for q in (base_q, para_q, adv_q)}
            if triplet not in seen_triplets and not (candidate_texts & used_questions):
                break
        else:
            raise RuntimeError("Unable to generate unique synthetic question pair")
        c = int(rng.integers(2, 15))
        b_adv = b + 1
        seen_triplets.add(triplet)
        base_q = base_tpl.format(a=a, b=b, c=c)
        para_q = para_tpl.format(a=a, b=b, c=c)
        adv_q = adv_tpl.format(a=a, b=b, b_adv=b_adv, c=c)
        used_questions.update(normalize_math_text(q) for q in (base_q, para_q, adv_q))

        base_vec = rng.normal(0.0, 1.0, size=dim).astype(np.float32)
        base_vec /= float(np.linalg.norm(base_vec))

        # Paraphrase: cosine similarity spread across ~[0.86, 0.99]
        para_noise = rng.normal(0.0, 1.0, size=dim).astype(np.float32)
        para_noise -= float(np.dot(para_noise, base_vec)) * base_vec
        para_noise /= float(np.linalg.norm(para_noise))
        para_scale = float(rng.uniform(0.10, 0.55))
        para_vec = base_vec + para_scale * para_noise
        para_vec /= float(np.linalg.norm(para_vec))

        # Adversarial number-swap: nearly identical text => very high cosine ~[0.97, 0.999]
        adv_noise = rng.normal(0.0, 1.0, size=dim).astype(np.float32)
        adv_noise -= float(np.dot(adv_noise, base_vec)) * base_vec
        adv_noise /= float(np.linalg.norm(adv_noise))
        adv_scale = float(rng.uniform(0.02, 0.22))
        adv_vec = base_vec + adv_scale * adv_noise
        adv_vec /= float(np.linalg.norm(adv_vec))

        ans = f"ans_{idx}"
        pairs.append(
            CacheEvalPair(
                base_question=base_q,
                query_question=para_q,
                is_paraphrase=True,
                base_embedding=base_vec,
                query_embedding=para_vec,
                base_answer=ans,
                tier="local",
            )
        )
        pairs.append(
            CacheEvalPair(
                base_question=base_q,
                query_question=adv_q,
                is_paraphrase=False,
                base_embedding=base_vec,
                query_embedding=adv_vec,
                base_answer=ans,
                tier="local",
            )
        )

    return pairs


def _percentile_ms(values: list[float], q: float) -> float | None:
    if not values:
        return None
    return float(np.percentile(np.asarray(values, dtype=np.float64), q))


@dataclass(frozen=True)
class ThresholdEvalRow:
    """Metrics for one configuration; see METRIC_DEFINITIONS for legacy fields."""

    theta: float
    require_same_numbers: bool
    cache_size: int
    total_queries: int
    n_paraphrase: int
    n_adversarial: int
    tp: int
    fp: int
    tn: int
    fn: int
    wrong_entry_hits: int
    true_hit_rate: float | None
    false_hit_rate: float | None
    precision: float | None
    recall: float | None
    f1: float | None
    number_mismatch_rejections: int
    hit_latency_ms_p50: float | None
    hit_latency_ms_p95: float | None
    miss_latency_ms_p50: float | None
    miss_latency_ms_p95: float | None
    evaluation_protocol: str
    correct_entry_hits: int
    false_hits: int
    misses: int
    evaluated_hits: int
    correct_hit_precision_denominator: int
    correct_hit_precision: float | None


def _snapshot_schedule(values: Iterable[Any], name: str) -> tuple[Any, ...]:
    """Consume a finite schedule once without consulting its truth value."""
    if isinstance(values, (str, bytes, bytearray, Mapping)):
        raise ValueError(f"{name} must be a finite iterable, not text/bytes/mapping")
    try:
        snapshot = tuple(values)
    except TypeError as exc:
        raise ValueError(f"{name} must be a finite iterable") from exc
    if not snapshot:
        raise ValueError(f"{name} must not be empty")
    return snapshot


def evaluate_cache_thresholds(
    pairs: Sequence[CacheEvalPair | Mapping[str, Any]],
    *,
    thresholds: Iterable[float] = DEFAULT_THRESHOLDS,
    require_same_numbers_options: Iterable[bool] = (True, False),
) -> list[dict[str, Any]]:
    """Sweep theta with pair-target labels against a shared cache.

    This is NOT corpus relevance evaluation or physically isolated pair lookup.
    Existing precision/f1 retain their historical formulas for compatibility;
    correct_hit_precision includes wrong-entry hits in its denominator.
    Both schedules must be finite, nonempty iterables. They are snapshotted
    once, preserving order and duplicates, and fully validated before any
    cache is constructed. Thresholds are finite real numbers in [0, 1]
    (not bool or numeric text); number-guard options are Python bools only.
    """
    coerced_pairs = [_coerce_pair(p) for p in pairs]
    if not coerced_pairs:
        raise ValueError("pairs must not be empty")
    for pair in coerced_pairs[1:]:
        _check_pair_dimension(pair, coerced_pairs[0])
    threshold_schedule = _snapshot_schedule(thresholds, "thresholds")
    number_guard_schedule = _snapshot_schedule(
        require_same_numbers_options, "require_same_numbers_options"
    )
    for index, theta in enumerate(threshold_schedule):
        if (isinstance(theta, (bool, np.bool_))
                or not isinstance(theta, Real)
                or not (0 <= theta <= 1)
                or not math.isfinite(theta)):
            raise ValueError(
                f"thresholds[{index}] must be a finite real number in [0, 1], not bool"
            )
    threshold_schedule = tuple(float(theta) for theta in threshold_schedule)
    for index, req_same in enumerate(number_guard_schedule):
        if not isinstance(req_same, bool):
            raise ValueError(f"require_same_numbers_options[{index}] must be a bool")

    rows: list[dict[str, Any]] = []

    for req_same in number_guard_schedule:
        for theta in threshold_schedule:
            cache = SemanticCache(
                threshold=theta,
                require_same_numbers=req_same,
            )

            seen_bases: set[str] = set()
            for pair in coerced_pairs:
                norm_base = normalize_math_text(pair.base_question)
                if norm_base not in seen_bases:
                    cache.put(
                        pair.base_question,
                        pair.base_answer,
                        pair.tier,
                        embedding=pair.base_embedding,
                    )
                    seen_bases.add(norm_base)

            tp = fp = tn = fn = wrong_entry_hits = 0
            hit_latencies: list[float] = []
            miss_latencies: list[float] = []

            for pair in coerced_pairs:
                res = cache.get(pair.query_question, embedding=pair.query_embedding)
                if res.hit:
                    hit_latencies.append(res.latency_ms)
                else:
                    miss_latencies.append(res.latency_ms)

                if pair.is_paraphrase:
                    if res.hit:
                        if res.entry is not None and res.entry.normalized == normalize_math_text(pair.base_question):
                            tp += 1
                        else:
                            wrong_entry_hits += 1
                            fn += 1
                    else:
                        fn += 1
                else:
                    if res.hit:
                        fp += 1
                    else:
                        tn += 1

            n_para = tp + fn
            n_adv = fp + tn
            true_hit_rate = (tp / n_para) if n_para > 0 else None
            false_hit_rate = (fp / n_adv) if n_adv > 0 else None
            precision = (tp / (tp + fp)) if (tp + fp) > 0 else None
            evaluated_hits = tp + wrong_entry_hits + fp
            correct_hit_precision = tp / evaluated_hits if evaluated_hits else None
            recall = (tp / n_para) if n_para > 0 else None
            if precision is not None and recall is not None:
                f1 = (
                    (2.0 * precision * recall / (precision + recall))
                    if (precision + recall) > 0.0
                    else 0.0
                )
            else:
                f1 = None

            row = ThresholdEvalRow(
                theta=theta,
                require_same_numbers=req_same,
                cache_size=len(cache),
                total_queries=len(coerced_pairs),
                n_paraphrase=n_para,
                n_adversarial=n_adv,
                tp=tp,
                fp=fp,
                tn=tn,
                fn=fn,
                true_hit_rate=true_hit_rate,
                false_hit_rate=false_hit_rate,
                precision=precision,
                recall=recall,
                f1=f1,
                number_mismatch_rejections=cache.number_mismatch_rejections,
                wrong_entry_hits=wrong_entry_hits,
                hit_latency_ms_p50=_percentile_ms(hit_latencies, 50.0),
                hit_latency_ms_p95=_percentile_ms(hit_latencies, 95.0),
                miss_latency_ms_p50=_percentile_ms(miss_latencies, 50.0),
                miss_latency_ms_p95=_percentile_ms(miss_latencies, 95.0),
                evaluation_protocol=EVALUATION_PROTOCOL,
                correct_entry_hits=tp,
                false_hits=fp,
                misses=len(miss_latencies),
                evaluated_hits=evaluated_hits,
                correct_hit_precision_denominator=evaluated_hits,
                correct_hit_precision=correct_hit_precision,
            )
            rows.append(asdict(row))

    return rows


def plot_cache_theta_tradeoff(
    rows: Sequence[Mapping[str, Any]],
    output_path: str | Path,
) -> Path:
    """Plot true-hit vs false-hit rates and latencies across theta for both modes."""
    df = pd.DataFrame(list(rows))
    if df.empty:
        raise ValueError("Cannot plot empty evaluation rows")

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    fig, (ax_rate, ax_lat) = plt.subplots(1, 2, figsize=(12, 4.8))

    styles = {
        True: {"color": "#1f77b4", "label_suffix": "require_same_numbers=True"},
        False: {"color": "#d62728", "label_suffix": "require_same_numbers=False"},
    }

    for req_same in (True, False):
        sub = df[df["require_same_numbers"] == req_same].sort_values("theta")
        if sub.empty:
            continue
        st = styles[req_same]
        ax_rate.plot(
            sub["theta"],
            sub["true_hit_rate"],
            marker="o",
            linestyle="-",
            color=st["color"],
            label=f"True Hit ({st['label_suffix']})",
        )
        ax_rate.plot(
            sub["theta"],
            sub["false_hit_rate"],
            marker="x",
            linestyle="--",
            color=st["color"],
            label=f"False Hit ({st['label_suffix']})",
        )

    ax_rate.set_title("Semantic Cache: True-Hit vs False-Hit Rate")
    ax_rate.set_xlabel("Cosine threshold θ")
    ax_rate.set_ylabel("Rate")
    ax_rate.set_ylim(-0.04, 1.04)
    ax_rate.grid(True, alpha=0.3)
    ax_rate.legend(fontsize=8, loc="best")

    sub_true = df[df["require_same_numbers"] == True].sort_values("theta")  # noqa: E712
    lat_df = sub_true if not sub_true.empty else df.sort_values("theta")
    if lat_df["hit_latency_ms_p50"].notna().any():
        ax_lat.plot(
            lat_df["theta"],
            lat_df["hit_latency_ms_p50"],
            marker="o",
            linestyle="-",
            color="#2ca02c",
            label="Hit latency p50 (ms)",
        )
        ax_lat.plot(
            lat_df["theta"],
            lat_df["hit_latency_ms_p95"],
            marker="o",
            linestyle=":",
            color="#2ca02c",
            label="Hit latency p95 (ms)",
        )
    if lat_df["miss_latency_ms_p50"].notna().any():
        ax_lat.plot(
            lat_df["theta"],
            lat_df["miss_latency_ms_p50"],
            marker="s",
            linestyle="-",
            color="#9467bd",
            label="Miss latency p50 (ms)",
        )
        ax_lat.plot(
            lat_df["theta"],
            lat_df["miss_latency_ms_p95"],
            marker="s",
            linestyle=":",
            color="#9467bd",
            label="Miss latency p95 (ms)",
        )

    ax_lat.set_title("Lookup Latency (p50 / p95; require_same_numbers=True)")
    ax_lat.set_xlabel("Cosine threshold θ")
    ax_lat.set_ylabel("Latency (ms)")
    ax_lat.grid(True, alpha=0.3)
    ax_lat.legend(fontsize=8, loc="best")

    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def save_cache_eval_outputs(
    rows: Sequence[Mapping[str, Any]],
    output_dir: str | Path,
    *,
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Path]:
    """Write JSON, CSV, and ``cache_theta_tradeoff.png`` into ``output_dir``."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    json_path = out_dir / "cache_eval_results.json"
    csv_path = out_dir / "cache_eval_results.csv"
    plot_path = out_dir / "cache_theta_tradeoff.png"

    payload = {
        "metadata": {
            **dict(metadata or {}),
            "evaluation_protocol": EVALUATION_PROTOCOL,
            "metric_definitions": dict(METRIC_DEFINITIONS),
        },
        "rows": list(rows),
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    df = pd.DataFrame(list(rows))
    df.to_csv(csv_path, index=False)

    plot_cache_theta_tradeoff(rows, plot_path)

    return {
        "json": json_path,
        "csv": csv_path,
        "plot": plot_path,
    }


def _parse_thresholds(raw: str) -> list[float]:
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    if not parts:
        raise ValueError("thresholds must not be empty")
    return [float(p) for p in parts]


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Offline SemanticCache cosine threshold sweep and latency evaluator."
    )
    source_group = parser.add_mutually_exclusive_group(required=True)
    source_group.add_argument(
        "--input",
        type=Path,
        help="Path to JSONL file with base_question, query_question, is_paraphrase, embeddings.",
    )
    source_group.add_argument(
        "--synthetic-demo",
        action="store_true",
        help="Run on deterministic offline synthetic math pairs.",
    )
    parser.add_argument(
        "--n-pairs",
        type=int,
        default=100,
        help="Number of base problems for --synthetic-demo (default: 100).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for --synthetic-demo (default: 42).",
    )
    parser.add_argument(
        "--thresholds",
        type=str,
        default=",".join(f"{t:.2f}" for t in DEFAULT_THRESHOLDS),
        help="Comma-separated cosine thresholds theta in [0, 1].",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/processed/cache_eval"),
        help="Directory to write JSON, CSV, and cache_theta_tradeoff.png.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    thresholds = _parse_thresholds(args.thresholds)
    if args.synthetic_demo:
        pairs = generate_synthetic_pairs(n_pairs=args.n_pairs, seed=args.seed)
        meta: dict[str, Any] = {
            "mode": "synthetic-demo",
            "n_pairs": args.n_pairs,
            "seed": args.seed,
            "thresholds": thresholds,
        }
    else:
        pairs = load_cache_eval_pairs(args.input)
        meta = {
            "mode": "jsonl",
            "input_path": str(args.input),
            "n_query_pairs": len(pairs),
            "thresholds": thresholds,
        }

    rows = evaluate_cache_thresholds(pairs, thresholds=thresholds)
    paths = save_cache_eval_outputs(rows, args.output_dir, metadata=meta)
    print(
        json.dumps(
            {
                "rows": len(rows),
                "json": str(paths["json"]),
                "csv": str(paths["csv"]),
                "plot": str(paths["plot"]),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
