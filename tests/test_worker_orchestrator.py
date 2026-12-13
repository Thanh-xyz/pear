"""Offline unit tests for src/worker_orchestrator.py and scripts/run_worker.py."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from src.worker_orchestrator import (
    PathGuard,
    TaskContract,
    WorkerConfig,
    WorkerToolbox,
    build_catalog,
    discover_roles,
    discover_skills,
    is_allowed_check_command,
    redact_secrets,
    render_codex_config_toml,
    route_request,
    run_worker_task,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestWorkerOrchestrator(unittest.TestCase):
    def test_discover_roles_loads_all_eight_project_roles(self) -> None:
        roles = discover_roles(REPO_ROOT)
        expected = {
            "data_engineer",
            "math_reviewer",
            "model_engineer",
            "notebook_analyst",
            "qa_reviewer",
            "report_writer",
            "research_reader",
            "source_curator",
        }
        self.assertTrue(expected.issubset(set(roles.keys())))
        self.assertTrue(roles["qa_reviewer"].read_only_default)
        self.assertTrue(roles["math_reviewer"].read_only_default)
        self.assertFalse(roles["data_engineer"].read_only_default)

    def test_config_loads_from_dotenv_and_redacts_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".env").write_text(
                "\n".join(
                    [
                        "WORKER_PROVIDER_NAME=OpenAI",
                        "WORKER_API_KEY=" + "sk-" + "test-secret-value-1234567890",
                        "WORKER_BASE_URL=https://example.invalid/v1/",
                        "WORKER_MODEL=gpt-test",
                        "WORKER_REVIEW_MODEL=gpt-review",
                        "WORKER_WIRE_API=responses",
                        'WORKER_HEADERS_JSON={"x-openai-actor-authorization": "local-ext", "x-custom": "ok"}',
                    ]
                ),
                encoding="utf-8",
            )
            cfg = WorkerConfig.load(root=root, environ={})
            self.assertEqual(cfg.base_url, "https://example.invalid/v1")
            self.assertEqual(cfg.model_for_role("data_engineer"), "gpt-test")
            self.assertEqual(cfg.model_for_role("qa_reviewer"), "gpt-review")

            redacted = cfg.redacted_dict()
            self.assertTrue(redacted["api_key_loaded"])
            self.assertNotIn("api_key", redacted)
            self.assertEqual(redacted["headers"]["x-openai-actor-authorization"], "[REDACTED]")
            self.assertEqual(redacted["headers"]["x-custom"], "ok")
            self.assertNotIn("sk-test-secret", json.dumps(redacted))

    def test_path_guard_blocks_secrets_traversal_and_coordinator_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".env").write_text("WORKER_API_KEY=" + "sk-" + "secret-12345678901234", encoding="utf-8")
            (root / "src").mkdir()
            (root / "src" / "allowed.py").write_text("x = 1\n", encoding="utf-8")
            (root / "AGENTS.md").write_text("rules\n", encoding="utf-8")

            guard = PathGuard(root=root, read_only=False, allowed_write_paths=["src/allowed.py"])

            # Secret reads are always blocked
            with self.assertRaises(PermissionError):
                guard.check_read(".env")
            with self.assertRaises(PermissionError):
                guard.check_read(".secrets/token.json")
            with self.assertRaises(PermissionError):
                guard.check_read("../outside.txt")

            # Coordinator-only writes are always blocked
            with self.assertRaises(PermissionError):
                guard.check_write("AGENTS.md")
            with self.assertRaises(PermissionError):
                guard.check_write("docs/templates/progress.md")

            # Outside allowed_write_paths is blocked
            with self.assertRaises(PermissionError):
                guard.check_write("src/other.py")

            # Allowed write succeeds
            resolved = guard.check_write("src/allowed.py")
            self.assertEqual(resolved, (root / "src" / "allowed.py").resolve())

            # Read-only guard blocks all writes
            ro_guard = PathGuard(root=root, read_only=True, allowed_write_paths=["src/allowed.py"])
            with self.assertRaises(PermissionError):
                ro_guard.check_write("src/allowed.py")

    def test_check_command_allowlist(self) -> None:
        self.assertEqual(
            is_allowed_check_command("python3 -m unittest tests/test_worker_orchestrator.py"),
            ["python3", "-m", "unittest", "tests/test_worker_orchestrator.py"],
        )
        with self.assertRaises(PermissionError):
            is_allowed_check_command("cat .env")
        with self.assertRaises(PermissionError):
            is_allowed_check_command("pytest && rm -rf /")
        with self.assertRaises(PermissionError):
            is_allowed_check_command("printenv")

    def test_route_request_natural_language(self) -> None:
        # Multi-step Vietnamese prompt -> auto-pipeline with independent QA
        rec = route_request(
            "Sửa bug parser trong router, cập nhật biểu đồ notebook rồi viết báo cáo",
            root=REPO_ROOT,
        )
        self.assertEqual(rec.execution_mode, "delegate_workers")
        self.assertIn("codex-worker-dispatch", rec.recommended_skills)
        roles_ordered = [s.role for s in rec.steps]
        self.assertIn("model_engineer", roles_ordered)
        self.assertIn("notebook_analyst", roles_ordered)
        self.assertIn("qa_reviewer", roles_ordered)
        self.assertIn("report_writer", roles_ordered)
        # report_writer must be in final stage
        stage_by_role = {s.role: s.stage for s in rec.steps}
        self.assertGreater(stage_by_role["report_writer"], stage_by_role["model_engineer"])

        # Simple non-specialist prompt -> coordinator_direct
        direct = route_request("Tóm tắt nhanh trạng thái hôm nay giúp mình", root=REPO_ROOT)
        self.assertEqual(direct.execution_mode, "coordinator_direct")
        self.assertEqual(direct.steps, [])

    def test_run_worker_task_responses_api_tool_loop_and_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Copy minimal .codex config for test isolation
            (root / ".codex" / "agents").mkdir(parents=True)
            (root / ".codex" / "config.toml").write_text(
                '[agents.data_engineer]\nconfig_file = "agents/data_engineer.toml"\n'
                '[agents.qa_reviewer]\nconfig_file = "agents/qa_reviewer.toml"\n',
                encoding="utf-8",
            )
            (root / ".codex" / "agents" / "data_engineer.toml").write_text(
                'name = "data_engineer"\ndescription = "Data"\ndeveloper_instructions = "Do data."\n',
                encoding="utf-8",
            )
            (root / ".codex" / "agents" / "qa_reviewer.toml").write_text(
                'name = "qa_reviewer"\ndescription = "QA"\ndeveloper_instructions = "Review only."\n',
                encoding="utf-8",
            )
            (root / "src").mkdir()
            (root / "src" / "sample.py").write_text("VALUE = 1\n", encoding="utf-8")

            cfg = WorkerConfig(
                provider_name="OpenAI",
                api_key="sk-" + "mock-secret-key-9999999999",
                base_url="https://mock.invalid/v1",
                model_catalog_url="https://mock.invalid/v1/models",
                model="gpt-mock",
                review_model="gpt-mock-review",
                wire_api="responses",
                headers={"x-test-header": "yes"},
                backend="http",
            )

            calls_seen: list[dict] = []

            def fake_transport(url, headers, payload, timeout):
                calls_seen.append({"url": url, "payload": payload})
                if len(calls_seen) == 1:
                    return {
                        "id": "resp_1",
                        "usage": {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120},
                        "output": [
                            {
                                "type": "function_call",
                                "call_id": "call_edit_1",
                                "name": "edit_file",
                                "arguments": json.dumps(
                                    {
                                        "path": "src/sample.py",
                                        "target": "VALUE = 1",
                                        "replacement": "VALUE = 2",
                                    }
                                ),
                            }
                        ],
                    }
                return {
                    "id": "resp_2",
                    "usage": {"input_tokens": 50, "output_tokens": 30, "total_tokens": 80},
                    "output_text": "PASS: Updated VALUE to 2.\n\n## templates_delta\n- status: DONE",
                }

            contract = TaskContract(
                task_id="TEST-WORKER-01",
                role="data_engineer",
                objective="Change VALUE from 1 to 2 in src/sample.py",
                allowed_write_paths=["src/sample.py"],
                output_dir="artifacts/w1",
            )
            res = run_worker_task(contract, root=root, config=cfg, transport=fake_transport)

            self.assertEqual(res["status"], "completed")
            self.assertEqual(res["turns_used"], 2)
            self.assertEqual(res["files_written"], ["src/sample.py"])
            self.assertEqual((root / "src" / "sample.py").read_text(encoding="utf-8"), "VALUE = 2\n")
            self.assertEqual(res["usage"]["input_tokens"], 150)
            self.assertEqual(res["usage"]["output_tokens"], 50)
            self.assertIsNone(res["usage"]["reasoning_tokens"])
            self.assertEqual(calls_seen[0]["url"], "https://mock.invalid/v1/responses")
            self.assertEqual(calls_seen[1]["payload"]["previous_response_id"], "resp_1")

            # Verify artifacts exist and contain no secret
            result_json = (root / "artifacts" / "w1" / "result.json").read_text(encoding="utf-8")
            self.assertNotIn("sk-mock-secret", result_json)
            self.assertTrue((root / "artifacts" / "w1" / "result.md").is_file())
            self.assertTrue((root / "artifacts" / "w1" / "task_contract.json").is_file())

    def test_reviewer_role_cannot_be_forced_writable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".codex" / "agents").mkdir(parents=True)
            (root / ".codex" / "config.toml").write_text(
                '[agents.qa_reviewer]\nconfig_file = "agents/qa_reviewer.toml"\n',
                encoding="utf-8",
            )
            (root / ".codex" / "agents" / "qa_reviewer.toml").write_text(
                'name = "qa_reviewer"\ndescription = "QA"\ndeveloper_instructions = "Review only."\n',
                encoding="utf-8",
            )
            cfg = WorkerConfig(
                provider_name="OpenAI",
                api_key="sk-" + "mock-secret-key-9999999999",
                base_url="https://mock.invalid/v1",
                model_catalog_url="",
                model="gpt-mock",
                review_model="gpt-mock-review",
                wire_api="responses",
                headers={},
                backend="http",
            )

            def fake_transport(url, headers, payload, timeout):
                tool_names = [t["name"] for t in payload["tools"]]
                self.assertNotIn("write_file", tool_names)
                self.assertNotIn("edit_file", tool_names)
                return {"id": "resp_ro", "output_text": "PASS: Read-only review."}

            contract = TaskContract(
                task_id="TEST-QA-RO",
                role="qa_reviewer",
                objective="Review code",
                read_only=False,  # Even if caller passes False, qa_reviewer stays hard read-only
                allowed_write_paths=["src/sample.py"],
            )
            res = run_worker_task(contract, root=root, config=cfg, transport=fake_transport)
            self.assertEqual(res["mode"], "read_only")
            self.assertEqual(res["model"], "gpt-mock-review")

    def test_redact_secrets_and_catalog_includes_workspace_skill(self) -> None:
        self.assertEqual(
            redact_secrets("Authorization: Bearer abcdef1234567890"),
            "Authorization: [REDACTED_SECRET]",
        )
        skills = discover_skills(REPO_ROOT)
        catalog = build_catalog(REPO_ROOT)
        self.assertEqual(catalog["max_concurrent_workers"], 3)
        self.assertGreaterEqual(len(catalog["roles"]), 8)
        if "codex-worker-dispatch" in skills:
            self.assertIn("codex-worker-dispatch", [s["name"] for s in catalog["skills"]])

    def test_codex_exec_backend_renders_ephemeral_config_and_parses_jsonl(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".codex" / "agents").mkdir(parents=True)
            (root / ".codex" / "config.toml").write_text(
                '[agents.qa_reviewer]\nconfig_file = "agents/qa_reviewer.toml"\n',
                encoding="utf-8",
            )
            (root / ".codex" / "agents" / "qa_reviewer.toml").write_text(
                'name = "qa_reviewer"\ndescription = "QA"\ndeveloper_instructions = "Review only."\n',
                encoding="utf-8",
            )
            cfg = WorkerConfig(
                provider_name="OpenAI",
                api_key="sk-" + "mock-secret-key-9999999999",
                base_url="https://mock.invalid/v1",
                model_catalog_url="https://mock.invalid/v1/models",
                model="gpt-mock",
                review_model="gpt-mock-review",
                wire_api="responses",
                headers={"x-openai-actor-authorization": "local-image-extension"},
                backend="codex_exec",
                codex_bin="/fake/bin/codex",
            )
            toml_text = render_codex_config_toml(cfg, model="gpt-mock-review")
            self.assertIn('wire_api = "responses"', toml_text)
            self.assertIn('requires_openai_auth = false', toml_text)

            seen = {}

            def fake_runner(cmd, **kwargs):
                seen["cmd"] = cmd
                codex_home = Path(kwargs["env"]["CODEX_HOME"])
                self.assertTrue((codex_home / "config.toml").is_file())
                out_idx = cmd.index("-o") + 1
                Path(cmd[out_idx]).write_text("PASS: codex exec review complete.", encoding="utf-8")
                jsonl = json.dumps({"type": "turn.completed", "usage": {"input_tokens": 42, "output_tokens": 18, "total_tokens": 60}})
                return subprocess.CompletedProcess(cmd, 0, stdout=jsonl + "\n", stderr="")

            contract = TaskContract(
                task_id="TEST-CODEX-EXEC",
                role="qa_reviewer",
                objective="Audit state.json",
                output_dir="artifacts/codex1",
            )
            res = run_worker_task(contract, root=root, config=cfg, subprocess_runner=fake_runner)
            self.assertEqual(res["backend"], "codex_exec")
            self.assertEqual(res["status"], "completed")
            self.assertEqual(res["usage"]["input_tokens"], 42)
            self.assertEqual(res["usage"]["output_tokens"], 18)
            self.assertIn("PASS: codex exec review complete.", res["final_text"])
            self.assertIn("read-only", seen["cmd"])
            self.assertNotIn("sk-mock-secret", (root / "artifacts" / "codex1" / "result.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
