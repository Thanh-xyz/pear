"""CLI for Antigravity Coordinator to inspect roles/skills, route requests, and run Codex-API workers."""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.worker_orchestrator import (  # noqa: E402
    TaskContract,
    WorkerConfig,
    build_catalog,
    route_request,
    run_worker_task,
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Antigravity Coordinator -> External Codex-API Worker CLI",
    )
    parser.add_argument(
        "--catalog",
        action="store_true",
        help="List all discovered worker roles (.codex/agents/) and workspace skills (.agents/skills/).",
    )
    parser.add_argument(
        "--check-config",
        action="store_true",
        help="Check presence of WORKER_* config in environment/.env (redacted, no live API call).",
    )
    parser.add_argument(
        "--route",
        type=str,
        default=None,
        help="Route a natural-language user request to recommended skills and worker roles (offline).",
    )
    parser.add_argument("--task-id", type=str, default=None, help="Unique task identifier.")
    parser.add_argument("--role", type=str, default=None, help="Worker role name from .codex/agents/.")
    parser.add_argument("--objective", type=str, default=None, help="Task objective/instructions.")
    parser.add_argument(
        "--objective-file",
        type=str,
        default=None,
        help="Path to a markdown/text file containing the task objective.",
    )
    parser.add_argument(
        "--read-only",
        action="store_true",
        default=None,
        help="Force read-only mode even for writer roles.",
    )
    parser.add_argument(
        "--allow-write",
        action="append",
        default=[],
        help="Workspace-relative file or directory path this worker is allowed to write (repeatable).",
    )
    parser.add_argument(
        "--context-file",
        action="append",
        default=[],
        help="Workspace-relative file to pre-load into the worker prompt (repeatable).",
    )
    parser.add_argument(
        "--allow-check-commands",
        action="store_true",
        help="Allow the worker to run allowlisted verification commands (pytest, unittest, git status).",
    )
    parser.add_argument("--max-turns", type=int, default=8, help="Maximum tool-calling turns.")
    parser.add_argument("--timeout", type=int, default=300, help="HTTP/CLI worker timeout in seconds.")
    parser.add_argument("--model", type=str, default=None, help="Optional model override.")
    parser.add_argument(
        "--backend",
        type=str,
        choices=["auto", "codex_exec", "http"],
        default=None,
        help="Execution backend: auto (prefers codex exec if installed), codex_exec, or http.",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=None,
        help="Directory to save redacted task_contract.json, result.json, and result.md.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    if args.catalog:
        print(json.dumps(build_catalog(ROOT), ensure_ascii=False, indent=2))
        return 0

    if args.check_config:
        cfg = WorkerConfig.load(root=ROOT)
        print(json.dumps(cfg.redacted_dict(), ensure_ascii=False, indent=2))
        return 0 if cfg.api_key and cfg.base_url and cfg.model else 2

    if args.route is not None:
        rec = route_request(args.route, root=ROOT)
        print(json.dumps(asdict(rec), ensure_ascii=False, indent=2))
        return 0

    if not args.role or not args.task_id:
        print(
            "ERROR: Provide --catalog, --check-config, --route, or (--task-id and --role).",
            file=sys.stderr,
        )
        return 2

    objective = args.objective or ""
    if args.objective_file:
        objective = Path(args.objective_file).read_text(encoding="utf-8")
    if not objective.strip():
        print("ERROR: Provide --objective or --objective-file.", file=sys.stderr)
        return 2

    contract = TaskContract(
        task_id=args.task_id,
        role=args.role,
        objective=objective,
        read_only=args.read_only,
        allowed_write_paths=args.allow_write,
        context_files=args.context_file,
        allow_check_commands=args.allow_check_commands,
        max_turns=args.max_turns,
        timeout_seconds=args.timeout,
        model_override=args.model,
        backend_override=args.backend,
        output_dir=args.output_dir,
    )
    result = run_worker_task(contract, root=ROOT)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
