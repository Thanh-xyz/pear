from __future__ import annotations

import json
from pathlib import Path
import subprocess

import pytest

from scripts import check_repo_readiness as readiness


@pytest.fixture
def repo(tmp_path):
    for name in readiness.REQUIRED_REPO_PATHS:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.touch()
    (tmp_path / ".gitignore").write_text(".env\ndata/responses/\ndata/processed/\n", encoding="utf-8")
    (tmp_path / ".env.example").write_text("MODEL_API_KEY=\n", encoding="utf-8")
    (tmp_path / "requirements.txt").write_text("pandas==2.3.3\n", encoding="utf-8")
    (tmp_path / "report").mkdir()
    for name in ("draft.md", "slides_outline.md"):
        (tmp_path / "report" / name).write_text("Đã cập nhật\n", encoding="utf-8")
    return tmp_path


def test_clean_repo_deterministic_and_read_only(repo, capsys):
    before = {path: path.stat().st_mtime_ns for path in repo.rglob("*")}
    result = readiness.run_repo_readiness_check(repo, use_git=False)
    assert result["overall_status"] == "PASS"
    assert result["blocking_issues"] == result["warnings"] == []
    assert result["file_discovery_mode"] == "filesystem"
    assert result["checks"]["required_paths"] == {"ok": True, "present_count": 20, "missing": []}
    assert readiness.main(["--root", str(repo), "--no-git", "--json"]) == 0
    output = capsys.readouterr()
    assert not output.err
    assert json.loads(output.out) == result
    assert before == {path: path.stat().st_mtime_ns for path in repo.rglob("*")}


def test_missing_required_paths_and_directory_instead_of_file(repo, capsys):
    (repo / "src/cache.py").unlink()
    (repo / "README.md").unlink()
    (repo / "README.md").mkdir()
    assert readiness.main(["--no-git", "--root", str(repo), "--json"]) == 2
    result = json.loads(capsys.readouterr().out)
    assert result["overall_status"] == "FAIL"
    assert result["blocking_issues"] == ["missing_required_paths"]
    assert result["checks"]["required_paths"] == {
        "ok": False, "present_count": 18, "missing": ["README.md", "src/cache.py"]
    }
    assert readiness.run_repo_readiness_check(repo, required_paths=["demo/app.py"], use_git=False)[
        "overall_status"
    ] == "PASS"


def test_all_seven_patterns_only_report_locations(repo, capsys):
    samples = {
        "groq_key": "gsk_" + "A" * 20,
        "openai_key": "sk-" + "a-_B" * 6,
        "google_key": "AIza" + "B" * 24,
        "hf_token": "hf_" + "C" * 24,
        "github_pat": "ghp_" + "D" * 24,
        "github_oauth": "gho_" + "E" * 24,
        "private_key": "-----BEGIN " + "RSA PRIVATE KEY-----",
    }
    (repo / "config.txt").write_text("dòng đầu\n\n" + "\n".join(samples.values()), encoding="utf-8")
    result = readiness.run_repo_readiness_check(repo, use_git=False)
    assert result["blocking_issues"] == ["secret_detected"]
    assert result["checks"]["secrets"]["findings"] == [
        {"path": "config.txt", "line_number": number, "rule": rule}
        for number, rule in enumerate(samples, 3)
    ]
    for flags in ([], ["--json"]):
        assert readiness.main(["--root", str(repo), "--no-git", *flags]) == 2
        output = capsys.readouterr()
        assert all(value not in output.out + output.err for value in samples.values())
        if flags:
            assert json.loads(output.out) == result


def test_secret_in_path_package_name_or_parse_error_is_redacted(repo, capsys):
    fake = "ghp_" + "A" * 22
    (repo / fake).write_text(fake, encoding="utf-8")
    (repo / "requirements.txt").write_text(f"{fake}\nbad syntax {fake}\n", encoding="utf-8")
    assert readiness.main(["--root", str(repo), "--json", "--no-git"]) == 2
    output = capsys.readouterr()
    assert fake not in output.out + output.err
    checks = json.loads(output.out)["checks"]
    assert checks["requirements"]["parse_errors"] == [2]
    assert checks["requirements"]["unpinned"] == ["[REDACTED]"]
    assert checks["secrets"]["findings"][0]["path"] == "[REDACTED]"


def test_binary_and_short_literals_skipped(tmp_path):
    fake = b"gsk_" + b"A" * 24
    (tmp_path / "binary").write_bytes(fake + b"\x00")
    (tmp_path / "other").write_bytes(fake + b"\xff")
    (tmp_path / "example").write_text("gsk_" + "B" * 19, encoding="utf-8")
    scan = readiness.scan_secrets_in_files(tmp_path, ["binary", "example", "other", "example"])
    assert scan["ok"] and not scan["findings"]
    assert scan["scanned_count"] == 1 and scan["skipped_binary"] == 2


def test_tracked_env_blocks_without_opening_even_if_ignored(repo, monkeypatch, capsys):
    (repo / ".env").touch()
    (repo / "untracked").write_text("hf_" + "A" * 25, encoding="utf-8")
    original_open = Path.open

    def guard_open(path, *args, **kwargs):
        assert ".env" not in path.parts
        return original_open(path, *args, **kwargs)

    def git_files(command, **kwargs):
        assert command == ["git", "ls-files", "-z"] and kwargs["cwd"] == repo
        return subprocess.CompletedProcess(command, 0, b"README.md\0.env\0sub/.env\0")

    monkeypatch.setattr(Path, "open", guard_open)
    monkeypatch.setattr(readiness.subprocess, "run", git_files)
    assert readiness.main(["--root", str(repo), "--json"]) == 2
    result = json.loads(capsys.readouterr().out)
    assert result["file_discovery_mode"] == "git"
    assert result["blocking_issues"] == ["forbidden_env_tracked"]
    assert result["checks"]["secrets"]["findings"] == [
        {"path": path, "line_number": 0, "rule": "forbidden_env_tracked"}
        for path in (".env", "sub/.env")
    ]


def test_filesystem_fallback_skips_private_and_generated_files(tmp_path, monkeypatch):
    for name in (".venv", "__pycache__", ".pytest_cache", "data", ".git", ".secrets"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "generated").touch()
    (tmp_path / ".env").touch()
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/.env").touch()
    (tmp_path / "docs/guide.txt").touch()
    (tmp_path / ".env.example").touch()

    def not_a_repo(command, **kwargs):
        raise subprocess.CalledProcessError(128, command)

    monkeypatch.setattr(readiness.subprocess, "run", not_a_repo)
    expected = ([".env.example", "docs/guide.txt"], "filesystem")
    assert readiness.collect_target_files(tmp_path) == expected
    monkeypatch.setattr(readiness.subprocess, "run", pytest.fail)
    assert readiness.collect_target_files(tmp_path, use_git=False) == expected


def test_never_follow_file_or_directory_links_or_traversal(repo, monkeypatch):
    (repo / ".env").touch()
    (repo / ".env.example").unlink()
    (repo / ".env.example").symlink_to(repo / ".env")
    (repo / "alias").hardlink_to(repo / ".env")
    (repo / "linked").symlink_to(repo / "report", target_is_directory=True)
    monkeypatch.setattr(Path, "open", pytest.fail)
    scan = readiness.scan_secrets_in_files(
        repo, [".env.example", "alias", "linked/draft.md", "../file", str(repo / "README.md")]
    )
    assert scan["skipped_paths"] == 5
    assert not readiness.check_env_example(repo)["ok"]


@pytest.mark.parametrize("missing", [".env", "data/responses/", "data/processed/"])
def test_missing_ignore_rule_is_blocking(repo, missing):
    rules = ["/.env", "/data/responses/", "/data/processed/"]
    (repo / ".gitignore").write_text("\n".join(rules), encoding="utf-8")
    assert readiness.check_gitignore_protects_env(repo)["ok"]
    rules.remove("/" + missing)
    (repo / ".gitignore").write_text("\n".join(rules + ["# " + missing, ".env.*"]), encoding="utf-8")
    result = readiness.run_repo_readiness_check(repo, use_git=False)
    assert result["overall_status"] == "FAIL"
    assert result["checks"]["gitignore"]["missing"] == [missing]


def test_env_example_missing_or_unsafe(repo):
    example = repo / ".env.example"
    example.unlink()
    assert readiness.check_env_example(repo) == {"ok": False, "exists": False, "findings": []}
    fake = "AIza" + "C" * 24
    example.write_text("# example\nKEY=" + fake, encoding="utf-8")
    result = readiness.run_repo_readiness_check(repo, use_git=False)
    assert result["overall_status"] == "FAIL"
    assert not result["checks"]["env_example"]["ok"]
    assert fake not in json.dumps(result)
    example.write_bytes(b"\x00")
    assert not readiness.check_env_example(repo)["ok"]


def test_requirements_markers_comments_ranges_and_pins(repo):
    (repo / "requirements.txt").write_text(
        "# extras\n\npandas==2.3.3  # pinned\npytest>=8.0\n"
        'tomli; python_version < "3.11"\nfastapi[standard] == 1.0\n'
        "scikit-learn>=1.4,<2\nrequests==2.*\n",
        encoding="utf-8",
    )
    result = readiness.run_repo_readiness_check(repo, use_git=False)
    assert result["overall_status"] == "PASS"
    assert result["warnings"] == ["unpinned_requirements"]
    assert result["checks"]["requirements"] == {
        "ok": True,
        "total_packages": 6,
        "pinned_exact": 2,
        "unpinned": ["pytest", "requests", "scikit-learn", "tomli"],
        "parse_errors": [],
    }


def test_submission_readiness_reports_missing_and_repeated_markers(repo):
    draft = repo / "report/draft.md"
    draft.write_text(
        "[PENDING_VAL_RESULT][PENDING_VAL_RESULT]\n[PENDING_TEST_RESULT] [PENDING_TEST_RESULT_EXTRA]",
        encoding="utf-8",
    )
    result = readiness.run_repo_readiness_check(repo, use_git=False)
    assert result["overall_status"] == "PASS"
    assert result["warnings"] == ["report_not_submission_ready"]
    reports = result["checks"]["report_placeholders"]
    assert not reports["submission_ready"]
    assert reports["files"]["report/draft.md"] == {
        "exists": True, "pending_val_count": 2, "pending_test_count": 1, "submission_ready": False
    }
    assert reports["files"]["report/slides_outline.md"]["submission_ready"]
    draft.unlink()
    missing = readiness.audit_report_placeholders(repo)
    assert not missing["submission_ready"] and not missing["files"]["report/draft.md"]["exists"]
    draft.write_text("Kết quả\n", encoding="utf-8")
    assert readiness.audit_report_placeholders(repo)["submission_ready"]


def test_cli_argument_and_io_errors_never_echo_values(tmp_path, monkeypatch, capsys):
    fake = "gsk_" + "D" * 24
    for arguments in (["--root"], ["--invalid", fake], ["--root", str(tmp_path / fake)]):
        assert readiness.main(arguments) == 1

    def denied(*args, **kwargs):
        raise PermissionError(fake)

    monkeypatch.setattr(readiness, "run_repo_readiness_check", denied)
    assert readiness.main(["--root", str(tmp_path)]) == 1
    output = capsys.readouterr()
    assert not output.out and output.err and fake not in output.err


def test_current_repo_read_only_smoke():
    result = readiness.run_repo_readiness_check(Path(__file__).resolve().parents[1])
    assert result["file_discovery_mode"] in {"git", "filesystem"}
    assert result["overall_status"] == ("FAIL" if result["blocking_issues"] else "PASS")
    assert isinstance(result["warnings"], list)
    scan = result["checks"]["secrets"]
    assert scan["scanned_count"] > 0
    assert all(set(item) == {"path", "line_number", "rule"} for item in scan["findings"])
    output = json.dumps(result)
    assert not any(pattern.search(output) for pattern in readiness.SECRET_PATTERNS.values())
