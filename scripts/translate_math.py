"""Lấy mẫu bộ MATH (Hendrycks) theo level và dịch đề sang tiếng Việt bằng Gemini Flash.

Chạy:
    python -m scripts.translate_math --dry-run      # xem số câu & ước tính chi phí
    python -m scripts.translate_math --limit 20     # dịch thử 20 câu, kiểm tra chất lượng
    python -m scripts.translate_math                # dịch toàn bộ (chạy tiếp được nếu bị ngắt)

Kết quả: data/interim/math_vi.jsonl  {id, question, problem_en, gold, level, type}
"""
from __future__ import annotations

import argparse
import random
from concurrent.futures import ThreadPoolExecutor, as_completed

from tqdm import tqdm

from src.answer_extract import last_boxed
from src.config import data_cfg, path, tier_cfg
from src.io_utils import append_jsonl, done_ids
from src.llm_client import get_client
from src.prompts import TRANSLATE_SYSTEM

SUBJECTS = ["algebra", "counting_and_probability", "geometry", "intermediate_algebra",
            "number_theory", "prealgebra", "precalculus"]


def sample_math(cfg: dict, seed: int) -> list[dict]:
    from datasets import load_dataset
    pool = {lv: [] for lv in cfg["levels"]}
    for subj in SUBJECTS:
        ds = load_dataset(cfg["hf_id"], subj, split="train")
        for i, r in enumerate(ds):
            try:
                lv = int(r["level"].split()[-1])
            except (ValueError, AttributeError):
                continue
            if lv not in pool or "[asy]" in r["problem"]:   # bỏ bài có hình vẽ Asymptote
                continue
            gold = last_boxed(r["solution"])
            if not gold:
                continue
            pool[lv].append(dict(id=f"math-{subj}-{i}", problem_en=r["problem"], gold=gold,
                                 level=lv, type=r["type"]))
    rng = random.Random(seed)
    per_level = cfg["n"] // len(cfg["levels"])
    out = []
    for lv, items in pool.items():
        out.extend(rng.sample(items, min(per_level, len(items))))
    return out


def main() -> None:
    dcfg = data_cfg()
    cfg = dcfg["sources"]["math_vi"]
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--workers", type=int, default=None)
    args = ap.parse_args()

    out = path(cfg["translated_file"])
    items = sample_math(cfg, dcfg["seed"])
    finished = done_ids(out)
    todo = [r for r in items if r["id"] not in finished][: args.limit]
    print(f"Mẫu: {len(items)} | đã dịch: {len(finished)} | cần dịch: {len(todo)}")

    if args.dry_run:
        t = tier_cfg("translator")
        chars = sum(len(r["problem_en"]) for r in todo)
        tok_in = chars / 3.5 + 120 * len(todo)        # ước lượng thô
        tok_out = chars / 3.0
        cost = (tok_in * t["price_in"] + tok_out * t["price_out"]) / 1e6
        print(f"Ước tính ~{tok_in:,.0f} input + ~{tok_out:,.0f} output tokens ≈ ${cost:.3f}")
        return

    client = get_client("translator")
    workers = args.workers or tier_cfg("translator").get("max_workers", 4)

    def work(r):
        resp = client.generate(r["problem_en"], system=TRANSLATE_SYSTEM)
        row = {**r, "question": resp.text.strip(), "cost_usd": resp.cost_usd, "error": resp.error}
        append_jsonl(out, row)
        return resp

    total_cost, n_err = 0.0, 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(work, r) for r in todo]
        for f in tqdm(as_completed(futs), total=len(futs), desc="translate"):
            resp = f.result()
            total_cost += resp.cost_usd
            n_err += bool(resp.error)
    print(f"Xong. Lỗi: {n_err} | chi phí ≈ ${total_cost:.4f} | file: {out}")
    if n_err:
        print("Chạy lại lệnh để dịch tiếp các câu lỗi.")


if __name__ == "__main__":
    main()
