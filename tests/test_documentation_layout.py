"""Keep shared tracking centralized and require a result checkpoint before handoff."""
import json
from pathlib import Path
import re
from urllib.parse import unquote

import pytest

try:
    import tomllib
except ImportError:
    import tomli as tomllib


ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "docs/templates"
ROLES = ("data_engineer", "math_reviewer", "model_engineer", "notebook_analyst",
         "qa_reviewer", "report_writer", "research_reader", "source_curator")
REQUIRED_CONTEXT = ("docs/templates/README.md", "docs/templates/progress.md",
                    "docs/templates/next-steps.md", "docs/templates/weeks/")


def test_shared_tracking_and_all_eight_weekly_plans_exist():
    for name in ("README.md", "progress.md", "next-steps.md", "project.md", "plans/data-pipeline.md"):
        assert (TEMPLATES / name).is_file(), name
    assert {p.name for p in (TEMPLATES / "weeks").glob("*.md")} == {f"week{i:02}.md" for i in range(1, 9)}
    assert "FULL-RESPONSE-BUDGET/PREP" in (TEMPLATES / "next-steps.md").read_text()


def test_date_folders_contain_only_report_indexes_and_reports():
    days = [p for p in (ROOT / "docs").iterdir() if p.is_dir() and re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.name)]
    assert days
    for day in days:
        assert {p.name for p in day.iterdir()} == {"README.md", "reports"}, day
        text = (day / "README.md").read_text()
        assert "## Kế hoạch hiện hành" not in text and "## Bàn giao kế tiếp" not in text


@pytest.mark.parametrize("name", ["README.md", "progress.md", "next-steps.md"])
def test_each_tracking_view_points_to_latest_result_report(name):
    reports = [p for p in (ROOT / "docs").glob("????-??-??/reports/*.md")
               if re.fullmatch(r"\d{6}-\d{6}-.+\.md", p.name)]
    assert reports
    latest = max(reports, key=lambda p: (p.parent.parent.name, p.name))
    assert latest.name in (TEMPLATES / name).read_text(), f"Update {name} after the new result: {latest}"


@pytest.mark.parametrize("name", ROLES)
def test_every_role_reads_shared_tracking_and_returns_immediate_delta(name):
    role = tomllib.loads((ROOT / ".codex/agents" / f"{name}.toml").read_text())
    instructions = role["developer_instructions"]
    for path in REQUIRED_CONTEXT:
        assert path in instructions, (name, path)
    assert "templates_delta" in instructions
    assert "kết quả mới" in instructions and "cập nhật templates ngay" in instructions
    assert "PARTIAL/FAIL/BLOCKED" in instructions


@pytest.mark.parametrize("relative", ["AGENTS.md", "docs/WORKFLOW.md"])
def test_session_policy_requires_updates_for_every_new_result(relative):
    text = (ROOT / relative).read_text()
    for path in REQUIRED_CONTEXT:
        assert path in text, (relative, path)
    assert "mỗi khi có kết quả mới" in text.casefold()
    assert "templates_delta" in text and "không đợi cuối" in text.casefold()


def test_task_and_result_templates_require_tracking_delta():
    for name in ("agent-task.md", "agent-result.md"):
        text = (TEMPLATES / "forms" / name).read_text()
        assert "templates_delta" in text
        assert "ngay" in text and "parent" in text.casefold()


def missing_local_links(text, source):
    # Code examples and placeholder links are not live document navigation.
    text = re.sub(r"```[\s\S]*?```", "", text)
    missing = []
    for target in re.findall(r"\[[^\]\n]+\]\(([^)\n]+)\)", text):
        if "://" in target or target.startswith(("#", "mailto:")) or "<" in target or ">" in target:
            continue
        local = unquote(target.split("#", 1)[0])
        if local and not (source.parent / local).resolve().exists():
            missing.append((str(source.relative_to(ROOT)), target))
    return missing


def test_document_navigation_has_no_missing_local_targets():
    missing = []
    for path in [ROOT / "README.md", ROOT / "AGENTS.md", *sorted((ROOT / "docs").rglob("*.md"))]:
        missing.extend(missing_local_links(path.read_text(), path))
    for path in (ROOT / "notebooks").glob("*.ipynb"):
        notebook = json.loads(path.read_text())
        for cell in notebook["cells"]:
            if cell["cell_type"] == "markdown":
                source = cell["source"]
                missing.extend(missing_local_links("".join(source) if isinstance(source, list) else source, path))
    assert not missing, missing
