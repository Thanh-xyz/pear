"""Gộp các nguồn dữ liệu Toán tiếng Việt về một định dạng chung + chia train/val/test.

Chạy:
    python -m scripts.build_dataset                 # dùng configs/data.yaml
    python -m scripts.build_dataset --sources vigsm8k vimathqa   # chỉ một số nguồn

Định dạng mỗi dòng (data/processed/dataset.jsonl):
    {id, source, split, question, answer_type: mcq|number|expr, gold, level, explanation}
"""
from __future__ import annotations

import argparse
import ast
import random
import re
from collections import Counter, defaultdict

from src.answer_extract import parse_number
from src.config import data_cfg, path
from src.io_utils import read_jsonl, write_jsonl

LETTERS = "ABCD"


def _load_hf(hf_id: str, split: str, config: str | None = None):
    from datasets import load_dataset
    return load_dataset(hf_id, name=config, split=split)


# ------------------------------------------------------------------ loaders
def load_vimathqa(cfg: dict) -> list[dict]:
    rows = []
    for split in cfg["splits"]:
        for i, r in enumerate(_load_hf(cfg["hf_id"], split)):
            try:
                choices = ast.literal_eval(r["choices"]) if isinstance(r["choices"], str) else list(r["choices"])
            except (ValueError, SyntaxError):
                continue
            choices = sorted(c.strip() for c in choices if c and c.strip()[:1] in LETTERS)
            gold = (r.get("right_choice") or "").strip()[:1]
            if gold not in LETTERS or len(choices) < 2:
                continue
            rows.append(dict(
                id=f"vimathqa-{split}-{i}", source="vimathqa",
                question=r["question"].strip() + "\n" + "\n".join(choices),
                answer_type="mcq", gold=gold, level=None,
                explanation=r.get("answer"),
            ))
    return rows


def load_vigsm8k(cfg: dict) -> list[dict]:
    rows = []
    for split in cfg["splits"]:
        for i, r in enumerate(_load_hf(cfg["hf_id"], split)):
            gold = str(r["answer"]).strip()
            if parse_number(gold) is None:
                continue
            rows.append(dict(
                id=f"vigsm8k-{split}-{r.get('index', i)}", source="vigsm8k",
                question=r["question"].strip(), answer_type="number", gold=gold,
                level=None, explanation=r.get("explanation"),
            ))
    return rows


_FIGURE_HINT = re.compile(r"hình\s*vẽ|như\s*hình|hình\s*bên|đồ\s*thị\s*(?:như|ở)\s*hình", re.IGNORECASE)


def load_vnhsge(cfg: dict) -> list[dict]:
    from datasets import Image
    rows = []
    for split in cfg["splits"]:
        ds = _load_hf(cfg["hf_id"], split, cfg.get("config"))
        for col in ("image_question", "image_answer"):
            if col in ds.column_names:
                ds = ds.cast_column(col, Image(decode=False))
        for r in ds:
            if r.get("image_question") is not None:      # bỏ câu có hình (model text-only)
                continue
            q = re.sub(r"^\s*Câu\s*\d+\s*[).:]\s*", "", r["question"]).strip()
            if _FIGURE_HINT.search(q):
                continue
            gold = (r.get("choice") or "").strip().upper()[:1]
            if gold not in LETTERS:
                continue
            rows.append(dict(
                id=f"vnhsge-{r['id']}", source="vnhsge", question=q, answer_type="mcq",
                gold=gold, level=None, explanation=r.get("explanation"),
                year=r.get("year"),
            ))
    return rows


def load_math_vi(cfg: dict) -> list[dict]:
    f = path(cfg["translated_file"])
    rows = [dict(
        id=r["id"], source="math_vi", question=r["question"], answer_type="expr",
        gold=r["gold"], level=r.get("level"), explanation=None, math_type=r.get("type"),
    ) for r in read_jsonl(f) if r.get("question")]
    if not rows:
        print(f"[warn] chưa có {f} -> bỏ qua math_vi (chạy `python -m scripts.translate_math` trước)")
    return rows


LOADERS = {"vimathqa": load_vimathqa, "vigsm8k": load_vigsm8k,
           "vnhsge": load_vnhsge, "math_vi": load_math_vi}


# ------------------------------------------------------------------ main
def split_rows(rows: list[dict], ratios: dict, rng: random.Random) -> None:
    """Chia phân tầng theo nguồn (mỗi nguồn giữ cùng tỉ lệ train/val/test)."""
    by_src = defaultdict(list)
    for r in rows:
        by_src[r["source"]].append(r)
    for items in by_src.values():
        rng.shuffle(items)
        n = len(items)
        n_train = round(n * ratios["train"])
        n_val = round(n * ratios["val"])
        for k, r in enumerate(items):
            r["split"] = "train" if k < n_train else ("val" if k < n_train + n_val else "test")


def main() -> None:
    cfg = data_cfg()
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources", nargs="+", default=list(cfg["sources"]))
    ap.add_argument("--out", default=cfg["paths"]["processed"])
    args = ap.parse_args()

    rng = random.Random(cfg["seed"])
    all_rows, seen = [], set()
    for name in args.sources:
        scfg = cfg["sources"][name]
        print(f"==> {name}")
        rows = LOADERS[name](scfg)
        # khử trùng lặp theo nội dung câu hỏi
        uniq = []
        for r in rows:
            key = re.sub(r"\s+", " ", r["question"].lower())
            if key not in seen:
                seen.add(key)
                uniq.append(r)
        n = scfg.get("n")
        if n and len(uniq) > n:
            uniq = rng.sample(uniq, n)
        print(f"    {len(rows)} câu hợp lệ -> lấy {len(uniq)}")
        all_rows.extend(uniq)

    split_rows(all_rows, cfg["split"], rng)
    all_rows.sort(key=lambda r: (r["split"], r["source"], r["id"]))
    n = write_jsonl(path(args.out), all_rows)

    print(f"\nĐã ghi {n} câu -> {args.out}")
    table = Counter((r["source"], r["split"]) for r in all_rows)
    srcs = sorted({s for s, _ in table})
    print(f"{'source':<10}{'train':>7}{'val':>7}{'test':>7}")
    for s in srcs:
        print(f"{s:<10}" + "".join(f"{table[(s, sp)]:>7}" for sp in ("train", "val", "test")))


if __name__ == "__main__":
    main()
