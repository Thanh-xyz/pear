"""Offline synthetic unit tests; no provider, tokenizer download or model call."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from src.quota_admission import build_prompt_inventory
from src.quota_token_evidence import (STATUS, count_rows, digest, message_digest,
                                      summarize, verify_snapshot)


@pytest.fixture
def sample(tmp_path):
    items = [{"id": "q1", "split": "train", "source": "synthetic", "group_id": "g1",
              "question": "2+2?", "answer_type": "number", "gold": "4"},
             {"id": "q2", "split": "train", "source": "synthetic", "group_id": "g2",
              "question": "3+3?", "answer_type": "number", "gold": "6"}]
    path = tmp_path / "data.jsonl"
    path.write_text("\n".join(json.dumps(i) for i in items) + "\n")
    packet = {"input_pins": [{"role": "dataset", "path": str(path), "sha256": digest(path)}],
              "dataset_sha256": digest(path),
              "scopes": {t: {"selected_ids": ["q1", "q2"]} for t in ("flash", "pro")}}
    inventory = build_prompt_inventory(packet)["pro"]
    return items, inventory


def fake_render(messages):
    return "synthetic-full-template", [200006, 100, 200008, 101, 200007]


def test_synthetic_count_binds_message_hash_and_stays_non_admitting(sample):
    items, inventory = sample
    rows = count_rows(items, inventory, fake_render)
    assert len(rows) == 2 and rows[0]["local_reference_input_tokens"] == 5
    assert [r["messages_sha256"] for r in rows] == [r["messages_sha256"] for r in inventory]
    assert all(r["provider_attested_input_tokens"] is None and r["status"] == STATUS for r in rows)
    summary = summarize(rows, output_cap=6144)
    assert summary["local_reference_input_tokens"] == 10
    assert summary["reserved_output_tokens"] == 12288
    assert summary["local_reference_input_plus_output_reserve"] == 12298
    assert summary["local_reference_input_tokens_max_per_call"] == 5
    assert summary["local_reference_max_input_plus_output_per_call"] == 6149
    assert summary["headroom_if_wholly_unused_under_local_reference"] == 187702
    assert summary["current_remaining_quota"] is None
    assert summary["server_framing_verified"] is False and summary["live_admitted"] is False


def test_prompt_and_order_drift_rejected(sample):
    items, inventory = sample
    changed = deepcopy(items)
    changed[0]["question"] = "changed"
    with pytest.raises(ValueError, match="fingerprint"):
        count_rows(changed, inventory, fake_render)
    with pytest.raises(ValueError, match="order"):
        count_rows(items[::-1], inventory, fake_render)


@pytest.mark.parametrize("tokens", [[], [True], [-1], [1.5], [None]])
def test_invalid_local_token_ids_rejected(sample, tokens):
    with pytest.raises(ValueError, match="token IDs"):
        count_rows(*sample, lambda _: ("rendered", tokens))


def test_duplicate_inventory_rejected(sample):
    items, inventory = sample
    inventory[1] = inventory[0]
    with pytest.raises(ValueError, match="inventory"):
        count_rows(items, inventory, fake_render)


def test_snapshot_requires_all_reviewed_hashes(tmp_path, monkeypatch):
    path = tmp_path / "tokenizer.json"
    path.write_text("synthetic")
    monkeypatch.setattr("src.quota_token_evidence.FILES", {"tokenizer.json": digest(path)})
    assert verify_snapshot(tmp_path)[0]["sha256"] == digest(path)
    path.write_text("drift")
    with pytest.raises(ValueError, match="hash drift"):
        verify_snapshot(tmp_path)


@pytest.mark.parametrize("cap", [0, -1, True, 1.5, None])
def test_invalid_output_reservation_rejected(sample, cap):
    with pytest.raises(ValueError, match="positive output"):
        summarize(count_rows(*sample, fake_render), output_cap=cap)


def test_message_hash_uses_same_canonical_encoding_as_admission():
    messages = [{"role": "user", "content": "đáp án"}]
    raw = json.dumps(messages, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    assert message_digest(messages) == sha256(raw.encode()).hexdigest()


def test_cli_calls_shared_logic_and_writes_once(tmp_path, monkeypatch, capsys):
    from scripts import audit_quota_tokens
    calls = []
    report = {"status": STATUS, "packet32": {"live_admitted": False},
              "proposal28": {"live_admitted": False}}
    def build(*args, **kwargs):
        calls.append((args, kwargs))
        return report
    monkeypatch.setattr(audit_quota_tokens, "build_reference_counts", build)
    output = tmp_path / "counts.json"
    args = ["--packet", "p", "--snapshot", "s", "--tooling", "t", "--proposal-audit", "a",
            "--render-date", "2026-12-06", "--output", str(output)]
    assert audit_quota_tokens.main(args) == 0
    assert json.loads(output.read_text()) == report
    assert calls == [(("p", "s", "t"), {"proposal_audit": "a", "render_date": "2026-12-06"})]
    assert json.loads(capsys.readouterr().out)["status"] == STATUS
    with pytest.raises(FileExistsError):
        audit_quota_tokens.main(args)
