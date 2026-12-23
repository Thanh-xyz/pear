"""AP370: local preflight and invocation-local prompt snapshots, no API."""
from pathlib import Path
from unittest.mock import Mock

import pytest

from src.chains import chain


CONFIGS = ("C2", "C2-mix", "C3", "C3-mix")
TEMPLATES = {
    "analyze.txt": "OLD ANALYZE {question}",
    "solve.txt": "OLD SOLVE {question} {analysis} {feedback_block}",
    "verify.txt": "OLD VERIFY {question} {solution}",
    "tutor.txt": "OLD TUTOR {mode} {question} {solution}",
}
ANALYSIS = '{"dang_bai":"cộng","kien_thuc":["cộng"],"ke_hoach":["tính"]}'


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("AP370 must not use a default client or network")

    monkeypatch.setattr(chain, "_default_client_factory", forbidden)
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


@pytest.fixture
def prompts(tmp_path, monkeypatch):
    for name, text in TEMPLATES.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    monkeypatch.setattr(chain, "PROMPTS_DIR", tmp_path)
    return tmp_path


REQUIRED = [(config, name) for config in CONFIGS for name in TEMPLATES
            if name != "tutor.txt" or config.startswith("C3")]


@pytest.mark.parametrize("config,name", REQUIRED)
@pytest.mark.parametrize("failure", ["missing", "unreadable", "invalid_utf8"])
def test_required_files_fail_before_any_client(prompts, monkeypatch, config, name, failure):
    target = prompts / name
    error = OSError
    if failure == "missing":
        target.unlink()
        error = FileNotFoundError
    elif failure == "invalid_utf8":
        target.write_bytes(b"\xff")
        error = UnicodeDecodeError
    else:
        # Deterministic even under root, where chmod(0) may remain readable.
        original = Path.read_text

        def read_text(path, *args, **kwargs):
            if path == target:
                raise PermissionError("synthetic unreadable prompt")
            return original(path, *args, **kwargs)

        monkeypatch.setattr(Path, "read_text", read_text)
        error = PermissionError
    client = Mock()
    factory = Mock(return_value=client)
    with pytest.raises(error):
        chain.run_chain("1+1?", config=config, client_factory=factory)
    factory.assert_not_called()
    client.generate.assert_not_called()


@pytest.mark.parametrize("config", ["C2", "C2-mix"])
def test_c2_does_not_require_tutor(prompts, config):
    (prompts / "tutor.txt").unlink()
    client = Mock()
    client.generate.side_effect = [{"text": t} for t in
                                   [ANALYSIS, "solution", '{"hop_le":true}']]
    result = chain.run_chain("1+1?", config=config, client_factory=Mock(return_value=client))
    assert result.verify_passed is True
    assert result.total_calls == 3


@pytest.mark.parametrize("config", ["C0", "C1"])
def test_direct_configs_do_not_read_prompt_files(prompts, config):
    for path in prompts.iterdir():
        path.unlink()
    client = Mock()
    client.generate.return_value = {"text": "answer"}
    result = chain.run_chain("1+1?", config=config, client_factory=Mock(return_value=client))
    assert result.total_calls == 1


@pytest.mark.parametrize("config", CONFIGS)
@pytest.mark.parametrize("mode", ["full", "hint"])
@pytest.mark.parametrize("mutation", ["rewrite", "delete"])
def test_snapshot_survives_analyze_mutation_retry_and_next_invocation(prompts, config, mode, mutation):
    calls = []
    texts = [ANALYSIS, "solution one", '{"hop_le":false,"loi":"fix this"}',
             "solution two", '{"hop_le":true}']
    if config.startswith("C3"):
        texts.append("tutored")

    def generate(prompt):
        calls.append(prompt)
        if len(calls) == 1:
            for name, text in TEMPLATES.items():
                if mutation == "rewrite":
                    (prompts / name).write_text(text.replace("OLD", "NEW"), encoding="utf-8")
                else:
                    (prompts / name).unlink()
        return {"text": texts[len(calls) - 1]}

    client = Mock()
    client.generate.side_effect = generate
    factory = Mock(return_value=client)
    result = chain.run_chain(r"1+1? {solution} \frac{a}{b}", config=config,
                             tutor_mode=mode, max_verify_retries=1, client_factory=factory)
    steps = ["ANALYZE", "SOLVE", "VERIFY", "SOLVE", "VERIFY"]
    if config.startswith("C3"):
        steps.append("TUTOR")
        assert f"OLD TUTOR {mode}" in calls[-1]
        assert "solution two" in calls[-1] and "solution one" not in calls[-1]
    assert [prompt.split()[:2] for prompt in calls] == [["OLD", step] for step in steps]
    assert all(r"{solution} \frac{a}{b}" in prompt for prompt in calls)
    assert "fix this" in calls[3]
    assert result.verify_passed is True and result.verify_loops == 2
    assert result.total_calls == len(texts) == factory.call_count

    client.reset_mock()
    factory.reset_mock()
    if mutation == "delete":
        with pytest.raises(FileNotFoundError):
            chain.run_chain("next", config=config, client_factory=factory)
        factory.assert_not_called()
        client.generate.assert_not_called()
    else:
        client.generate.side_effect = [{"text": text} for text in texts]
        next_result = chain.run_chain("next", config=config, tutor_mode=mode,
                                     max_verify_retries=1, client_factory=factory)
        assert next_result.verify_passed is True
        assert [call.args[0].split()[:2] for call in client.generate.call_args_list] == [
            ["NEW", step] for step in steps]


@pytest.mark.parametrize("config", CONFIGS)
def test_preflight_finishes_before_factory_mutates_files(prompts, config):
    client = Mock()
    texts = [ANALYSIS, "solution", '{"hop_le":true}']
    if config.startswith("C3"):
        texts.append("tutored")
    client.generate.side_effect = [{"text": text} for text in texts]

    def factory(tier):
        for path in prompts.iterdir():
            path.unlink()
        return client

    result = chain.run_chain("1+1?", config=config, client_factory=factory)
    assert result.verify_passed is True and result.total_calls == len(texts)
