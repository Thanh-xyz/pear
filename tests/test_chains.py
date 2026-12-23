"""Offline mock unit tests for src/chains/chain.py (C0, C1, C2, C2-mix, C3)."""
from __future__ import annotations

import json

import pytest

from src.chains.chain import run_chain

ANALYSIS = '{"dang_bai":"cộng","kien_thuc":["phép cộng"],"ke_hoach":["tính tổng"]}'


@pytest.fixture(autouse=True)
def _forbid_default_client(monkeypatch):
    def fail_if_called(tier):
        pytest.fail("Tests must inject an offline client factory")

    monkeypatch.setattr("src.chains.chain._default_client_factory", fail_if_called)


class _MockClient:
    def __init__(self, tier: str, replies: list[dict], call_log: list[tuple[str, str]]):
        self.tier = tier
        self._replies = replies
        self._call_log = call_log

    def generate(self, prompt: str):
        self._call_log.append((self.tier, prompt))
        return self._replies.pop(0)


def _make_factory(plan: list[dict], call_log: list[tuple[str, str]]):
    # Shared queue so we can verify exact tier routing per step
    def _factory(tier: str):
        return _MockClient(tier, plan, call_log)

    return _factory


def test_c0_and_c1_single_call_and_unknown_cost_preserved():
    log: list[tuple[str, str]] = []
    plan = [
        {"text": "Đáp án: 42", "input_tokens": 10, "output_tokens": 5, "thinking_tokens": 0, "cost_usd": None, "latency_s": 0.5}
    ]
    res = run_chain("Tính 40 + 2", config="C0", solve_tier="pro", client_factory=_make_factory(plan, log))
    assert res.total_calls == 1
    assert res.final_text == "Đáp án: 42"
    assert res.cost_usd is None  # unknown cost must NOT become 0
    assert res.input_tokens == 10
    assert log[0][0] == "pro"


def test_c2_mix_retry_on_failed_verify_then_pass():
    log: list[tuple[str, str]] = []
    plan = [
        # Analyze (flash)
        {"text": '```json\n{"dang_bai":"phương trình","kien_thuc":["chuyển vế"],"ke_hoach":["tìm x"]}\n```',
         "input_tokens": 20, "output_tokens": 15, "thinking_tokens": 10, "cost_usd": 0.0001, "latency_s": 0.4},
        # Solve attempt 1 (pro) - wrong
        {"text": "x = 3\nĐáp án: 3",
         "input_tokens": 30, "output_tokens": 10, "thinking_tokens": 20, "cost_usd": 0.0005, "latency_s": 1.0},
        # Verify attempt 1 (flash) - fails
        {"text": '{"hop_le": false, "loi": "Thế x=3 vào 2x=10 ra 6 != 10"}',
         "input_tokens": 25, "output_tokens": 12, "thinking_tokens": 5, "cost_usd": 0.0001, "latency_s": 0.3},
        # Solve attempt 2 (pro) - fixed
        {"text": "2x = 10 => x = 5\nĐáp án: 5",
         "input_tokens": 40, "output_tokens": 12, "thinking_tokens": 25, "cost_usd": 0.0006, "latency_s": 1.1},
        # Verify attempt 2 (flash) - passes
        {"text": '{"hop_le": true, "loi": ""}',
         "input_tokens": 25, "output_tokens": 8, "thinking_tokens": 5, "cost_usd": 0.0001, "latency_s": 0.3},
    ]
    res = run_chain(r"Giải $\frac{2x}{1} = 10$", config="C2-mix", client_factory=_make_factory(plan, log))
    assert res.verify_passed is True
    assert res.verify_loops == 2
    assert res.total_calls == 5
    assert [tier for tier, _ in log] == ["flash", "pro", "flash", "pro", "flash"]
    assert "Thế x=3" in log[3][1]  # feedback injected into retry solve prompt
    assert res.cost_usd == pytest.approx(0.0014)
    assert res.latency_s == pytest.approx(3.1)
    assert res.final_text == "2x = 10 => x = 5\nĐáp án: 5"


def test_c3_hint_mode_calls_tutor_step():
    log: list[tuple[str, str]] = []
    plan = [
        {"text": ANALYSIS,
         "input_tokens": 10, "output_tokens": 10, "thinking_tokens": 0, "cost_usd": 0.0001, "latency_s": 0.2},
        {"text": "Đáp án: 7",
         "input_tokens": 10, "output_tokens": 5, "thinking_tokens": 0, "cost_usd": 0.0002, "latency_s": 0.3},
        {"text": '{"hop_le": true, "loi": ""}',
         "input_tokens": 10, "output_tokens": 5, "thinking_tokens": 0, "cost_usd": 0.0001, "latency_s": 0.2},
        {"text": "Gợi ý bước 1: Em hãy thử cộng 3 với 4 xem kết quả là bao nhiêu nhé?",
         "input_tokens": 15, "output_tokens": 20, "thinking_tokens": 0, "cost_usd": 0.0002, "latency_s": 0.4},
    ]
    res = run_chain("Tính 3 + 4", config="C3-mix", tutor_mode="hint", client_factory=_make_factory(plan, log))
    assert res.total_calls == 4
    assert res.tutor_mode == "hint"
    assert res.solved_text == "Đáp án: 7"
    assert "Gợi ý bước 1" in res.final_text
    assert [t.step for t in res.traces] == ["analyze", "solve", "verify", "tutor"]


def test_malformed_verify_json_stops_safely():
    log: list[tuple[str, str]] = []
    plan = [
        {"text": ANALYSIS, "input_tokens": 5, "output_tokens": 5, "thinking_tokens": 0, "cost_usd": 0.0, "latency_s": 0.1},
        {"text": "Đáp án: 1", "input_tokens": 5, "output_tokens": 5, "thinking_tokens": 0, "cost_usd": 0.0, "latency_s": 0.1},
        {"text": "hợp lệ nhé!", "input_tokens": 5, "output_tokens": 5, "thinking_tokens": 0, "cost_usd": 0.0, "latency_s": 0.1},
    ]
    res = run_chain("1+0=?", config="C2", max_verify_retries=2, client_factory=_make_factory(plan, log))
    assert res.verify_passed is None
    assert res.verify_loops == 1
    assert res.total_calls == 3


def _metered_reply(text):
    return {"text": text, "input_tokens": 10, "output_tokens": 5,
            "thinking_tokens": 1, "cost_usd": 0.01, "latency_s": 0.25}


@pytest.mark.parametrize("config", ["C3", "C3-mix"])
@pytest.mark.parametrize("mode", ["hint", "full"])
@pytest.mark.parametrize("verdict,passed,error,loops", [
    ('{"hop_le": false, "loi": "sai phép cộng"}', False, "verify_failed", 3),
    ("not JSON", None, "verify_unknown", 1),
    ('{"hop_le": "true"}', None, "verify_unknown", 1),
    ('{"loi": "thiếu kết luận"}', None, "verify_unknown", 1),
])
def test_c3_blocks_tutor_without_positive_verify(config, mode, verdict, passed, error, loops):
    log = []
    plan = [_metered_reply(ANALYSIS)]
    for _ in range(loops):
        plan.extend([_metered_reply("Đáp án chưa kiểm chứng: 999"), _metered_reply(verdict)])
    res = run_chain("1+1=?", config=config, tutor_mode=mode,
                    client_factory=_make_factory(plan, log))
    assert res.verify_passed is passed
    assert res.verify_loops == loops
    assert res.tutor_mode is None
    assert "999" not in res.final_text
    assert "Chưa thể tạo hướng dẫn gia sư" in res.final_text
    assert res.solved_text == "Đáp án chưa kiểm chứng: 999"
    assert [t.step for t in res.traces] == ["analyze"] + ["solve", "verify"] * loops
    assert res.traces[-1].error == error
    assert res.to_dict()["traces"][-1]["error"] == error
    assert res.total_calls == len(log) == 1 + 2 * loops
    assert res.input_tokens == 10 * res.total_calls
    assert res.output_tokens == 5 * res.total_calls
    assert res.thinking_tokens == res.total_calls
    assert res.cost_usd == pytest.approx(0.01 * res.total_calls)
    assert res.latency_s == pytest.approx(0.25 * res.total_calls)
    assert not plan


@pytest.mark.parametrize("config", ["C3", "C3-mix"])
@pytest.mark.parametrize("mode", ["hint", "full"])
def test_c3_retry_feedback_then_tutor_only_after_true(config, mode):
    log = []
    plan = [_metered_reply(text) for text in [
        ANALYSIS, 'Đáp án: 3', '{"hop_le": false, "loi": "sửa phép cộng 1+1"}',
        'Đáp án: 2', '{"hop_le": true}', 'Hướng dẫn sau kiểm tra',
    ]]
    res = run_chain("1+1=?", config=config, tutor_mode=mode,
                    client_factory=_make_factory(plan, log))
    assert res.verify_passed is True
    assert res.verify_loops == 2
    assert res.total_calls == len(log) == 6
    assert res.tutor_mode == mode
    assert res.final_text == "Hướng dẫn sau kiểm tra"
    assert [t.step for t in res.traces] == ["analyze", "solve", "verify", "solve", "verify", "tutor"]
    assert "sửa phép cộng 1+1" in log[3][1]
    assert "Đáp án: 2" in log[-1][1]
    assert "Đáp án: 3" not in log[-1][1]
    assert f"Chế độ hiện tại: {mode}" in log[-1][1]
    aux = "flash" if config.endswith("-mix") else "pro"
    assert [tier for tier, _ in log] == [aux, "pro", aux, "pro", aux, "pro"]
    assert res.cost_usd == pytest.approx(0.06)


@pytest.mark.parametrize("config", ["C2", "C2-mix"])
@pytest.mark.parametrize("verdict,passed", [('{"hop_le": false}', False), ("broken", None)])
def test_c2_nonpassing_verify_keeps_existing_solution_semantics(config, verdict, passed):
    log = []
    plan = [_metered_reply(text) for text in [ANALYSIS, 'Đáp án: 2', verdict]]
    res = run_chain("1+1=?", config=config, max_verify_retries=0,
                    client_factory=_make_factory(plan, log))
    assert res.final_text == res.solved_text == "Đáp án: 2"
    assert res.verify_passed is passed
    assert res.tutor_mode is None
    assert res.total_calls == 3
    assert res.traces[-1].error is None


@pytest.mark.parametrize("config", ["C2", "C2-mix", "C3", "C3-mix"])
@pytest.mark.parametrize("verdict", [
    '{"hop_le": false, "hop_le": true}',
    '{"hop_le": true, "hop_le": false}',
    '{"hop_le": true, "hop_le": true}',
    r'{"hop_le": false, "hop_\u006ce": true}',
    '{"hop_le": true, "loi": "", "loi": "sai"}',
    '{"hop_le": true, "meta": {"x": 1, "x": 2}}',
    '{"hop_le": false} {"hop_le": true}',
    '{"hop_le": true} {"hop_le": false}',
    '```json\n{"hop_le": true}\n```\n{"hop_le": false}',
    '{"hop_le": false}\n```json\n{"hop_le": true}\n```',
    '```json\n{"hop_le": false}\n```\n```json\n{"hop_le": true}\n```',
    '{"hop_le": true, "loi": NaN}',
    '{"hop_le": true, "loi": Infinity}',
    '{"hop_le": true, "loi": -Infinity}',
    '{"hop_le": true, "meta": [NaN]}',
    '{"hop_le": true} {broken}',
    '[{"hop_le": true}]',
    '{broken: {"hop_le": true}}',
    'Kết quả: [{"hop_le": true}].',
    '[1, {"hop_le": true}]',
    '{"hop_le": true}\n```json\n{"hop_le": false,}\n```',
    'Với tập {1, 2}:\n{"hop_le": false}\n{"hop_le": true}',
    '[Kết quả]\n{"hop_le": false, "hop_le": true}\nTham chiếu [1].',
])
def test_ambiguous_or_nonstandard_verify_is_unknown(config, verdict):
    log = []
    plan = [_metered_reply(text) for text in [ANALYSIS, 'Đáp án: 2', verdict]]
    res = run_chain("1+1=?", config=config, client_factory=_make_factory(plan, log))
    assert res.verify_passed is None
    assert res.verify_loops == 1
    assert res.total_calls == len(log) == 3
    assert [t.step for t in res.traces] == ["analyze", "solve", "verify"]
    assert res.traces[-1].text == verdict
    assert res.traces[-1].parsed_json is None
    assert res.traces[-1].error == ("verify_unknown" if config.startswith("C3") else None)
    assert res.tutor_mode is None
    assert res.input_tokens == 30
    assert res.output_tokens == 15
    assert res.thinking_tokens == 3
    assert res.cost_usd == pytest.approx(0.03)
    assert res.latency_s == pytest.approx(0.75)
    assert not plan
    if config.startswith("C2"):
        assert res.final_text == res.solved_text == "Đáp án: 2"
    else:
        assert "Chưa thể tạo hướng dẫn gia sư" in res.final_text


@pytest.mark.parametrize("config", ["C2", "C2-mix", "C3", "C3-mix"])
@pytest.mark.parametrize("wrapper", ["{}", "Kết quả: {}. Hoàn tất.", "```json\n{}\n```",
                                     "Kết quả:\n```JSON\n{}\n```\nHoàn tất.",
                                     "[Kết quả kiểm tra]\n{}",
                                     "{}\nTham chiếu [1].",
                                     "Với tập {{1, 2}}:\n```json\n{}\n```",
                                     "[Kết quả kiểm tra]\nVới tập {{1, 2}}:\n```json\n{}\n```\nTham chiếu [1].",
                                     "{}\nVới tập {{1, 2}} và tham chiếu [1]."])
def test_single_json_preserves_nested_values_braces_and_escapes(config, wrapper):
    log = []
    analysis = {"dang_bai": "tập {1, 2}", "kien_thuc": ["tập hợp"], "ke_hoach": ['dấu " và \\']}
    verdict = {"hop_le": True, "loi": 'Chuỗi { } và \\ và "',
               "meta": {"checks": [True, {"note": "{}"}]}}
    analyze_text = wrapper.format(json.dumps(analysis, ensure_ascii=False))
    verify_text = wrapper.format(json.dumps(verdict, ensure_ascii=False))
    texts = [analyze_text, 'Đáp án: 2', verify_text]
    if config.startswith("C3"):
        texts.append("Hướng dẫn đã kiểm tra")
    plan = [_metered_reply(text) for text in texts]
    res = run_chain("1+1=?", config=config, client_factory=_make_factory(plan, log))
    assert res.verify_passed is True
    assert res.traces[0].parsed_json == analysis
    assert json.dumps(analysis, ensure_ascii=False) in log[1][1]
    assert res.traces[2].parsed_json == verdict
    assert res.traces[2].error is None
    assert res.total_calls == len(texts)
    assert res.cost_usd == pytest.approx(0.01 * len(texts))
    assert not plan
