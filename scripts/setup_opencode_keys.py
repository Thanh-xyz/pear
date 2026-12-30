#!/usr/bin/env python3
"""Nhân bản provider XingchiAPI trong cấu hình OpenCode toàn cục.

Mỗi key bổ sung nằm trong một file riêng, ví dụ:

    ~/.config/opencode/xingchiapiN.env   -> provider "workerN"  (N = 1..12)

XingchiAPI key 1 dùng file ``xingchiapi.env`` sẵn có; key N>1 dùng
``xingchiapiN.env``. Mỗi file một dòng API key, chmod 600.

File key phải chứa **đúng một dòng** là API key (không có tiền tố ``KEY=``),
vì OpenCode dùng cú pháp ``{file:...}`` để nhúng nguyên nội dung file.

Script idempotent: chạy lại bao nhiêu lần cũng được; chỉ thêm provider còn
thiếu, không sửa provider đã có, luôn backup trước khi ghi.

Cách dùng:
    .venv/bin/python scripts/setup_opencode_keys.py --dry-run
    .venv/bin/python scripts/setup_opencode_keys.py

Provider gốc để nhân bản là ``codex`` trong khối ``providers`` (cùng package
``@opencode/ai/providers/openai-compatible/responses`` mà dự án đang dùng).
Sau khi thêm provider, gán agent trong .opencode/opencode.json sang
``worker2/...`` hay ``worker3/...`` để 3 worker chạy song song trên 3 key.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
from datetime import datetime
from pathlib import Path
import sys

DEFAULT_CONFIG = Path.home() / ".config" / "opencode" / "opencode.json"
DEFAULT_PROJECT_CONFIG = Path(__file__).resolve().parent.parent / ".opencode" / "opencode.json"

# Chia 3 worker song song đều trên 3 key; reviewer giữ key 1 để độc lập với writer.
AGENT_PROVIDER_MAP = {
    "data_engineer": "worker2",
    "source_curator": "worker2",
    "notebook_analyst": "worker3",
    "model_engineer": "worker3",
    "math_reviewer": "worker4",
    "qa_reviewer": "worker5",
    "research_reader": "worker6",
    "report_writer": "worker1",
}
KEY_DIR = Path.home() / ".config" / "opencode"
BASE_PROVIDER = "codex"
BASE_KEY_FILE = "xingchiapi.env"


def key_file(idx: int, key_dir: Path) -> Path:
    name = BASE_KEY_FILE if idx == 1 else f"xingchiapi{idx}.env"
    return key_dir / name


def provider_id(idx: int) -> str:
    return f"worker{idx}"


def read_key_state(path: Path) -> tuple[bool, bool]:
    """Trả (file tồn tại, có nội dung). Không bao giờ đọc/in giá trị key."""
    if not path.is_file():
        return False, False
    return True, bool(path.read_text(encoding="utf-8").strip())


def provider_block(idx: int, base: dict, key_dir: Path) -> dict:
    clone = copy.deepcopy(base)
    clone["name"] = f"Worker {idx}"
    settings = clone.setdefault("settings", {})
    settings["baseURL"] = "https://api.xingchiapi.com/v1"
    settings["apiKey"] = "{file:~/.config/opencode/" + key_file(idx, key_dir).name + "}"
    return clone


def assign_agents(project_config: Path, providers: dict, dry_run: bool) -> None:
    """Chuyển model của agent sang provider mới, giữ nguyên tên model và variant."""
    if not project_config.is_file():
        print(f"SKIP gán agent: không thấy {project_config}")
        return
    data = json.loads(project_config.read_text(encoding="utf-8"))
    agents = data.get("agents") or data.get("agent") or {}
    updates: dict[str, str] = {}
    for agent, pid in AGENT_PROVIDER_MAP.items():
        if pid not in providers:
            print(f"SKIP agent {agent}: chưa có provider {pid}")
            continue
        spec = agents.get(agent)
        if not isinstance(spec, dict):
            print(f"SKIP agent {agent}: không có trong config dự án")
            continue
        model = str(spec.get("model", ""))
        if "/" not in model:
            print(f"SKIP agent {agent}: model hiện tại không đúng dạng provider/model ({model!r})")
            continue
        want = f"{pid}/{model.split('/', 1)[1]}"
        if model == want:
            print(f"OK   agent {agent}: đã dùng {want}")
            continue
        spec["model"] = want
        updates[agent] = f"{model} -> {want}"
    if not updates:
        return
    for agent, line in updates.items():
        print(f"SET  agent {agent}: {line}")
    if dry_run:
        print("DRY-RUN: không ghi config dự án")
        return
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = project_config.with_name(f"{project_config.name}.bak.{stamp}")
    backup.write_text(project_config.read_text(encoding="utf-8"), encoding="utf-8")
    project_config.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Đã ghi {project_config} (backup: {backup.name})")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--key-dir", type=Path, default=KEY_DIR)
    parser.add_argument("--max-keys", type=int, default=12, help="số key tối đa muốn khai báo")
    parser.add_argument("--dry-run", action="store_true", help="chỉ in việc sẽ làm, không ghi file")
    parser.add_argument(
        "--assign-project",
        type=Path,
        default=DEFAULT_PROJECT_CONFIG,
        help="gán agent trong config dự án sang provider mới (bỏ trống để tắt)",
    )
    parser.add_argument("--no-assign", action="store_true", help="chỉ khai báo provider, không đụng config dự án")
    args = parser.parse_args(argv)

    if not args.config.is_file():
        print(f"FAIL không thấy config: {args.config}")
        return 2

    data = json.loads(args.config.read_text(encoding="utf-8"))
    providers = data.get("providers")
    if not isinstance(providers, dict):
        print("FAIL config không có khối 'providers'")
        return 2
    base_key = next(
        (k for k in [BASE_PROVIDER] + [f"worker{i}" for i in range(1, args.max_keys + 1)] if k in providers),
        None,
    )
    if base_key is None:
        print(f"FAIL không thấy provider gốc '{BASE_PROVIDER}'")
        return 2

    base = providers[base_key]
    changed = False
    report: list[str] = []

    for idx in range(1, args.max_keys + 1):
        pid = provider_id(idx)
        path = key_file(idx, args.key_dir)
        exists, has_content = read_key_state(path)
        state = "có key" if has_content else ("file rỗng" if exists else "chưa có file")
        if not has_content:
            report.append(f"SKIP {pid:8s} <- {path.name} ({state})")
            continue
        if pid in providers:
            report.append(f"OK   {pid:8s} <- {path.name} (đã khai báo, giữ nguyên)")
            continue
        providers[pid] = provider_block(idx, base, args.key_dir)
        changed = True
        report.append(f"ADD  {pid:8s} <- {path.name} ({state})")

    for line in report:
        print(line)

    if args.dry_run:
        print("DRY-RUN: không ghi gì")
        return 0
    if not changed:
        print("Không có thay đổi cần ghi.")
        return 0

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = args.config.with_name(f"{args.config.name}.bak.{stamp}")
    backup.write_text(args.config.read_text(encoding="utf-8"), encoding="utf-8")
    args.config.write_text(json.dumps(data, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
    for idx in range(1, args.max_keys + 1):
        path = key_file(idx, args.key_dir)
        if path.is_file():
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
    print(f"Đã ghi {args.config} (backup: {backup.name})")

    if not args.no_assign:
        assign_agents(args.assign_project, providers, args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
