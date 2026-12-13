"""Offline mock unit tests for src/chains/chain.py (C0, C1, C2, C2-mix, C3)."""
from __future__ import annotations

import pytest

from src.chains.chain import run_chain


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
        {"text": '{"dang_bai":"cộng","kien_thuc":[],"ke_hoach":["cộng"]}',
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
        {"text": "not json", "input_tokens": 5, "output_tokens": 5, "thinking_tokens": 0, "cost_usd": 0.0, "latency_s": 0.1},
        {"text": "Đáp án: 1", "input_tokens": 5, "output_tokens": 5, "thinking_tokens": 0, "cost_usd": 0.0, "latency_s": 0.1},
        {"text": "hợp lệ nhé!", "input_tokens": 5, "output_tokens": 5, "thinking_tokens": 0, "cost_usd": 0.0, "latency_s": 0.1},
    ]
    res = run_chain("1+0=?", config="C2", max_verify_retries=2, client_factory=_make_factory(plan, log))
    assert res.verify_passed is None
    assert res.verify_loops == 1
    assert res.total_calls == 3
