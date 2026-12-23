"""Read-only hygiene checks for the working tree, without loading project settings."""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from typing import Any

from packaging.requirements import InvalidRequirement, Requirement


ROOT = Path(__file__).resolve().parents[1]
REQUIRED_REPO_PATHS: tuple[str, ...] = (
    "README.md",
    "requirements.txt",
    ".env.example",
    ".gitignore",
    "configs/models.yaml",
    "configs/data.yaml",
    "src/routers/cascade.py",
    "src/routers/threshold.py",
    "src/routers/phobert.py",
    "src/routers/llm_router.py",
    "src/chains/chain.py",
    "src/cache.py",
    "proxy/store.py",
    "proxy/pipeline.py",
    "proxy/app.py",
    "demo/app.py",
    "eval/benchmark_live.py",
    "eval/error_analysis.py",
    "eval/ablation.py",
    "scripts/run_chains.py",
)
SECRET_PATTERNS: Mapping[str, re.Pattern[str]] = {
    "groq_key": re.compile(r"gsk_[A-Za-z0-9]{20,}"),
    "openai_key": re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    "google_key": re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
    "hf_token": re.compile(r"hf_[A-Za-z0-9]{20,}"),
    "github_pat": re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    "github_oauth": re.compile(r"gho_[A-Za-z0-9]{20,}"),
    "private_key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
}
_PRIVATE = {".env", ".secrets"}
_SKIP_DIRS = _PRIVATE | {".git", ".venv", "__pycache__", "data", ".pytest_cache"}


def _redact(value: str) -> str:
    for pattern in SECRET_PATTERNS.values():
        value = pattern.sub("[REDACTED]", value)
    return value


def _regular_file(root: Path, relative: str) -> Path | None:
    """Reject private paths, traversal and aliases, including linked parent directories."""
    path = Path(relative)
    if path.is_absolute() or not path.parts or ".." in path.parts or _PRIVATE.intersection(path.parts):
        return None
    target = root
    try:
        for part in path.parts:
            target = target / part
            info = target.lstat()
            if stat.S_ISLNK(info.st_mode):
                return None
    except (FileNotFoundError, NotADirectoryError):
        return None
    return target if stat.S_ISREG(info.st_mode) and info.st_nlink == 1 else None


def _read_text(path: Path | None) -> str | None:
    if path is None:
        return None
    try:
        with path.open(encoding="utf-8-sig") as stream:
            prefix = stream.read(8192)
            if "\0" in prefix:
                return None
            rest = stream.read()
            return None if "\0" in rest else prefix + rest
    except UnicodeDecodeError:
        return None


def check_required_paths(
    root: Path, required_paths: Sequence[str] = REQUIRED_REPO_PATHS
) -> dict[str, Any]:
    missing = sorted(_redact(name) for name in required_paths if _regular_file(root, name) is None)
    return {"ok": not missing, "present_count": len(required_paths) - len(missing), "missing": missing}


def scan_secrets_in_files(root: Path, rel_paths: Sequence[str]) -> dict[str, Any]:
    """Report only locations and rule IDs. Line zero marks a forbidden path never opened."""
    findings = []
    scanned = skipped_binary = skipped_paths = 0
    for name in sorted(set(rel_paths)):
        safe_name = _redact(name)
        parts = Path(name).parts
        if _PRIVATE.intersection(parts):
            rule = "forbidden_env_tracked" if ".env" in parts else "forbidden_secrets_tracked"
            findings.append({"path": safe_name, "line_number": 0, "rule": rule})
            continue
        path = _regular_file(root, name)
        if path is None:
            skipped_paths += 1
            continue
        text = _read_text(path)
        if text is None:
            skipped_binary += 1
            continue
        scanned += 1
        for number, line in enumerate(text.splitlines(), 1):
            for rule, pattern in SECRET_PATTERNS.items():
                if pattern.search(line):
                    findings.append({"path": safe_name, "line_number": number, "rule": rule})
    return {
        "ok": not findings,
        "scanned_count": scanned,
        "skipped_binary": skipped_binary,
        "skipped_paths": skipped_paths,
        "findings": findings,
    }


def check_gitignore_protects_env(root: Path) -> dict[str, Any]:
    text = _read_text(_regular_file(root, ".gitignore")) or ""
    required = {".env", "data/responses/", "data/processed/"}
    protected = set()
    for line in text.splitlines():
        rule = line.rstrip()
        if rule.startswith("!"):
            protected.discard(rule[1:].removeprefix("/"))
        else:
            protected.add(rule.removeprefix("/"))
    missing = sorted(required - protected)
    return {"ok": not missing, "missing": missing}


def check_env_example(root: Path) -> dict[str, Any]:
    scan = scan_secrets_in_files(root, [".env.example"])
    return {
        "ok": scan["ok"] and scan["scanned_count"] == 1,
        "exists": scan["skipped_paths"] == 0,
        "findings": scan["findings"],
    }


def audit_requirements(root: Path) -> dict[str, Any]:
    """Parse package requirements without resolving URLs or evaluating markers."""
    text = _read_text(_regular_file(root, "requirements.txt"))
    pinned_exact = 0
    unpinned = []
    parse_errors = []
    for number, line in enumerate((text or "").splitlines(), 1):
        entry = re.split(r"\s+#", line, maxsplit=1)[0].strip()
        if not entry or entry.startswith("#"):
            continue
        try:
            package = Requirement(entry)
        except InvalidRequirement:
            parse_errors.append(number)
            continue
        specs = list(package.specifier)
        if len(specs) == 1 and specs[0].operator == "==" and "*" not in specs[0].version:
            pinned_exact += 1
        else:
            unpinned.append(_redact(package.name))
    return {
        "ok": text is not None and not parse_errors,
        "total_packages": pinned_exact + len(unpinned),
        "pinned_exact": pinned_exact,
        "unpinned": sorted(unpinned),
        "parse_errors": parse_errors,
    }


def audit_report_placeholders(
    root: Path, report_paths: Sequence[str] = ("report/draft.md", "report/slides_outline.md")
) -> dict[str, Any]:
    files = {}
    for name in report_paths:
        path = _regular_file(root, name)
        text = _read_text(path)
        pending_val = text.count("[PENDING_VAL_RESULT]") if text is not None else None
        pending_test = text.count("[PENDING_TEST_RESULT]") if text is not None else None
        files[_redact(name)] = {
            "exists": path is not None,
            "pending_val_count": pending_val,
            "pending_test_count": pending_test,
            "submission_ready": pending_val == pending_test == 0,
        }
    return {"files": files, "submission_ready": all(item["submission_ready"] for item in files.values())}


def _raise_walk_error(error: OSError) -> None:
    raise error


def collect_target_files(root: Path, *, use_git: bool = True) -> tuple[list[str], str]:
    if not root.is_dir() or _PRIVATE.intersection(root.resolve().parts):
        raise ValueError("Invalid repository directory")
    if use_git:
        try:
            result = subprocess.run(
                ["git", "ls-files", "-z"], cwd=root, check=True,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            )
        except (FileNotFoundError, subprocess.CalledProcessError):
            pass
        else:
            return sorted({os.fsdecode(name) for name in result.stdout.split(b"\0") if name}), "git"

    files = []
    for directory, dirs, names in os.walk(root, onerror=_raise_walk_error):
        dirs[:] = [name for name in dirs if name not in _SKIP_DIRS]
        for name in names:
            if name not in _PRIVATE and name != ".git":
                files.append((Path(directory) / name).relative_to(root).as_posix())
    return sorted(files), "filesystem"


def run_repo_readiness_check(
    root: Path, *, use_git: bool = True, required_paths: Sequence[str] = REQUIRED_REPO_PATHS
) -> dict[str, Any]:
    files, mode = collect_target_files(root, use_git=use_git)
    checks = {
        "required_paths": check_required_paths(root, required_paths),
        "secrets": scan_secrets_in_files(root, files),
        "gitignore": check_gitignore_protects_env(root),
        "env_example": check_env_example(root),
        "requirements": audit_requirements(root),
        "report_placeholders": audit_report_placeholders(root),
    }
    blocking_issues = []
    warnings = []
    for check, issue in (
        ("required_paths", "missing_required_paths"),
        ("gitignore", "missing_gitignore_rules"),
        ("env_example", "invalid_env_example"),
        ("requirements", "invalid_requirements"),
    ):
        if not checks[check]["ok"]:
            blocking_issues.append(issue)
    rules = {item["rule"] for item in checks["secrets"]["findings"]}
    blocking_issues.extend(sorted(rules - SECRET_PATTERNS.keys()))
    if rules.intersection(SECRET_PATTERNS):
        blocking_issues.append("secret_detected")
    if checks["secrets"]["skipped_paths"]:
        warnings.append("unscanned_paths")
    if checks["requirements"]["unpinned"]:
        warnings.append("unpinned_requirements")
    if not checks["report_placeholders"]["submission_ready"]:
        warnings.append("report_not_submission_ready")
    return {
        "overall_status": "FAIL" if blocking_issues else "PASS",
        "blocking_issues": blocking_issues,
        "warnings": warnings,
        "checks": checks,
        "file_discovery_mode": mode,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="check_repo_readiness", description=__doc__, allow_abbrev=False, exit_on_error=False
    )
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--no-git", action="store_true", help="Walk the filesystem instead of Git's index")
    parser.add_argument("--json", action="store_true", help="Print the full report as JSON")
    try:
        args, unknown = parser.parse_known_args(argv)
        if unknown:
            parser.print_usage(sys.stderr)
            return 1
        result = run_repo_readiness_check(args.root, use_git=not args.no_git)
    except (argparse.ArgumentError, OSError, ValueError):
        print("Cannot check repository. Verify arguments and file access.", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, sort_keys=True, indent=2))
    else:
        print(f"Repo hygiene {result['overall_status']} ({result['file_discovery_mode']})")
        for issue in result["blocking_issues"]:
            print(f"BLOCK {issue}")
        for warning in result["warnings"]:
            print(f"WARN {warning}")
        for finding in result["checks"]["secrets"]["findings"]:
            print(f"{json.dumps(finding['path'])}:{finding['line_number']} {finding['rule']}")
    return 0 if result["overall_status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
