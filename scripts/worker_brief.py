"""CLI giao việc gọn cho coordinator DeepSeek HMS và worker OpenCode.

    .venv/bin/python scripts/worker_brief.py --task-id T1 --role qa_reviewer \
        --objective "rà src/worker_brief.py" --file src/worker_brief.py

    .venv/bin/python scripts/worker_brief.py --validate out/T1.json
    .venv/bin/python scripts/worker_brief.py --summarize out/

Giữ logic trong `src.worker_brief` để notebook/CLI dùng chung.
"""
from __future__ import annotations

from pathlib import Path
import sys


def main(argv: list[str] | None = None) -> int:
    """Nạp `src.worker_brief.main` khi thực chạy, không đổi `sys.path` lúc import wrapper."""
    root = Path(__file__).resolve().parent.parent
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from src.worker_brief import main as _main

    return _main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
