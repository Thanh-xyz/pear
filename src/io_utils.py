"""Đọc/ghi JSONL an toàn, hỗ trợ chạy tiếp (resume)."""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Iterable, Iterator

_lock = threading.Lock()


def read_jsonl(path: str | Path) -> Iterator[dict]:
    path = Path(path)
    if not path.exists():
        return
    with open(path, encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                # dòng cuối có thể bị cắt khi tiến trình bị kill -> bỏ qua
                print(f"[warn] bỏ qua dòng JSON hỏng {path}:{line_no}")


def write_jsonl(path: str | Path, rows: Iterable[dict]) -> int:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += 1
    return n


def append_jsonl(path: str | Path, row: dict) -> None:
    """Ghi thêm 1 dòng, thread-safe, flush ngay để không mất kết quả khi bị ngắt."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(row, ensure_ascii=False) + "\n"
    with _lock:
        with open(path, "a", encoding="utf-8") as f:
            f.write(line)
            f.flush()


def done_ids(path: str | Path, ok_only: bool = True) -> set[str]:
    """Các id đã xử lý xong (bỏ qua các dòng có lỗi nếu ok_only)."""
    return {
        r["id"] for r in read_jsonl(path)
        if "id" in r and (not ok_only or not r.get("error"))
    }
