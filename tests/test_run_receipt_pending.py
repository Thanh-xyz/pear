"""Receipt progress using synthetic mocked generation; no model/server calls."""
from hashlib import sha256
import json
from pathlib import Path

import pytest

import scripts.run_models as runner
from src.llm_client import LLMResponse


@pytest.mark.parametrize("mode", ["ungraded", "error", "limit"])
def test_receipt_separates_initial_todo_from_remaining_generation(mode, tmp_path, monkeypatch):
    rows = [dict(id=f"synthetic-{i}", source="synthetic", split="train", question="1+1=?",
                 gold="2", answer_type="number") for i in range(2)]
    selected_order = [r["id"] for r in runner.select_pilot(rows, 2, 42)]
    data = tmp_path / "dataset.jsonl"
    data.write_text("".join(json.dumps(r)+"\n" for r in rows))
    digest = sha256(data.read_bytes()).hexdigest()
    data.with_name("manifest.json").write_text(json.dumps(dict(version="synthetic-receipt", files=[
        dict(path=data.name, sha256=digest, size_bytes=data.stat().st_size)])))
    response_root = tmp_path / "synthetic-responses"
    monkeypatch.setattr(runner, "data_cfg", lambda: dict(seed=42, paths=dict(processed=str(data), responses_dir=str(response_root))))
    monkeypatch.setattr(runner, "path", Path)

    class SyntheticClient:
        provider = "ollama"
        model = "synthetic-mocked-model"
        temperature = 0.0
        max_output_tokens = 32
        cfg = {}
        calls = 0

        def validate_model(self):
            pass

        def generate(self, prompt, *, system, limits, **kwargs):
            limits.reserve(output_tokens=32, cost_usd=0)
            self.calls += 1
            if self.calls == 2 and mode == "error":
                return LLMResponse(tier="local", model=self.model, error="synthetic_error", cost_usd=None,
                                   extra=dict(attempts=1, usage_missing=True))
            text = "No final answer" if self.calls == 2 else "Đáp án: 2"
            limits.record(0, reserved_cost_usd=0)
            return LLMResponse(tier="local", model=self.model, text=text, latency_s=1,
                               input_tokens=10, output_tokens=3, finish_reason="stop")

    monkeypatch.setattr(runner, "get_client", lambda tier: SyntheticClient())
    result = runner.main(["--tier", "local", "--data", str(data), "--split", "train", "--limit", "2",
                          "--responses-dir", str(response_root), "--workers", "1",
                          "--max-requests", "1" if mode == "limit" else "2", "--deadline-seconds", "10",
                          "--max-total-output-tokens", "64", "--max-cost-usd", "0"])
    receipts = list(response_root.rglob("*.run.json"))
    assert len(receipts) == 1
    receipt = json.loads(receipts[0].read_text())
    assert receipt["initial_pending_ids"] == selected_order
    if mode == "ungraded":
        assert receipt["pending_ids"] == [] and receipt["ungraded"] == 1
        assert receipt["responses_written"] == 2 and receipt["status"] == "COMPLETED" and result == 0
    elif mode == "error":
        assert receipt["pending_ids"] == selected_order[1:] and receipt["errors"] == 1
        assert receipt["status"] == "COMPLETED_WITH_ERRORS" and result == 1
    else:
        assert receipt["pending_ids"] == selected_order[1:] and receipt["responses_written"] == 1
        assert receipt["status"] == "STOPPED_LIMIT" and result == 1
