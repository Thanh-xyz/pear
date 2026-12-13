"""Antigravity Coordinator -> External Codex-API Worker orchestrator.

Zero third-party dependencies (Python standard library only) so it works
consistently across both the Antigravity CLI runtime and project virtualenvs.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
import time
try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10 fallback
    import tomli as tomllib  # type: ignore[no-redef]
from typing import Any, Callable
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
TIMEZONE = ZoneInfo("Asia/Ho_Chi_Minh")

MAX_CONCURRENT_WORKERS = 3
READ_ONLY_ROLES = frozenset({"math_reviewer", "qa_reviewer", "research_reader"})
REVIEW_MODEL_ROLES = frozenset({"math_reviewer", "qa_reviewer"})

COORDINATOR_ONLY_PREFIXES = (
    ".codex",
    ".git",
    "docs/templates/weeks",
)
COORDINATOR_ONLY_FILES = frozenset(
    {
        "AGENTS.md",
        "docs/templates/README.md",
        "docs/templates/progress.md",
        "docs/templates/next-steps.md",
    }
)

FORBIDDEN_SECRET_NAMES = frozenset({".env", ".secrets", "auth.json"})
FORBIDDEN_ENV_PREFIX = ".env."

ALLOWED_CHECK_PREFIXES = (
    ("pytest",),
    ("python3", "-m", "pytest"),
    ("python", "-m", "pytest"),
    ("python3", "-m", "unittest"),
    ("python", "-m", "unittest"),
    ("python3", "-m", "scripts.check_agents"),
    ("python", "-m", "scripts.check_agents"),
    ("git", "status"),
    ("git", "diff", "--check"),
)

SECRET_PATTERN = re.compile(
    r"(sk-[A-Za-z0-9_-]{12,}|gsk_[A-Za-z0-9_-]{12,}|AIza[A-Za-z0-9_-]{20,}|Bearer\s+[A-Za-z0-9._-]{12,})"
)


def redact_secrets(text: str) -> str:
    """Mask credential-like literals before writing logs or artifacts."""
    return SECRET_PATTERN.sub("[REDACTED_SECRET]", text)


def parse_dotenv_file(env_path: Path) -> dict[str, str]:
    """Read key=value pairs from a .env file without mutating os.environ."""
    values: dict[str, str] = {}
    if not env_path.is_file():
        return values
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        values[key] = val
    return values


@dataclass(frozen=True)
class WorkerConfig:
    provider_name: str
    api_key: str
    base_url: str
    model_catalog_url: str
    model: str
    review_model: str
    wire_api: str
    headers: dict[str, str] = field(default_factory=dict)
    backend: str = "auto"
    codex_bin: str = ""
    reasoning_effort: str = "xhigh"

    @classmethod
    def load(
        cls,
        *,
        root: Path = ROOT,
        environ: dict[str, str] | None = None,
    ) -> "WorkerConfig":
        env_map = dict(os.environ if environ is None else environ)
        dotenv_map = parse_dotenv_file(Path(root) / ".env")

        def get_var(name: str, default: str = "") -> str:
            val = env_map.get(name)
            if val is not None and val != "":
                return val
            return dotenv_map.get(name, default)

        raw_headers = get_var("WORKER_HEADERS_JSON", "{}")
        headers: dict[str, str] = {}
        if raw_headers.strip():
            parsed = json.loads(raw_headers)
            if not isinstance(parsed, dict):
                raise ValueError("WORKER_HEADERS_JSON must be a JSON object")
            headers = {str(k): str(v) for k, v in parsed.items()}

        model = get_var("WORKER_MODEL", "")
        review_model = get_var("WORKER_REVIEW_MODEL", model)
        wire_api = get_var("WORKER_WIRE_API", "responses").strip().lower() or "responses"
        if wire_api not in {"responses", "chat_completions"}:
            raise ValueError(f"Unsupported WORKER_WIRE_API: {wire_api}")
        backend = get_var("WORKER_BACKEND", "auto").strip().lower() or "auto"
        if backend not in {"auto", "codex_exec", "http"}:
            raise ValueError(f"Unsupported WORKER_BACKEND: {backend}")
        codex_bin = get_var("WORKER_CODEX_BIN", "") or (shutil.which("codex") or "")
        reasoning_effort = get_var("WORKER_REASONING_EFFORT", "xhigh").strip() or "xhigh"

        return cls(
            provider_name=get_var("WORKER_PROVIDER_NAME", "OpenAI"),
            api_key=get_var("WORKER_API_KEY", ""),
            base_url=get_var("WORKER_BASE_URL", "").rstrip("/"),
            model_catalog_url=get_var("WORKER_MODEL_CATALOG_URL", ""),
            model=model,
            review_model=review_model,
            wire_api=wire_api,
            headers=headers,
            backend=backend,
            codex_bin=codex_bin,
            reasoning_effort=reasoning_effort,
        )

    def resolved_backend(self, override: str | None = None) -> str:
        choice = (override or self.backend or "auto").strip().lower()
        if choice == "auto":
            return "codex_exec" if self.codex_bin else "http"
        if choice not in {"codex_exec", "http"}:
            raise ValueError(f"Unsupported backend: {choice}")
        return choice

    def model_for_role(self, role: str, override: str | None = None) -> str:
        if override:
            return override
        if role in REVIEW_MODEL_ROLES and self.review_model:
            return self.review_model
        return self.model

    def redacted_dict(self) -> dict[str, Any]:
        safe_headers = {
            k: ("[REDACTED]" if "auth" in k.lower() or "key" in k.lower() or "token" in k.lower() else v)
            for k, v in self.headers.items()
        }
        return {
            "provider_name": self.provider_name,
            "api_key_loaded": bool(self.api_key),
            "base_url": self.base_url,
            "model_catalog_url": self.model_catalog_url,
            "model": self.model,
            "review_model": self.review_model,
            "wire_api": self.wire_api,
            "reasoning_effort": self.reasoning_effort,
            "backend": self.backend,
            "resolved_backend": self.resolved_backend(),
            "codex_bin": self.codex_bin or None,
            "headers": safe_headers,
        }


@dataclass(frozen=True)
class RoleSpec:
    name: str
    description: str
    instructions: str
    read_only_default: bool
    config_file: str


@dataclass(frozen=True)
class SkillSpec:
    name: str
    description: str
    path: str
    source: str


def discover_roles(root: Path = ROOT) -> dict[str, RoleSpec]:
    """Load all registered worker roles from .codex/config.toml and .codex/agents/*.toml."""
    codex_dir = Path(root) / ".codex"
    config_path = codex_dir / "config.toml"
    roles: dict[str, RoleSpec] = {}
    if not config_path.is_file():
        return roles

    cfg = tomllib.loads(config_path.read_text(encoding="utf-8"))
    agents_section = cfg.get("agents", {})
    for key, val in agents_section.items():
        if not isinstance(val, dict) or "config_file" not in val:
            continue
        role_path = (codex_dir / val["config_file"]).resolve()
        if not role_path.is_file():
            continue
        role_toml = tomllib.loads(role_path.read_text(encoding="utf-8"))
        role_name = str(role_toml.get("name", key))
        roles[role_name] = RoleSpec(
            name=role_name,
            description=str(role_toml.get("description", val.get("description", ""))),
            instructions=str(role_toml.get("developer_instructions", "")),
            read_only_default=role_name in READ_ONLY_ROLES,
            config_file=str(role_path.relative_to(Path(root).resolve())),
        )
    return roles


def _parse_frontmatter(md_text: str) -> dict[str, str]:
    lines = md_text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return {}
    result: dict[str, str] = {}
    current_key: str | None = None
    buf: list[str] = []

    def flush() -> None:
        if current_key is not None:
            result[current_key] = " ".join(part.strip() for part in buf if part.strip())

    for line in lines[1:end_idx]:
        if not line.startswith((" ", "\t")) and ":" in line:
            flush()
            k, v = line.split(":", 1)
            current_key = k.strip()
            v_clean = v.strip()
            buf = [] if v_clean in {">", ">-", "|", "|-"} else [v_clean.strip("'\"")]
        elif current_key is not None:
            buf.append(line.strip())
    flush()
    return result


def discover_skills(root: Path = ROOT) -> dict[str, SkillSpec]:
    """Discover workspace skills under .agents/skills/*/SKILL.md."""
    skills: dict[str, SkillSpec] = {}
    skills_root = Path(root) / ".agents" / "skills"
    if not skills_root.is_dir():
        return skills
    for skill_md in sorted(skills_root.glob("*/SKILL.md")):
        meta = _parse_frontmatter(skill_md.read_text(encoding="utf-8"))
        name = meta.get("name") or skill_md.parent.name
        skills[name] = SkillSpec(
            name=name,
            description=meta.get("description", ""),
            path=str(skill_md.relative_to(Path(root).resolve())),
            source="workspace",
        )
    return skills


def build_catalog(root: Path = ROOT) -> dict[str, Any]:
    roles = discover_roles(root)
    skills = discover_skills(root)
    return {
        "max_concurrent_workers": MAX_CONCURRENT_WORKERS,
        "roles": [
            {
                "name": r.name,
                "read_only_default": r.read_only_default,
                "description": r.description,
                "config_file": r.config_file,
            }
            for r in sorted(roles.values(), key=lambda x: x.name)
        ],
        "skills": [asdict(s) for s in sorted(skills.values(), key=lambda x: x.name)],
    }


@dataclass(frozen=True)
class RouteStep:
    role: str
    mode: str  # "read_only" | "writer"
    stage: int
    reason: str


@dataclass(frozen=True)
class RouteRecommendation:
    prompt: str
    execution_mode: str  # "coordinator_direct" | "delegate_workers"
    recommended_skills: list[str]
    steps: list[RouteStep]
    notes: list[str]


_INTENT_RULES: tuple[tuple[str, str, tuple[str, ...], str], ...] = (
    (
        "source_curator",
        "writer",
        (
            "hugging face",
            "huggingface",
            "dataset card",
            "manifest",
            "snapshot",
            "license",
            "revision",
            "nguồn dữ liệu",
            "tải dữ liệu",
            "fetch_data",
            "data_sources",
        ),
        "Xác minh nguồn, revision, license hoặc snapshot dữ liệu",
    ),
    (
        "data_engineer",
        "writer",
        (
            "pandas",
            "schema",
            "dedup",
            "trùng lặp",
            "split",
            "grouped split",
            "correction",
            "build_dataset",
            "audit_dataset",
            "data_quality",
            "pipeline dữ liệu",
            "làm sạch dữ liệu",
            "làm sạch",
        ),
        "Xử lý pipeline dữ liệu, schema, dedup hoặc grouped split",
    ),
    (
        "math_reviewer",
        "read_only",
        (
            "toán",
            "đề toán",
            "lời giải",
            "gold",
            "latex",
            "đáp án",
            "math",
            "chấm bài",
            "grader",
        ),
        "Kiểm toán học độc lập theo ID/hash (read-only)",
    ),
    (
        "model_engineer",
        "writer",
        (
            "api",
            "client",
            "prompt",
            "retry",
            "rate limit",
            "router",
            "inference",
            "usage",
            "cost",
            "parser",
            "collector",
            "launcher",
            "model",
            "worker",
        ),
        "Triển khai/sửa code client, prompt, parser, router hoặc collector",
    ),
    (
        "notebook_analyst",
        "writer",
        (
            "notebook",
            "ipynb",
            "biểu đồ",
            "chart",
            "plot",
            "trực quan",
            "eda",
            "bảng phân tích",
            "run all",
        ),
        "Phân tích, vẽ bảng/biểu đồ hoặc cập nhật & Run All notebook",
    ),
    (
        "research_reader",
        "read_only",
        (
            "paper",
            "routellm",
            "frugalgpt",
            "tài liệu api",
            "nghiên cứu",
            "research",
            "tham khảo",
            "so sánh bài báo",
        ),
        "Đọc tài liệu nguồn sơ cấp / paper và tổng hợp notes",
    ),
    (
        "qa_reviewer",
        "read_only",
        (
            "review",
            "qa",
            "kiểm tra bug",
            "rà bug",
            "bug",
            "regression",
            "leakage",
            "test gap",
            "nghiệm thu",
            "đối soát",
            "audit",
        ),
        "Kiểm chứng độc lập correctness/regression/test gaps (read-only)",
    ),
    (
        "report_writer",
        "writer",
        (
            "báo cáo",
            "report",
            "tổng hợp kết quả",
            "bàn giao",
        ),
        "Tổng hợp báo cáo có bằng chứng vào file riêng theo run-id",
    ),
)

_CUSTOMIZATION_KEYWORDS = (
    "skill",
    "rule",
    "hook",
    "plugin",
    "mcp",
    "antigravity",
    "tùy biến",
    "customization",
)


def route_request(prompt: str, *, root: Path = ROOT) -> RouteRecommendation:
    """Map a natural-language request to workspace skills and worker roles."""
    text = prompt.strip().lower()
    available_roles = discover_roles(root)
    available_skills = discover_skills(root)

    matched_skills: list[str] = []
    notes: list[str] = []

    if any(kw in text for kw in _CUSTOMIZATION_KEYWORDS):
        matched_skills.append("agy-customizations")

    # Dynamically match any workspace skill by name or keywords
    for skill in available_skills.values():
        if skill.name == "codex-worker-dispatch":
            continue
        if skill.name.lower() in text:
            matched_skills.append(skill.name)

    matched_roles: list[tuple[str, str, str]] = []
    for role, mode, keywords, reason in _INTENT_RULES:
        if role not in available_roles:
            continue
        if any(kw in text for kw in keywords):
            matched_roles.append((role, mode, reason))

    if not matched_roles:
        return RouteRecommendation(
            prompt=prompt,
            execution_mode="coordinator_direct",
            recommended_skills=sorted(set(matched_skills)),
            steps=[],
            notes=[
                "Yêu cầu không khớp tác vụ chuyên môn cần tách worker; Coordinator xử lý trực tiếp."
            ],
        )

    # Order into clean stages:
    # Stage 1: research/curator/data/model/math (can run parallel up to 3 if independent)
    # Stage 2: qa_reviewer (independent review after writers) & notebook_analyst
    # Stage 3: report_writer (summarizes verified artifacts)
    steps: list[RouteStep] = []
    has_writer = any(m == "writer" and r != "report_writer" for r, m, _ in matched_roles)
    selected_role_names = {r for r, _, _ in matched_roles}

    for role, mode, reason in matched_roles:
        if role == "report_writer":
            stage = 3
        elif role == "qa_reviewer":
            stage = 2 if has_writer else 1
        elif role == "notebook_analyst" and ("data_engineer" in selected_role_names or "model_engineer" in selected_role_names):
            stage = 2
        else:
            stage = 1
        steps.append(RouteStep(role=role, mode=mode, stage=stage, reason=reason))

    # Automatically add independent qa_reviewer if a code/data writer was matched and qa_reviewer wasn't explicitly mentioned
    if has_writer and "qa_reviewer" not in selected_role_names and "qa_reviewer" in available_roles:
        steps.append(
            RouteStep(
                role="qa_reviewer",
                mode="read_only",
                stage=2,
                reason="Tự động bổ sung review độc lập sau khi writer thay đổi code/dữ liệu",
            )
        )
        notes.append("Đã tự động ghép qa_reviewer (read-only) để nghiệm thu độc lập.")

    steps.sort(key=lambda s: (s.stage, s.role))
    if "codex-worker-dispatch" in available_skills or True:
        matched_skills.append("codex-worker-dispatch")

    if len(steps) > MAX_CONCURRENT_WORKERS:
        notes.append(
            f"Tổng số bước ({len(steps)}) vượt ngưỡng {MAX_CONCURRENT_WORKERS} worker song song; chạy theo stage và xếp hàng."
        )

    return RouteRecommendation(
        prompt=prompt,
        execution_mode="delegate_workers",
        recommended_skills=list(dict.fromkeys(matched_skills)),
        steps=steps,
        notes=notes,
    )


class PathGuard:
    """Enforce read/write boundaries and hard-block secret files."""

    def __init__(
        self,
        *,
        root: Path,
        read_only: bool,
        allowed_write_paths: list[str] | None = None,
    ) -> None:
        self.root = Path(root).resolve()
        self.read_only = read_only
        self.allowed_write_rel = [
            self._normalize_rel(p) for p in (allowed_write_paths or []) if p.strip()
        ]

    def _normalize_rel(self, rel_path: str) -> str:
        clean = rel_path.strip().replace("\\", "/").lstrip("./")
        return clean.rstrip("/")

    def _resolve_in_root(self, rel_path: str) -> tuple[Path, str]:
        candidate = (self.root / rel_path).resolve()
        try:
            rel = candidate.relative_to(self.root).as_posix()
        except ValueError as exc:
            raise PermissionError(f"Path outside workspace root is forbidden: {rel_path}") from exc
        return candidate, rel

    def _is_secret_path(self, rel: str) -> bool:
        parts = Path(rel).parts
        for part in parts:
            if part in FORBIDDEN_SECRET_NAMES:
                return True
            if part.startswith(FORBIDDEN_ENV_PREFIX) and part != ".env.example":
                return True
        return False

    def _is_coordinator_only(self, rel: str) -> bool:
        if rel in COORDINATOR_ONLY_FILES:
            return True
        for prefix in COORDINATOR_ONLY_PREFIXES:
            if rel == prefix or rel.startswith(prefix + "/"):
                return True
        return False

    def check_read(self, rel_path: str) -> Path:
        resolved, rel = self._resolve_in_root(rel_path)
        if self._is_secret_path(rel):
            raise PermissionError(f"Reading secret/credential path is forbidden: {rel}")
        return resolved

    def check_write(self, rel_path: str) -> Path:
        if self.read_only:
            raise PermissionError(f"Worker is read-only; write forbidden: {rel_path}")
        resolved, rel = self._resolve_in_root(rel_path)
        if self._is_secret_path(rel):
            raise PermissionError(f"Writing secret/credential path is forbidden: {rel}")
        if self._is_coordinator_only(rel):
            raise PermissionError(f"Writing coordinator-owned path is forbidden: {rel}")
        if not self.allowed_write_rel:
            raise PermissionError("No allowed_write_paths granted in task contract")
        allowed = any(
            rel == prefix or rel.startswith(prefix + "/")
            for prefix in self.allowed_write_rel
        )
        if not allowed:
            raise PermissionError(
                f"Path '{rel}' is outside allowed_write_paths: {self.allowed_write_rel}"
            )
        return resolved


def is_allowed_check_command(command: str) -> list[str]:
    """Validate and split a read-only/test check command without shell execution."""
    tokens = shlex.split(command)
    if not tokens:
        raise PermissionError("Empty check command is forbidden")
    forbidden_tokens = {";", "&&", "||", "|", ">", ">>", "<", "$(", "`"}
    for tok in tokens:
        if any(f in tok for f in forbidden_tokens):
            raise PermissionError(f"Shell operator forbidden in check command: {tok}")
        if ".env" in tok or ".secrets" in tok:
            raise PermissionError("Accessing secret files in check command is forbidden")
    for prefix in ALLOWED_CHECK_PREFIXES:
        if tuple(tokens[: len(prefix)]) == prefix:
            return tokens
    raise PermissionError(
        f"Command not in allowlist: {' '.join(tokens[:3])}. Allowed prefixes: pytest, unittest, scripts.check_agents, git status, git diff --check."
    )


def _build_tool_definitions(*, read_only: bool, allow_check_commands: bool) -> list[dict[str, Any]]:
    tools: list[dict[str, Any]] = [
        {
            "type": "function",
            "name": "read_file",
            "description": "Read lines from a UTF-8 text file inside the workspace (secrets are blocked).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Workspace-relative file path"},
                    "start_line": {"type": "integer", "default": 1},
                    "end_line": {"type": "integer", "default": 250},
                },
                "required": ["path"],
            },
        },
        {
            "type": "function",
            "name": "list_dir",
            "description": "List entries in a workspace-relative directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "default": "."},
                },
            },
        },
        {
            "type": "function",
            "name": "search_text",
            "description": "Search for a literal substring or regex inside a workspace-relative file or directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string"},
                    "path": {"type": "string", "default": "."},
                    "max_matches": {"type": "integer", "default": 30},
                },
                "required": ["pattern"],
            },
        },
    ]
    if not read_only:
        tools.extend(
            [
                {
                    "type": "function",
                    "name": "write_file",
                    "description": "Create or overwrite a file strictly within allowed_write_paths.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string"},
                            "content": {"type": "string"},
                        },
                        "required": ["path", "content"],
                    },
                },
                {
                    "type": "function",
                    "name": "edit_file",
                    "description": "Replace exact Target text with Replacement in a file within allowed_write_paths.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string"},
                            "target": {"type": "string"},
                            "replacement": {"type": "string"},
                        },
                        "required": ["path", "target", "replacement"],
                    },
                },
            ]
        )
    if allow_check_commands:
        tools.append(
            {
                "type": "function",
                "name": "run_check",
                "description": "Run an allowlisted verification command (pytest, unittest, scripts.check_agents, git status, git diff --check).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "command": {"type": "string"},
                    },
                    "required": ["command"],
                },
            }
        )
    return tools


class WorkerToolbox:
    """Executes guarded local tool calls for a worker."""

    def __init__(
        self,
        *,
        guard: PathGuard,
        allow_check_commands: bool = False,
        command_timeout: int = 60,
    ) -> None:
        self.guard = guard
        self.allow_check_commands = allow_check_commands
        self.command_timeout = command_timeout
        self.files_written: list[str] = []
        self.tool_log: list[dict[str, Any]] = []

    def execute(self, name: str, arguments: dict[str, Any]) -> str:
        status = "ok"
        try:
            if name == "read_file":
                output = self._read_file(
                    str(arguments["path"]),
                    int(arguments.get("start_line", 1)),
                    int(arguments.get("end_line", 250)),
                )
            elif name == "list_dir":
                output = self._list_dir(str(arguments.get("path", ".")))
            elif name == "search_text":
                output = self._search_text(
                    str(arguments["pattern"]),
                    str(arguments.get("path", ".")),
                    int(arguments.get("max_matches", 30)),
                )
            elif name == "write_file":
                output = self._write_file(str(arguments["path"]), str(arguments["content"]))
            elif name == "edit_file":
                output = self._edit_file(
                    str(arguments["path"]),
                    str(arguments["target"]),
                    str(arguments["replacement"]),
                )
            elif name == "run_check":
                if not self.allow_check_commands:
                    raise PermissionError("run_check is disabled for this task")
                output = self._run_check(str(arguments["command"]))
            else:
                raise ValueError(f"Unknown tool: {name}")
        except Exception as exc:  # noqa: BLE001
            status = "error"
            output = f"ERROR ({type(exc).__name__}): {redact_secrets(str(exc))}"

        self.tool_log.append(
            {
                "tool": name,
                "status": status,
                "path": arguments.get("path") if isinstance(arguments, dict) else None,
            }
        )
        return redact_secrets(output)

    def _read_file(self, path: str, start_line: int, end_line: int) -> str:
        resolved = self.guard.check_read(path)
        if not resolved.is_file():
            raise FileNotFoundError(f"File not found: {path}")
        lines = resolved.read_text(encoding="utf-8", errors="replace").splitlines()
        s = max(1, start_line)
        e = min(len(lines), max(s, end_line))
        numbered = [f"{idx}: {lines[idx - 1]}" for idx in range(s, e + 1)]
        header = f"File {path} (lines {s}-{e} of {len(lines)}):"
        return header + "\n" + "\n".join(numbered)

    def _list_dir(self, path: str) -> str:
        resolved = self.guard.check_read(path)
        if not resolved.is_dir():
            raise NotADirectoryError(f"Not a directory: {path}")
        entries = []
        for item in sorted(resolved.iterdir()):
            if item.name in FORBIDDEN_SECRET_NAMES or (
                item.name.startswith(FORBIDDEN_ENV_PREFIX) and item.name != ".env.example"
            ):
                continue
            suffix = "/" if item.is_dir() else ""
            entries.append(item.name + suffix)
        return "\n".join(entries[:200])

    def _search_text(self, pattern: str, path: str, max_matches: int) -> str:
        resolved = self.guard.check_read(path)
        regex = re.compile(pattern)
        matches: list[str] = []
        files = [resolved] if resolved.is_file() else sorted(resolved.rglob("*"))
        for fp in files:
            if not fp.is_file():
                continue
            rel = fp.relative_to(self.guard.root).as_posix()
            if self.guard._is_secret_path(rel) or rel.startswith(".git/"):
                continue
            try:
                content = fp.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            for idx, line in enumerate(content.splitlines(), start=1):
                if regex.search(line):
                    matches.append(f"{rel}:{idx}: {line.strip()[:200]}")
                    if len(matches) >= max_matches:
                        return "\n".join(matches)
        return "\n".join(matches) if matches else "No matches found."

    def _write_file(self, path: str, content: str) -> str:
        resolved = self.guard.check_write(path)
        resolved.parent.mkdir(parents=True, exist_ok=True)
        resolved.write_text(content, encoding="utf-8")
        rel = resolved.relative_to(self.guard.root).as_posix()
        if rel not in self.files_written:
            self.files_written.append(rel)
        return f"Wrote {len(content)} characters to {rel}."

    def _edit_file(self, path: str, target: str, replacement: str) -> str:
        resolved = self.guard.check_write(path)
        if not resolved.is_file():
            raise FileNotFoundError(f"File not found: {path}")
        original = resolved.read_text(encoding="utf-8")
        if target not in original:
            raise ValueError(f"Target text not found in {path}")
        updated = original.replace(target, replacement)
        resolved.write_text(updated, encoding="utf-8")
        rel = resolved.relative_to(self.guard.root).as_posix()
        if rel not in self.files_written:
            self.files_written.append(rel)
        return f"Updated {rel} successfully."

    def _run_check(self, command: str) -> str:
        tokens = is_allowed_check_command(command)
        proc = subprocess.run(
            tokens,
            cwd=str(self.guard.root),
            capture_output=True,
            text=True,
            timeout=self.command_timeout,
            check=False,
        )
        out = (proc.stdout + "\n" + proc.stderr).strip()
        return f"exit_code={proc.returncode}\n{out[:4000]}"


TransportFn = Callable[[str, dict[str, str], dict[str, Any], int], dict[str, Any]]


def default_http_transport(
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    timeout_seconds: int,
) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            body = resp.read().decode("utf-8")
            return json.loads(body)
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"HTTP {exc.code}: {redact_secrets(err_body)}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error: {redact_secrets(str(exc.reason))}") from exc


def _extract_usage(resp: dict[str, Any]) -> dict[str, int | None]:
    usage = resp.get("usage")
    if not isinstance(usage, dict):
        return {
            "input_tokens": None,
            "output_tokens": None,
            "reasoning_tokens": None,
            "total_tokens": None,
        }
    inp = usage.get("input_tokens", usage.get("prompt_tokens"))
    out = usage.get("output_tokens", usage.get("completion_tokens"))
    tot = usage.get("total_tokens")
    reasoning = None
    out_details = usage.get("output_tokens_details") or usage.get("completion_tokens_details")
    if isinstance(out_details, dict) and "reasoning_tokens" in out_details:
        reasoning = out_details.get("reasoning_tokens")
    return {
        "input_tokens": int(inp) if isinstance(inp, int) else None,
        "output_tokens": int(out) if isinstance(out, int) else None,
        "reasoning_tokens": int(reasoning) if isinstance(reasoning, int) else None,
        "total_tokens": int(tot) if isinstance(tot, int) else None,
    }


def _sum_usage(usages: list[dict[str, int | None]]) -> dict[str, int | None]:
    result: dict[str, int | None] = {}
    for key in ("input_tokens", "output_tokens", "reasoning_tokens", "total_tokens"):
        vals = [u[key] for u in usages if isinstance(u.get(key), int)]
        result[key] = sum(vals) if vals else None
    return result


def _parse_responses_output(resp: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    """Extract assistant text and function_call items from a Responses API payload."""
    texts: list[str] = []
    calls: list[dict[str, Any]] = []

    if isinstance(resp.get("output_text"), str) and resp["output_text"].strip():
        texts.append(resp["output_text"])

    for item in resp.get("output", []) or []:
        if not isinstance(item, dict):
            continue
        item_type = item.get("type")
        if item_type == "function_call":
            raw_args = item.get("arguments", "{}")
            args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
            calls.append(
                {
                    "call_id": item.get("call_id") or item.get("id") or "call_0",
                    "name": item.get("name", ""),
                    "arguments": args,
                }
            )
        elif item_type == "message":
            for part in item.get("content", []) or []:
                if isinstance(part, dict) and part.get("type") in {"output_text", "text"}:
                    txt = part.get("text")
                    if isinstance(txt, str) and txt:
                        texts.append(txt)

    # Deduplicate if output_text mirrored message content
    deduped = list(dict.fromkeys(texts))
    return "\n".join(deduped).strip(), calls


def _parse_chat_output(resp: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    choices = resp.get("choices") or []
    if not choices:
        return "", []
    msg = choices[0].get("message") or {}
    text = str(msg.get("content") or "").strip()
    calls: list[dict[str, Any]] = []
    for tc in msg.get("tool_calls") or []:
        fn = tc.get("function") or {}
        raw_args = fn.get("arguments", "{}")
        args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
        calls.append(
            {
                "call_id": tc.get("id") or "call_0",
                "name": fn.get("name", ""),
                "arguments": args,
            }
        )
    return text, calls


@dataclass
class TaskContract:
    task_id: str
    role: str
    objective: str
    read_only: bool | None = None
    allowed_write_paths: list[str] = field(default_factory=list)
    context_files: list[str] = field(default_factory=list)
    allow_check_commands: bool = False
    max_turns: int = 8
    timeout_seconds: int = 300
    model_override: str | None = None
    backend_override: str | None = None
    output_dir: str | None = None


def _toml_quote(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def render_codex_config_toml(cfg: WorkerConfig, *, model: str) -> str:
    """Render an ephemeral CODEX_HOME/config.toml from WorkerConfig (never written to repo)."""
    provider_id = re.sub(r"[^A-Za-z0-9_-]", "_", cfg.provider_name or "OpenAI")
    lines = [
        f"model_provider = {_toml_quote(provider_id)}",
        f"model = {_toml_quote(model)}",
        f"review_model = {_toml_quote(cfg.review_model or model)}",
        'approval_policy = "never"',
        f'model_reasoning_effort = {_toml_quote(cfg.reasoning_effort or os.environ.get("WORKER_REASONING_EFFORT", "xhigh"))}',
        "",
        "[features]",
        "code_mode = false",
        "",
        "[sandbox_workspace_write]",
        "network_access = false",
        "",
        f"[model_providers.{provider_id}]",
        f"name = {_toml_quote(cfg.provider_name or provider_id)}",
        f"base_url = {_toml_quote(cfg.base_url)}",
    ]
    if cfg.model_catalog_url:
        lines.append(f"model_catalog_url = {_toml_quote(cfg.model_catalog_url)}")
    lines.extend(
        [
            f"wire_api = {_toml_quote(cfg.wire_api)}",
            "requires_openai_auth = false",
            f"experimental_bearer_token = {_toml_quote(cfg.api_key)}",
        ]
    )
    if cfg.headers:
        pairs = ", ".join(
            f"{_toml_quote(k)} = {_toml_quote(v)}" for k, v in cfg.headers.items()
        )
        lines.append(f"http_headers = {{ {pairs} }}")
    lines.append("")
    return "\n".join(lines)


def _parse_codex_jsonl_events(stdout: str) -> tuple[str, dict[str, int | None], list[str]]:
    """Extract assistant text, usage totals, and errors from `codex exec --json` JSONL."""
    usages: list[dict[str, int | None]] = []
    texts: list[str] = []
    errors: list[str] = []

    for raw in stdout.splitlines():
        line = raw.strip()
        if not line or not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(ev, dict):
            continue
        ev_type = str(ev.get("type", ""))
        if isinstance(ev.get("usage"), dict):
            usages.append(_extract_usage(ev))
        elif isinstance(ev.get("token_usage"), dict):
            usages.append(_extract_usage({"usage": ev["token_usage"]}))
        if ev_type == "error" or ev.get("error"):
            err_obj = ev.get("error") or ev.get("message") or ev
            errors.append(str(err_obj))
        item = ev.get("item")
        if isinstance(item, dict) and item.get("type") in {"agent_message", "message"}:
            txt = item.get("text")
            if isinstance(txt, str) and txt.strip():
                texts.append(txt.strip())

    final_text = texts[-1] if texts else ""
    return final_text, _sum_usage(usages), errors


SubprocessRunnerFn = Callable[..., subprocess.CompletedProcess[str]]


def _run_via_codex_exec(
    *,
    contract: TaskContract,
    role_spec: RoleSpec,
    guard: PathGuard,
    cfg: WorkerConfig,
    model: str,
    root_path: Path,
    user_prompt: str,
    runner: SubprocessRunnerFn = subprocess.run,
) -> dict[str, Any]:
    codex_bin = cfg.codex_bin or (shutil.which("codex") or "")
    if not codex_bin:
        raise FileNotFoundError(
            "codex CLI binary not found in PATH or WORKER_CODEX_BIN"
        )

    sandbox_mode = "read-only" if guard.read_only else "workspace-write"
    combined_prompt = (
        f"ROLE INSTRUCTIONS ({role_spec.name}):\n{role_spec.instructions.strip()}\n\n"
        f"{user_prompt}\n\n"
        "IMPORTANT: Do NOT read .env or .secrets. Do NOT edit files outside Allowed write paths. "
        "Do NOT modify coordinator-owned files (AGENTS.md, .codex/**, docs/templates/{README,progress,next-steps}.md, docs/templates/weeks/**)."
    )

    started = time.monotonic()
    status = "completed"
    error_message: str | None = None
    final_text = ""
    usage: dict[str, int | None] = {
        "input_tokens": None,
        "output_tokens": None,
        "reasoning_tokens": None,
        "total_tokens": None,
    }

    def _ephemeral_home_parent() -> str | None:
        sys_tmp = Path(tempfile.gettempdir()).resolve()
        for cand in (Path.home() / ".cache" / "codex-worker-homes",):
            try:
                resolved = cand.resolve()
                if resolved == sys_tmp or sys_tmp in resolved.parents:
                    continue
                resolved.mkdir(parents=True, exist_ok=True)
                return str(resolved)
            except OSError:
                continue
        return None

    with tempfile.TemporaryDirectory(prefix="codex-worker-", dir=_ephemeral_home_parent()) as tmp_dir:
        tmp_path = Path(tmp_dir)
        tmp_path.chmod(0o700)
        cfg_file = tmp_path / "config.toml"
        cfg_file.write_text(render_codex_config_toml(cfg, model=model), encoding="utf-8")
        cfg_file.chmod(0o600)
        last_msg_path = tmp_path / "last_message.md"

        cmd = [
            codex_bin,
            "exec",
            "--disable",
            "code_mode",
            "--model",
            model,
            "--sandbox",
            sandbox_mode,
            "-C",
            str(root_path),
            "--ephemeral",
            "--json",
            "-o",
            str(last_msg_path),
            "-",
        ]
        env = dict(os.environ)
        env["CODEX_HOME"] = str(tmp_path)

        try:
            proc = runner(
                cmd,
                input=combined_prompt,
                capture_output=True,
                text=True,
                timeout=contract.timeout_seconds,
                env=env,
                check=False,
            )
            parsed_text, usage, json_errors = _parse_codex_jsonl_events(proc.stdout or "")
            if last_msg_path.is_file():
                file_text = last_msg_path.read_text(encoding="utf-8", errors="replace").strip()
                final_text = file_text or parsed_text
            else:
                final_text = parsed_text

            if proc.returncode != 0:
                status = "failed"
                err_tail = (proc.stderr or "").strip() or "; ".join(json_errors) or (proc.stdout or "")[-500:]
                error_message = redact_secrets(f"codex exec exited {proc.returncode}: {err_tail[:800]}")
        except subprocess.TimeoutExpired as exc:
            status = "failed"
            out_tail = (exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or ""))[-600:]
            err_tail = (exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or ""))[-600:]
            error_message = redact_secrets(
                f"TimeoutExpired after {contract.timeout_seconds}s | stdout_tail={out_tail!r} | stderr_tail={err_tail!r}"
            )
        except Exception as exc:  # noqa: BLE001
            status = "failed"
            error_message = redact_secrets(f"{type(exc).__name__}: {exc}")

    elapsed = round(time.monotonic() - started, 3)
    return {
        "task_id": contract.task_id,
        "role": contract.role,
        "mode": "read_only" if guard.read_only else "writer",
        "backend": "codex_exec",
        "status": status,
        "model": model,
        "wire_api": cfg.wire_api,
        "turns_used": 1,
        "elapsed_seconds": elapsed,
        "usage": usage,
        "files_written": [],
        "tool_calls": [],
        "error": error_message,
        "final_text": redact_secrets(final_text),
        "config_redacted": cfg.redacted_dict(),
    }


def _build_initial_user_prompt(contract: TaskContract, guard: PathGuard) -> str:
    sections = [
        f"# Task Contract: {contract.task_id}",
        f"- Role: {contract.role}",
        f"- Mode: {'read_only' if guard.read_only else 'writer'}",
        f"- Allowed write paths: {guard.allowed_write_rel if not guard.read_only else 'NONE (read-only)'}",
        f"- Objective:\n{contract.objective}",
        (
            "- Required output format: Follow `docs/templates/forms/agent-result.md` "
            "(include PASS/WARN/BLOCKED, files read/written, evidence, findings/limits, "
            "and `templates_delta` for the coordinator)."
        ),
    ]
    if contract.context_files:
        sections.append("## Pre-loaded Context Files")
        for rel in contract.context_files:
            resolved = guard.check_read(rel)
            if resolved.is_file():
                text = resolved.read_text(encoding="utf-8", errors="replace")[:12000]
                sections.append(f"### {rel}\n```\n{text}\n```")
            else:
                sections.append(f"### {rel}\n(File not found)")
    return "\n\n".join(sections)


def run_worker_task(
    contract: TaskContract,
    *,
    root: Path = ROOT,
    config: WorkerConfig | None = None,
    transport: TransportFn = default_http_transport,
    subprocess_runner: SubprocessRunnerFn = subprocess.run,
) -> dict[str, Any]:
    """Execute one bounded worker task and persist redacted audit artifacts."""
    root_path = Path(root).resolve()
    roles = discover_roles(root_path)
    if contract.role not in roles:
        raise ValueError(f"Unknown worker role '{contract.role}'. Available: {sorted(roles)}")
    role_spec = roles[contract.role]

    cfg = config or WorkerConfig.load(root=root_path)
    if not cfg.api_key or not cfg.base_url:
        raise ValueError(
            "Missing WORKER_API_KEY or WORKER_BASE_URL in environment/.env"
        )

    read_only = (
        role_spec.read_only_default
        if contract.read_only is None
        else bool(contract.read_only)
    )
    if role_spec.name in {"math_reviewer", "qa_reviewer"}:
        read_only = True  # Reviewers are always hard read-only

    guard = PathGuard(
        root=root_path,
        read_only=read_only,
        allowed_write_paths=contract.allowed_write_paths,
    )
    model = cfg.model_for_role(contract.role, override=contract.model_override)
    if not model:
        raise ValueError("Missing WORKER_MODEL in environment/.env")

    user_prompt = _build_initial_user_prompt(contract, guard)
    backend = cfg.resolved_backend(override=contract.backend_override)

    if backend == "codex_exec":
        result = _run_via_codex_exec(
            contract=contract,
            role_spec=role_spec,
            guard=guard,
            cfg=cfg,
            model=model,
            root_path=root_path,
            user_prompt=user_prompt,
            runner=subprocess_runner,
        )
    else:
        toolbox = WorkerToolbox(
            guard=guard,
            allow_check_commands=contract.allow_check_commands,
            command_timeout=min(60, contract.timeout_seconds),
        )
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {cfg.api_key}",
            **cfg.headers,
        }
        tools = _build_tool_definitions(
            read_only=read_only,
            allow_check_commands=contract.allow_check_commands,
        )

        started = time.monotonic()
        usages: list[dict[str, int | None]] = []
        final_text = ""
        status = "completed"
        error_message: str | None = None
        turns_used = 0

        try:
            if cfg.wire_api == "responses":
                url = f"{cfg.base_url}/responses"
                prev_response_id: str | None = None
                next_input: Any = [{"role": "user", "content": user_prompt}]

                for turn in range(1, contract.max_turns + 1):
                    turns_used = turn
                    payload: dict[str, Any] = {
                        "model": model,
                        "instructions": role_spec.instructions,
                        "input": next_input,
                        "tools": tools,
                    }
                    if prev_response_id:
                        payload["previous_response_id"] = prev_response_id

                    resp = transport(url, headers, payload, contract.timeout_seconds)
                    usages.append(_extract_usage(resp))
                    prev_response_id = resp.get("id")
                    text, calls = _parse_responses_output(resp)
                    if not calls:
                        final_text = text
                        break

                    tool_outputs = []
                    for call in calls:
                        out = toolbox.execute(call["name"], call["arguments"])
                        tool_outputs.append(
                            {
                                "type": "function_call_output",
                                "call_id": call["call_id"],
                                "output": out,
                            }
                        )
                    next_input = tool_outputs
                else:
                    status = "blocked"
                    error_message = f"Reached max_turns={contract.max_turns} without final text"
            else:
                url = f"{cfg.base_url}/chat/completions"
                chat_tools = [
                    {
                        "type": "function",
                        "function": {
                            "name": t["name"],
                            "description": t["description"],
                            "parameters": t["parameters"],
                        },
                    }
                    for t in tools
                ]
                messages: list[dict[str, Any]] = [
                    {"role": "system", "content": role_spec.instructions},
                    {"role": "user", "content": user_prompt},
                ]
                for turn in range(1, contract.max_turns + 1):
                    turns_used = turn
                    payload = {
                        "model": model,
                        "messages": messages,
                        "tools": chat_tools,
                    }
                    resp = transport(url, headers, payload, contract.timeout_seconds)
                    usages.append(_extract_usage(resp))
                    text, calls = _parse_chat_output(resp)
                    if not calls:
                        final_text = text
                        break
                    messages.append(
                        {
                            "role": "assistant",
                            "content": text or None,
                            "tool_calls": [
                                {
                                    "id": c["call_id"],
                                    "type": "function",
                                    "function": {
                                        "name": c["name"],
                                        "arguments": json.dumps(c["arguments"]),
                                    },
                                }
                                for c in calls
                            ],
                        }
                    )
                    for call in calls:
                        out = toolbox.execute(call["name"], call["arguments"])
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": call["call_id"],
                                "content": out,
                            }
                        )
                else:
                    status = "blocked"
                    error_message = f"Reached max_turns={contract.max_turns} without final text"
        except subprocess.TimeoutExpired as exc:
            status = "failed"
            out_tail = (exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or ""))[-600:]
            err_tail = (exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or ""))[-600:]
            error_message = redact_secrets(
                f"TimeoutExpired after {contract.timeout_seconds}s | stdout_tail={out_tail!r} | stderr_tail={err_tail!r}"
            )
        except Exception as exc:  # noqa: BLE001
            status = "failed"
            error_message = redact_secrets(f"{type(exc).__name__}: {exc}")

        elapsed = round(time.monotonic() - started, 3)
        result = {
            "task_id": contract.task_id,
            "role": contract.role,
            "mode": "read_only" if read_only else "writer",
            "backend": "http",
            "status": status,
            "model": model,
            "wire_api": cfg.wire_api,
            "turns_used": turns_used,
            "elapsed_seconds": elapsed,
            "usage": _sum_usage(usages),
            "files_written": toolbox.files_written,
            "tool_calls": toolbox.tool_log,
            "error": error_message,
            "final_text": redact_secrets(final_text),
            "config_redacted": cfg.redacted_dict(),
        }

    if contract.output_dir:
        out_dir = Path(contract.output_dir)
        if not out_dir.is_absolute():
            out_dir = root_path / out_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "task_contract.json").write_text(
            json.dumps(
                {
                    "task_id": contract.task_id,
                    "role": contract.role,
                    "mode": "read_only" if read_only else "writer",
                    "allowed_write_paths": guard.allowed_write_rel,
                    "context_files": contract.context_files,
                    "allow_check_commands": contract.allow_check_commands,
                    "max_turns": contract.max_turns,
                    "timeout_seconds": contract.timeout_seconds,
                    "recorded_at": datetime.now(TIMEZONE).isoformat(),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        (out_dir / "result.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (out_dir / "result.md").write_text(
            result["final_text"]
            or f"# Worker {result['status']}\n\n{result['error'] or ''}\n",
            encoding="utf-8",
        )
        result["artifact_dir"] = str(out_dir)

    return result
