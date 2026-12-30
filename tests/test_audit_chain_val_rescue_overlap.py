"""Offline tests for simultaneous four-config label-3 rescue overlap."""
from hashlib import sha256
import json

import pytest

from scripts import audit_chain_val_rescue_overlap as audit


def _write(path, records):
    path.write_text("".join(json.dumps(row) + "\n" for row in records), encoding="utf-8")
    return path


@pytest.fixture
def packet(tmp_path, monkeypatch):
    rows = [
        {"id": f"Q{i:02}", "split": "val", "label": 3 if i < 10 else 2, "question": f"fixture {i}"}
        for i in range(22)
    ]
    questions = _write(tmp_path / "questions.jsonl", rows)
    manifest = {
        "split": "val",
        "ids": 22,
        "by_label": {"2": 12, "3": 10},
        "output_sha256": {"questions.jsonl": sha256(questions.read_bytes()).hexdigest()},
    }
    raw = json.dumps(manifest).encode()
    (tmp_path / "manifest.json").write_bytes(raw)
    monkeypatch.setattr(audit.adapter.panel, "MANIFEST_SHA256", sha256(raw).hexdigest())
    return rows


def _record(qid, cfg, *, correct=True, error=None):
    return {
        "id": qid,
        "split": "val",
        "label": 3,
        "config": cfg,
        "manifest_sha256": "a" * 64,
        "final_text": None if error else "fixture",
        "correct": None if error else correct,
        "error": error,
    }


def test_four_way_overlap_keeps_unknown_out_of_unique_count(packet, tmp_path):
    # Q00: confirmed unique (C0 correct; all others explicitly wrong).
    # Q01: one correct but C1 missing, so uniqueness is unresolved.
    # Q02: all four correct. Q03: all four wrong. Q04: all four absent.
    records = []
    for config in audit.CONFIGS:
        records.append(_record("Q00", config, correct=config == "C0"))
    for config in ("C0", "C2", "C2-mix"):
        records.append(_record("Q01", config, correct=config == "C0"))
    for config in audit.CONFIGS:
        records.append(_record("Q02", config, correct=True))
        records.append(_record("Q03", config, correct=False))
    # Remaining label-3 IDs exercise error, ungraded and mixed patterns.
    records += [
        _record("Q05", "C0", error="step_error"),
        {**_record("Q05", "C1"), "correct": None},
        _record("Q05", "C2", correct=False),
        _record("Q05", "C2-mix", correct=True),
    ]
    path = _write(tmp_path / "records.jsonl", records)
    result = audit.audit([path], simulated=True, directory=tmp_path)

    assert result["configs"] == ["C0", "C1", "C2", "C2-mix"]
    assert result["counts"]["label3_ids"] == 10
    assert result["counts"]["rescued_by_any"] == 4
    assert result["counts"]["rescued_by_all"] == 1
    assert result["counts"]["confirmed_unique_rescue"] == 1
    assert result["counts"]["unique_rescue_unresolved"] == 2
    assert result["counts"]["rescue_by_config"] == {"C0": 3, "C1": 1, "C2": 1, "C2-mix": 2}
    rows = {row["id"]: row for row in result["rows"]}
    assert rows["Q00"]["pattern"] == "correct|incorrect|incorrect|incorrect"
    assert rows["Q00"]["confirmed_unique_rescue"] is True
    assert rows["Q01"]["unique_rescue_unresolved"] is True
    assert rows["Q02"]["rescued_by_all"] is True
    assert rows["Q03"]["rescued_by_any"] is False
    assert rows["Q04"]["pattern"] == "missing|missing|missing|missing"
    assert rows["Q05"]["pattern"] == "error|ungraded|incorrect|correct"
    assert result["patterns"]


def test_error_and_ungraded_are_not_incorrect(packet, tmp_path):
    records = [_record("Q00", "C0", error="transport")]
    records.append({**_record("Q00", "C1"), "correct": None})
    records.extend(_record("Q00", config, correct=False) for config in ("C2", "C2-mix"))
    path = _write(tmp_path / "records.jsonl", records)
    result = audit.audit([path], simulated=True, directory=tmp_path)
    row = result["rows"][0]
    assert row["statuses"] == {"C0": "error", "C1": "ungraded", "C2": "incorrect", "C2-mix": "incorrect"}
    assert row["confirmed_unique_rescue"] is False
    assert row["unique_rescue_unresolved"] is False
    assert result["status_counts"]["C0"]["error"] == 1
    assert result["status_counts"]["C1"]["ungraded"] == 1


def test_duplicate_id_and_wrong_split_rejected(packet, tmp_path):
    duplicate = [_record("Q00", "C0"), _record("Q00", "C0")]
    with pytest.raises(ValueError, match="duplicate"):
        audit.audit([_write(tmp_path / "duplicate.jsonl", duplicate)], simulated=True, directory=tmp_path)

    wrong_split = _record("Q00", "C0")
    wrong_split["split"] = "test"
    with pytest.raises(ValueError, match="expected val split"):
        audit.audit([_write(tmp_path / "wrong-split.jsonl", [wrong_split])], simulated=True, directory=tmp_path)


def test_loader_rejects_panel_without_pinned_label3_cohort(packet, tmp_path, monkeypatch):
    questions = [
        {"id": f"Q{i:02}", "split": "val", "label": 2, "question": f"fixture {i}"}
        for i in range(22)
    ]
    path = _write(tmp_path / "questions.jsonl", questions)
    manifest = {
        "split": "val", "ids": 22, "by_label": {"2": 22, "3": 0},
        "output_sha256": {"questions.jsonl": sha256(path.read_bytes()).hexdigest()},
    }
    raw = json.dumps(manifest).encode()
    (tmp_path / "manifest.json").write_bytes(raw)
    monkeypatch.setattr(audit.adapter.panel, "MANIFEST_SHA256", sha256(raw).hexdigest())
    with pytest.raises(ValueError, match="AP10102: invalid val packet"):
        audit.audit([], simulated=True, directory=tmp_path)


def test_cli_output_is_new_and_marks_simulated(packet, tmp_path):
    output = tmp_path / "audit.json"
    args = ["--panel", str(tmp_path), "--simulated", "--output", str(output)]
    assert audit.main(args) == 0
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["simulated"] is True
    assert payload["provenance"]["loader"].endswith("load_checkpoints")
    with pytest.raises(FileExistsError):
        audit.main(args)
