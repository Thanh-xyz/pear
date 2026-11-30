"""Kiểm cấu trúc/policy team agent, không đọc key hay gọi model/Codex server.

    python -m scripts.check_agents --json

PASS chỉ áp dụng cho file cấu hình, không xác nhận trust/runtime/spawn đã chạy.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

ROOT = Path(__file__).resolve().parent.parent
CONTROLS = {"enabled", "max_concurrent_threads_per_session", "max_depth", "interrupt_message"}
ROLE_FIELDS = {"name", "description", "developer_instructions", "features"}
CAPABILITIES = {"apps", "plugins", "memories", "request_permissions_tool"}
SECRET = re.compile(r"\b(?:AIza[0-9A-Za-z_-]{30,}|sk-[0-9A-Za-z_-]{20,}|ghp_[0-9A-Za-z]{20,})\b")


def _redact(value):
    if isinstance(value, str):
        return SECRET.sub("[REDACTED]", value)
    if isinstance(value, list):
        return [_redact(item) for item in value]
    if isinstance(value, dict):
        return {key: _redact(item) for key, item in value.items()}
    return value


def check_agents(root: str | Path = ROOT) -> dict:
    root = Path(root).resolve()
    config_path = root / ".codex/config.toml"
    issues = []
    # Resolve from a fixed project boundary, not from a possibly linked agents directory.
    agents_dir = root / ".codex/agents"
    safe_dir = not (root / ".codex").is_symlink() and not agents_dir.is_symlink()
    if not safe_dir:
        issues.append(".codex/agents: linked configuration directory is not allowed")

    def load(file):
        try:
            if not safe_dir or file.is_symlink():
                issues.append(f"{file.name}: linked configuration file is not allowed")
                return {}
            text = file.read_text(encoding="utf-8")
            if SECRET.search(text):
                issues.append(f"{file.name}: credential-like literal; do not print the value")
            return tomllib.loads(text)
        except (OSError, ValueError, RuntimeError):
            issues.append(f"{file.name}: missing file or invalid TOML")
            return {}

    config = load(config_path)
    if set(config) - {"agents"}:
        issues.append("config.toml: team config must not override model/provider/permissions or other session settings")
    agents = config.get("agents", {})
    if not isinstance(agents, dict):
        issues.append("config.toml: agents must be a table")
        agents = {}
    cap = agents.get("max_concurrent_threads_per_session")
    if agents.get("enabled") is not True:
        issues.append("config.toml: agents.enabled must be true")
    if type(cap) is not int or not 1 <= cap <= 3:
        issues.append("config.toml: concurrency must be 1..3 subagents, excluding parent")
    depth = agents.get("max_depth")
    if type(depth) is not int or depth != 1:
        issues.append("config.toml: this team uses one child level; max_depth must be 1 (V1)")
    if agents.get("interrupt_message") is not True:
        issues.append("config.toml: interrupt_message must be true")
    registry = {name: value for name, value in agents.items() if name not in CONTROLS}
    role_files = sorted(agents_dir.glob("*.toml")) if safe_dir else []
    names, registered = [], set()
    for name, entry in registry.items():
        if not isinstance(entry, dict) or not isinstance(entry.get("config_file"), str):
            issues.append(f"{name}: registration needs config_file")
            continue
        if set(entry) - {"description", "config_file"}:
            issues.append(f"{name}: unsupported registration keys in this team")
        if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
            issues.append(f"{name}: invalid registration name")
        try:
            target = (config_path.parent / entry["config_file"]).resolve()
        except (OSError, ValueError, RuntimeError):
            issues.append(f"{name}: invalid config_file path")
            continue
        if not target.is_relative_to(agents_dir.resolve()) or target.suffix != ".toml":
            issues.append(f"{name}: config_file is outside .codex/agents")
            continue
        if entry["config_file"] != f"agents/{name}.toml":
            issues.append(f"{name}: config_file must match the registered role filename")
        registered.add(target)
        if not target.is_file():
            issues.append(f"{name}: registered agent file is missing")
    for file in role_files:
        if file.is_symlink():
            issues.append(f"{file.name}: linked agent file is not allowed")
            continue
        role = load(file)
        name = role.get("name")
        for key in ("name", "description", "developer_instructions"):
            if not isinstance(role.get(key), str) or not role[key].strip():
                issues.append(f"{file.name}: missing non-empty {key}")
        if isinstance(name, str) and re.fullmatch(r"[a-z][a-z0-9_]*", name):
            names.append(name)
            if name != file.stem:
                issues.append(f"{file.name}: role name must match filename")
            if name in {"default", "worker", "explorer"}:
                issues.append(f"{file.name}: must not replace a built-in role")
            entry = registry.get(name, {})
            if isinstance(entry, dict) and entry.get("description") != role.get("description"):
                issues.append(f"{file.name}: registry and role descriptions differ")
        elif name is not None:
            issues.append(f"{file.name}: invalid role name")
        if set(role) - ROLE_FIELDS:
            issues.append(f"{file.name}: role must inherit model/effort/provider/permissions; unsupported keys")
        features = role.get("features", {})
        if not isinstance(features, dict) or set(features) != CAPABILITIES or any(features.get(key) is not False for key in CAPABILITIES):
            issues.append(f"{file.name}: apps/plugins/memories/request_permissions_tool must be disabled")
        if file.resolve() not in registered:
            issues.append(f"{file.name}: role is not explicitly registered")
    if not role_files:
        issues.append("No custom agent TOML files found")
    if len(names) != len(set(names)):
        issues.append("Duplicate custom agent names")
    if set(registry) != set(names):
        issues.append("Registered names and standalone names differ")
    return _redact({"status": "PASS" if not issues else "FAIL", "scope": "static_config_only",
            "agent_names": sorted(set(names)), "agent_count": len(names),
            "max_concurrent_subagents": cap if type(cap) is int else None,
            "max_depth_v1": depth if type(depth) is int else None,
            "runtime_verified": False, "issues": issues})


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    result = check_agents(args.root)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"{result['status']} | agents={result['agent_count']} | concurrency={result['max_concurrent_subagents']} | static check only")
        for issue in result["issues"]:
            print("- " + issue)
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
