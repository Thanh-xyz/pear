"""Lấy mẫu bộ MATH (Hendrycks) theo level và dịch đề sang tiếng Việt bằng Gemini Flash.

Chạy:
    python -m scripts.translate_math --dry-run      # xem số câu & ước tính chi phí
    python -m scripts.translate_math --limit 20     # dịch thử 20 câu, kiểm tra chất lượng
    python -m scripts.translate_math                # dịch toàn bộ (chạy tiếp được nếu bị ngắt)

Kết quả: thư mục version có batch.json và responses.jsonl. Bản dịch mặc định
not_reviewed; build chỉ nhập khi có review accept khớp source/translation hash.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import random
from concurrent.futures import ThreadPoolExecutor, as_completed

import yaml

from src.data_adapters import normalize_row
from src.data_sources import ROOT, read_snapshot_frame, verify_snapshot
from src.io_utils import append_jsonl
from src.math_translation import TranslationError, create_batch, load_batch, make_translation, read_records, validate_records
from src.prompts import TRANSLATE_SYSTEM
from src.reporting import new_report_run

SUBJECTS = ["algebra", "counting_and_probability", "geometry", "intermediate_algebra",
            "number_theory", "prealgebra", "precalculus"]


def sample_math(cfg: dict, seed: int, *, raw_root: str | Path | None = None) -> list[dict]:
    """Select only text/boxed rows from the verified pinned English snapshot.

    This function is offline and does not load credentials or create translations.
    The hash binds any later translation to its original normalized source row.
    """
    base = Path(raw_root or ROOT / "data/raw")
    if not base.is_absolute():
        base = ROOT / base
    snapshot = base / "math_vi" / cfg["revision"]
    integrity = verify_snapshot(snapshot, source="math_vi", cfg=cfg)
    if integrity["status"] != "PASS":
        raise ValueError("MATH snapshot failed integrity verification")
    pool = {lv: [] for lv in cfg["levels"]}
    for subj in cfg.get("snapshot_configs", SUBJECTS):
        frame = read_snapshot_frame(snapshot, subj, "train", verify=False)
        for raw in frame.to_dict(orient="records"):
            row = normalize_row("math_vi", raw, manifest_sha256=integrity["manifest_sha256"])
            lv = row["level"]
            if lv not in pool or row["status"] != "deferred":
                continue
            pool[lv].append(dict(id=row["id"], problem_en=row["question"], gold=row["gold"],
                                 level=lv, type=raw.get("type"), source_revision=row["source_revision"],
                                 source_config=subj, original_split=row["original_split"],
                                 raw_row_index=row["raw_row_index"], raw_id=row["raw_id"],
                                 manifest_sha256=row["manifest_sha256"],
                                 source_content_sha256=row["content_sha256"], review_status="not_reviewed"))
    rng = random.Random(seed)
    per_level, remainder = divmod(cfg["n"], len(cfg["levels"]))
    out = []
    for index, items in enumerate(pool.values()):
        out.extend(rng.sample(items, min(per_level + (index < remainder), len(items))))
    return out


def main(argv=None) -> int:
    dcfg = yaml.safe_load((ROOT / "configs/data.yaml").read_text(encoding="utf-8"))
    cfg = dcfg["sources"]["math_vi"]
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--output-dir", type=Path, default=None, help="Versioned batch directory; exact-hash resume only")
    ap.add_argument("--prepare-only", action="store_true", help="Save representative batch manifest without loading keys/API")
    ap.add_argument("--max-retries", type=int, default=0, help="Bound API attempts; default zero retries")
    ap.add_argument("--model", help="Explicit translator-only override; routing tiers are unchanged")
    ap.add_argument("--thinking-level", choices=["low", "medium", "high", "minimal"])
    ap.add_argument("--max-output-tokens", type=int)
    ap.add_argument("--request-timeout", type=float, help="Bound each live request in seconds")
    args = ap.parse_args(argv)
    if args.workers is not None and args.workers < 1 or args.max_retries < 0:
        ap.error("workers must be positive and retries nonnegative")
    if args.request_timeout is not None and args.request_timeout <= 0 or args.max_output_tokens is not None and args.max_output_tokens <= 0:
        ap.error("request timeout and output token limit must be positive")

    items = sample_math(cfg, dcfg["seed"], raw_root=dcfg.get("snapshots", {}).get("root"))
    models = yaml.safe_load((ROOT / "configs/models.yaml").read_text(encoding="utf-8"))
    tier = models["tiers"]["translator"]
    spec = {"provider": tier["provider"], "model": args.model or tier["model"],
            "temperature": models["generation"].get("temperature", 0.0),
            "max_output_tokens": args.max_output_tokens or tier.get("max_output_tokens", 1024),
            "thinking_budget": None if args.thinking_level else tier.get("thinking_budget"),
            "thinking_level": args.thinking_level or tier.get("thinking_level")}
    try:
        batch = create_batch(items, args.limit if args.limit is not None else len(items), spec, dcfg["seed"])
    except TranslationError as exc:
        ap.error(str(exc))
    directory = args.output_dir or ROOT / "data/interim/math-translations" / new_report_run("math-translation").run_id
    manifest_path = directory / "batch.json"
    out = directory / "responses.jsonl"
    if directory.exists():
        if not manifest_path.is_file() or load_batch(manifest_path) != batch:
            raise TranslationError("Existing batch differs from current source/prompt/model/selection; choose a new directory")
    latest = validate_records(batch, read_records(out))
    finished = {row_id for row_id, row in latest.items() if not row["response"].get("error")}
    todo = [row for row in batch["items"] if row["id"] not in finished]
    print(f"Pool: {len(items)} | batch: {len(batch['items'])} | đã dịch: {len(finished)} | cần dịch: {len(todo)}")

    if args.dry_run:
        chars = sum(len(r["problem_en"]) for r in todo)
        tok_in = chars / 3.5 + 120 * len(todo)        # ước lượng thô
        tok_out = chars / 3.0
        print(f"Ước tính thô ~{tok_in:,.0f} input + ~{tok_out:,.0f} output tokens; chi phí: unknown (giá chưa xác minh)")
        return 0

    if not manifest_path.exists():
        directory.mkdir(parents=True, exist_ok=False)
        with manifest_path.open("x", encoding="utf-8") as stream:
            json.dump(batch, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
    if args.prepare_only or not todo:
        print(f"Batch manifest: {manifest_path}; không gọi API")
        return 0

    from src.config import gemini_api_key
    from src.llm_client import get_client

    client = get_client("translator")
    client.max_retries = args.max_retries
    client.model = spec["model"]
    if args.request_timeout is not None:
        client.timeout = args.request_timeout
    workers = args.workers or tier.get("max_workers", 4)
    key = gemini_api_key()

    def work(r):
        resp = client.generate(r["problem_en"], system=TRANSLATE_SYSTEM, **{k: spec[k] for k in
            ("temperature", "max_output_tokens", "thinking_budget", "thinking_level")})
        response = resp.to_dict()
        response.setdefault("extra", {})["request_timeout_s"] = client.timeout
        if response.get("error") and key:
            response["error"] = response["error"].replace(key, "[REDACTED]")
        missing_usage = bool(response.get("error") or response.get("extra", {}).get("usage_missing"))
        if missing_usage:
            for field in ("input_tokens", "output_tokens", "thinking_tokens"):
                response[field] = None
        response["configured_cost_estimate_usd"] = None if missing_usage or spec["model"] != tier["model"] else response.get("cost_usd")
        response["cost_usd"], response["price_verification"] = None, "unknown"
        row = make_translation(r, response, batch)
        append_jsonl(out, row)
        return row

    completed, n_err = 0, 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        # Submit only one worker-sized wave. A failing smoke call never queues
        # the remaining 900 questions; every sent response remains resumable.
        for start in range(0, len(todo), workers):
            futs = [ex.submit(work, r) for r in todo[start:start + workers]]
            for f in as_completed(futs):
                row = f.result()
                completed += 1
                n_err += bool(row["response"].get("error"))
            if n_err:
                break
    print(f"Đã gọi: {completed} | lỗi: {n_err} | chi phí thực: unknown | file: {out}")
    if n_err:
        print("Dừng batch sau wave lỗi; kiểm log trước khi resume cùng manifest.")
    return 1 if n_err else 0


if __name__ == "__main__":
    raise SystemExit(main())
