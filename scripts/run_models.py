"""Chạy một tầng model trên dataset, ghi log đầy đủ (text, token, latency, cost, đúng/sai).

Tuần 1 dùng để chạy thử (pilot); tuần 2 dùng để chạy toàn bộ và tạo nhãn.

Chạy:
    python -m scripts.run_models --tier flash --limit 30            # pilot 30 câu
    python -m scripts.run_models --tier local --split train         # chạy qua đêm
    python -m scripts.run_models --tier pro --summary-only          # chỉ xem thống kê

Ghi chú:
  - Kết quả ghi thêm (append) vào data/responses/<tier>.jsonl -> Ctrl+C rồi chạy lại sẽ tiếp tục.
  - Câu bị lỗi API sẽ được thử lại ở lần chạy sau. Khi đọc log, lấy dòng KHÔNG lỗi cuối cùng của mỗi id.
"""
from __future__ import annotations

import argparse
import random
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

from tqdm import tqdm

from src.answer_extract import grade
from src.config import data_cfg, path, tier_cfg
from src.io_utils import append_jsonl, done_ids, read_jsonl
from src.llm_client import get_client
from src.prompts import SYSTEM_SOLVER, solver_prompt


def latest_ok(rows) -> dict[str, dict]:
    out = {}
    for r in rows:
        if not r.get("error"):
            out[r["id"]] = r
    return out


def summarize(resp_file) -> None:
    rows = list(latest_ok(read_jsonl(resp_file)).values())
    if not rows:
        print("Chưa có kết quả.")
        return
    agg = defaultdict(lambda: [0, 0, 0.0, 0.0, 0])   # n, correct, cost, latency, no_pred
    for r in rows:
        for key in (r["source"], "ALL"):
            a = agg[key]
            a[0] += 1
            a[1] += bool(r["correct"])
            a[2] += r["cost_usd"]
            a[3] += r["latency_s"]
            a[4] += r["pred"] is None
    print(f"\n{resp_file}")
    print(f"{'source':<10}{'n':>6}{'acc':>8}{'no_pred':>9}{'cost($)':>10}{'lat_avg(s)':>12}")
    for k in sorted(agg, key=lambda k: (k == "ALL", k)):
        n, c, cost, lat, nop = agg[k]
        print(f"{k:<10}{n:>6}{c / n:>8.3f}{nop:>9}{cost:>10.4f}{lat / n:>12.2f}")


def main() -> None:
    dcfg = data_cfg()
    ap = argparse.ArgumentParser()
    ap.add_argument("--tier", required=True)
    ap.add_argument("--split", default="all", choices=["train", "val", "test", "all"])
    ap.add_argument("--sources", nargs="+", default=None)
    ap.add_argument("--limit", type=int, default=None, help="số câu tối đa (lấy ngẫu nhiên, cân bằng nguồn)")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--data", default=dcfg["paths"]["processed"])
    ap.add_argument("--summary-only", action="store_true")
    args = ap.parse_args()

    out = path(dcfg["paths"]["responses_dir"]) / f"{args.tier}.jsonl"
    if args.summary_only:
        summarize(out)
        return

    items = [r for r in read_jsonl(path(args.data))
             if (args.split == "all" or r["split"] == args.split)
             and (not args.sources or r["source"] in args.sources)]
    if not items:
        raise SystemExit(f"Không có dữ liệu ở {args.data}. Chạy `python -m scripts.build_dataset` trước.")
    finished = done_ids(out)
    todo = [r for r in items if r["id"] not in finished]
    if args.limit and todo:
        # lấy xen kẽ giữa các nguồn để pilot nhỏ vẫn đủ đại diện
        rng = random.Random(dcfg["seed"])
        by_src = defaultdict(list)
        for r in todo:
            by_src[r["source"]].append(r)
        for v in by_src.values():
            rng.shuffle(v)
        mixed = [r for group in zip(*by_src.values()) for r in group] + \
                [r for v in by_src.values() for r in v[min(map(len, by_src.values())):]]
        todo = mixed[: args.limit]
    print(f"Tier={args.tier} | tổng {len(items)} | đã xong {len(finished)} | chạy {len(todo)}")

    client = get_client(args.tier)
    workers = args.workers or tier_cfg(args.tier).get("max_workers", 1)

    def work(item):
        resp = client.generate(solver_prompt(item["question"], item["answer_type"]), system=SYSTEM_SOLVER)
        pred, correct = (None, False) if resp.error else grade(resp.text, item["gold"], item["answer_type"])
        row = {
            "id": item["id"], "source": item["source"], "split": item["split"],
            "answer_type": item["answer_type"], "gold": item["gold"], "pred": pred, "correct": correct,
            **resp.to_dict(), "ts": time.time(),
        }
        append_jsonl(out, row)
        return row

    n_ok = n_err = 0
    try:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(work, it) for it in todo]
            bar = tqdm(as_completed(futs), total=len(futs), desc=args.tier)
            for f in bar:
                row = f.result()
                n_err += bool(row["error"])
                n_ok += bool(row["correct"])
                bar.set_postfix(correct=n_ok, err=n_err)
    except KeyboardInterrupt:
        print("\nĐã dừng. Kết quả đã lưu, chạy lại để tiếp tục.")
    summarize(out)


if __name__ == "__main__":
    main()
