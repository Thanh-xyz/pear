"""AP153: synthetic, offline evidence for non-recursive prompt rendering."""
import json
from unittest.mock import Mock

import pytest

from src.chains.chain import PROMPTS_DIR, _render_prompt, run_chain


LITERALS = (
    r'{question}|{analysis}|{solution}|{feedback_block}|{mode}|{unknown}'
    r'|{"x": {"y": 2}}|\frac{a}{b}+\sqrt{x}|\1|\g<0>'
)
METRICS = dict(input_tokens=7, output_tokens=3, thinking_tokens=2,
               cost_usd=0.01, latency_s=0.25)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("AP153 must not use default clients or the network")

    monkeypatch.setattr("src.chains.chain._default_client_factory", forbidden)
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


def expected_prompt(name, **values):
    # Independent oracle for the shipped templates: data slots occupy whole
    # lines, except the mode in its fixed header. Never rescan inserted data.
    lines = (PROMPTS_DIR / name).read_text(encoding="utf-8").splitlines(keepends=True)
    output = []
    for line in lines:
        slot = line.rstrip("\n")
        key = slot[1:-1] if slot.startswith("{") and slot.endswith("}") else None
        if key in values:
            output.append(values[key] + ("\n" if line.endswith("\n") else ""))
        elif line.startswith("Chế độ hiện tại: "):
            output.append("Chế độ hiện tại: " + values["mode"] + "\n")
        else:
            output.append(line)
    return "".join(output)


def test_original_slots_repeated_unknown_braces_and_backslashes():
    template = '{question}/{analysis}/{question}/{feedback_block}/{solution}/{mode}/{other}/' + r'\frac{a}{b} {"k": 1}'
    values = dict(question=LITERALS, analysis="A" + LITERALS,
                  feedback_block="F" + LITERALS, solution="S" + LITERALS, mode="hint")
    assert _render_prompt(template, **values) == (
        LITERALS + "/A" + LITERALS + "/" + LITERALS + "/F" + LITERALS
        + "/S" + LITERALS + '/hint/{other}/' + r'\frac{a}{b} {"k": 1}'
    )
    assert _render_prompt(template) == template


@pytest.mark.parametrize("config", ["C2", "C2-mix", "C3", "C3-mix"])
@pytest.mark.parametrize("mode", ["hint", "full"])
@pytest.mark.parametrize("literal", [False, True], ids=["ordinary", "placeholder-data"])
def test_retry_prompts_and_unchanged_execution_contract(config, mode, literal):
    payload = LITERALS if literal else "văn bản thông thường"
    question = "Đề: " + payload
    analysis = dict(dang_bai="Dạng: " + payload,
                    kien_thuc=["Kiến thức: " + payload], ke_hoach=["Kế hoạch: " + payload])
    analysis_text = json.dumps(analysis, ensure_ascii=False)
    solutions = ["Lần 1: " + payload, "Lần 2: " + payload]
    feedback = "Sửa: " + payload
    texts = [analysis_text, solutions[0], json.dumps(dict(hop_le=False, loi=feedback)),
             solutions[1], '{"hop_le":true,"loi":""}']
    steps = ["analyze", "solve", "verify", "solve", "verify"]
    attempts = [1, 1, 1, 2, 2]
    aux = "flash" if config.endswith("-mix") else "pro"
    tiers = [aux, "pro", aux, "pro", aux]
    expected = [expected_prompt("analyze.txt", question=question)]
    for index, solution in enumerate(solutions):
        block = "" if index == 0 else f"\nLưu ý sửa lỗi từ lần kiểm tra trước:\n{feedback}\n"
        expected += [expected_prompt("solve.txt", question=question,
                                     analysis=analysis_text, feedback_block=block),
                     expected_prompt("verify.txt", question=question, solution=solution)]
    if config.startswith("C3"):
        texts.append("Gia sư: " + payload)
        steps.append("tutor")
        attempts.append(1)
        tiers.append("pro")
        expected.append(expected_prompt("tutor.txt", question=question,
                                        solution=solutions[-1], mode=mode))
    client = Mock()
    client.generate.side_effect = [dict(text=text, **METRICS) for text in texts]
    factory = Mock(return_value=client)
    result = run_chain(question, config=config, tutor_mode=mode, solve_tier="pro",
                       aux_tier="flash", max_verify_retries=1, client_factory=factory)
    assert [call.args[0] for call in client.generate.call_args_list] == expected
    assert [call.args[0] for call in factory.call_args_list] == tiers
    assert [t.step for t in result.traces] == steps
    assert [t.tier for t in result.traces] == tiers
    assert [t.attempt for t in result.traces] == attempts
    assert [t.text for t in result.traces] == texts
    assert all(t.error is None for t in result.traces)
    assert result.verify_passed is True and result.verify_loops == 2
    assert result.total_calls == factory.call_count == client.generate.call_count == len(texts)
    assert result.question == question and result.solved_text == solutions[-1]
    assert result.final_text == texts[-1] if config.startswith("C3") else result.final_text == solutions[-1]
    assert result.tutor_mode == (mode if config.startswith("C3") else None)
    assert result.traces[0].parsed_json == analysis
    assert result.traces[2].parsed_json == dict(hop_le=False, loi=feedback)
    assert result.traces[4].parsed_json == dict(hop_le=True, loi="")
    for field, value in METRICS.items():
        assert [getattr(t, field) for t in result.traces] == [value] * len(texts)
        assert getattr(result, field) == pytest.approx(value * len(texts))


@pytest.mark.parametrize("config", ["C0", "C1"])
def test_direct_question_is_literal(config):
    client = Mock()
    client.generate.return_value = dict(text="Đáp án: 2", **METRICS)
    result = run_chain(LITERALS, config=config, client_factory=Mock(return_value=client))
    prompt = client.generate.call_args.args[0]
    assert prompt.endswith("Đề bài:\n" + LITERALS)
    assert result.total_calls == 1 and result.final_text == "Đáp án: 2"
