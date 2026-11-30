from pathlib import Path
import json

import pytest

from scripts.check_agents import ROOT, check_agents, main


def setup_team(root):
    folder = root / ".codex/agents"
    folder.mkdir(parents=True)
    config = root / ".codex/config.toml"
    config.write_text('''[agents]
enabled = true
max_concurrent_threads_per_session = 3
max_depth = 1
interrupt_message = true
[agents.specialist]
description = "A narrow specialist"
config_file = "agents/specialist.toml"
''')
    role = folder / "specialist.toml"
    role.write_text('''name = "specialist"
description = "A narrow specialist"
developer_instructions = "Read the assigned files, preserve others' work, return evidence."
[features]
apps = false
plugins = false
memories = false
request_permissions_tool = false
''')
    return config, role


def test_valid_team_is_static_not_runtime_certification(tmp_path):
    setup_team(tmp_path)
    result = check_agents(tmp_path)
    assert result["status"] == "PASS"
    assert result["agent_names"] == ["specialist"]
    assert result["runtime_verified"] is False


def test_missing_instructions_is_reported(tmp_path):
    _, role = setup_team(tmp_path)
    role.write_text(role.read_text().replace('developer_instructions = "Read the assigned files, preserve others\' work, return evidence."\n', ""))
    assert any("developer_instructions" in issue for issue in check_agents(tmp_path)["issues"])


@pytest.mark.parametrize("key", ["model_provider", "sandbox_mode", "approval_policy", "model", "model_reasoning_effort"])
def test_custom_role_cannot_silently_override_parent_settings(tmp_path, key):
    _, role = setup_team(tmp_path)
    role.write_text(key+' = "unwanted"\n'+role.read_text())
    result = check_agents(tmp_path)
    assert result["status"] == "FAIL"
    assert any("inherit" in issue for issue in result["issues"])


@pytest.mark.parametrize("before,after", [("session = 3", "session = 4"), ("depth = 1", "depth = 2")])
def test_fanout_limits_are_checked(tmp_path, before, after):
    config, _ = setup_team(tmp_path)
    config.write_text(config.read_text().replace(before, after))
    assert check_agents(tmp_path)["status"] == "FAIL"


def test_registration_cannot_escape_agent_directory(tmp_path):
    config, _ = setup_team(tmp_path)
    config.write_text(config.read_text().replace('agents/specialist.toml', '../../outside.toml'))
    assert any("outside" in issue for issue in check_agents(tmp_path)["issues"])


def test_standalone_file_must_be_registered(tmp_path):
    _, role = setup_team(tmp_path)
    extra = role.with_name("extra.toml")
    extra.write_text(role.read_text().replace('name = "specialist"', 'name = "extra"'))
    assert any("not explicitly registered" in issue for issue in check_agents(tmp_path)["issues"])


def test_duplicate_names_are_rejected(tmp_path):
    _, role = setup_team(tmp_path)
    role.with_name("duplicate.toml").write_text(role.read_text())
    assert "Duplicate custom agent names" in check_agents(tmp_path)["issues"]


def test_credential_in_agent_file_is_not_echoed(tmp_path):
    _, role = setup_team(tmp_path)
    fake = "AIza" + "a" * 35
    role.write_text(role.read_text().replace("return evidence.", "return evidence. " + fake))
    result = check_agents(tmp_path)
    assert result["status"] == "FAIL"
    assert fake not in json.dumps(result)
    assert any("credential-like" in issue for issue in result["issues"])


def test_capability_expansion_is_flagged(tmp_path):
    _, role = setup_team(tmp_path)
    role.write_text(role.read_text().replace("plugins = false", "plugins = true"))
    assert check_agents(tmp_path)["status"] == "FAIL"


def test_project_definitions_are_complete_and_narrow():
    result = check_agents(ROOT)
    assert result["status"] == "PASS", result["issues"]
    assert set(result["agent_names"]) == {"source_curator", "data_engineer", "math_reviewer", "notebook_analyst",
                                         "model_engineer", "qa_reviewer", "research_reader", "report_writer"}


def test_cli_missing_team_fails_without_runtime_actions(tmp_path, capsys):
    assert main(["--root", str(tmp_path), "--json"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "FAIL"
    assert result["runtime_verified"] is False


def test_swapped_registration_paths_cannot_apply_another_roles_instructions(tmp_path):
    config, role = setup_team(tmp_path)
    role.with_name("other.toml").write_text(role.read_text().replace('name = "specialist"', 'name = "other"'))
    config.write_text(config.read_text().replace('config_file = "agents/specialist.toml"', 'config_file = "agents/other.toml"') + '''
[agents.other]
description = "A narrow specialist"
config_file = "agents/specialist.toml"
''')
    result = check_agents(tmp_path)
    assert result["status"] == "FAIL"
    assert sum("must match the registered role" in issue for issue in result["issues"]) == 2


@pytest.mark.parametrize("value", ["true", '"1"', "1.0"])
def test_depth_must_be_an_integer_not_an_equal_value(tmp_path, value):
    config, _ = setup_team(tmp_path)
    config.write_text(config.read_text().replace("max_depth = 1", "max_depth = " + value))
    assert check_agents(tmp_path)["status"] == "FAIL"


@pytest.mark.parametrize("location", ["registry", "filename", "role_name", "concurrency", "depth"])
@pytest.mark.parametrize("json_output", [False, True])
def test_cli_never_echoes_detected_credentials_from_config_metadata(tmp_path, capsys, location, json_output):
    config, role = setup_team(tmp_path)
    fake = "sk-" + "x" * 24
    if location == "registry":
        config.write_text(config.read_text().replace("[agents.specialist]", '[agents."' + fake + '"]'))
    elif location == "filename":
        role.rename(role.with_name(fake + ".toml"))
    elif location == "role_name":
        role.write_text(role.read_text().replace('name = "specialist"', 'name = "' + fake + '"'))
    else:
        key, value = ("max_depth", 1) if location == "depth" else ("max_concurrent_threads_per_session", 3)
        config.write_text(config.read_text().replace(f"{key} = {value}", f'{key} = "{fake}"'))
    assert main(["--root", str(tmp_path)] + (["--json"] if json_output else [])) == 1
    output = capsys.readouterr().out
    assert fake not in output
    if json_output:
        assert json.loads(output)["status"] == "FAIL"


def test_invalid_registration_path_is_a_finding_not_a_traceback(tmp_path):
    config, _ = setup_team(tmp_path)
    config.write_text(config.read_text().replace('agents/specialist.toml', 'agents/\\u0000.toml'))
    result = check_agents(tmp_path)
    assert result["status"] == "FAIL"
    assert any("invalid config_file path" in issue for issue in result["issues"])


@pytest.mark.parametrize("linked", ["directory", "config", "role"])
def test_validator_does_not_read_linked_configuration(tmp_path, linked):
    project = tmp_path / "project"
    config, role = setup_team(project)
    external = tmp_path / "external"
    external.mkdir()
    fake = "sk-" + "x" * 24
    if linked == "directory":
        role.unlink()
        role.parent.rmdir()
        (external / role.name).write_text(fake)
        role.parent.symlink_to(external, target_is_directory=True)
    else:
        target = config if linked == "config" else role
        target.unlink()
        (external / "private.toml").write_text(fake)
        target.symlink_to(external / "private.toml")
    result = check_agents(project)
    assert result["status"] == "FAIL"
    assert not any("credential-like" in issue for issue in result["issues"])
    assert any("linked" in issue for issue in result["issues"])


@pytest.mark.parametrize("linked", ["directory", "config", "role"])
def test_symlink_cycles_return_fail_without_traceback(tmp_path, linked):
    config, role = setup_team(tmp_path)
    if linked == "directory":
        role.unlink()
        role.parent.rmdir()
        target = role.parent
    else:
        target = config if linked == "config" else role
        target.unlink()
    target.symlink_to(target.name)
    result = check_agents(tmp_path)
    assert result["status"] == "FAIL"
    assert any("linked" in issue for issue in result["issues"])
