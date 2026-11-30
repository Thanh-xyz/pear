"""Pinned offline selection; live translation is deliberately not exercised."""
from unittest.mock import Mock

import pandas as pd
import pytest

from scripts import translate_math as module


def test_snapshot_selection_is_offline_stable_and_retains_provenance(monkeypatch, tmp_path):
    revision = "a" * 40
    manifest_hash = "b" * 64
    cfg = {"hf_id": "test/math", "revision": revision, "snapshot_configs": ["algebra"],
           "levels": [2, 3], "n": 3}
    verifier = Mock(return_value={"status": "PASS", "manifest_sha256": manifest_hash})
    monkeypatch.setattr(module, "verify_snapshot", verifier)
    def raw(i, level, problem="Find x", solution=r"Answer $\boxed{2}$"):
        return {"_original_split": "train", "_source_config": "algebra",
                "_source_revision": revision, "_raw_row_index": i, "_raw_id": str(i),
                "problem": problem, "solution": solution, "level": f"Level {level}", "type": "Algebra"}
    frame = pd.DataFrame([raw(0, 2), raw(1, 2), raw(2, 3), raw(3, 3),
                          raw(4, 2, "[asy]draw();[/asy]"), raw(5, 3, solution="unboxed")])
    monkeypatch.setattr(module, "read_snapshot_frame", lambda *a, **kw: frame)
    first = module.sample_math(cfg, 42, raw_root=tmp_path)
    assert first == module.sample_math(cfg, 42, raw_root=tmp_path)
    assert len(first) == 3  # preserve quota remainder rather than silently lose it
    assert {row["id"] for row in first} <= {f"math-algebra-{i}" for i in range(4)}
    assert all(row["gold"] == "2" and row["source_revision"] == revision
               and row["manifest_sha256"] == manifest_hash and len(row["source_content_sha256"]) == 64
               and row["review_status"] == "not_reviewed" for row in first)
    verifier.assert_called_with(tmp_path / "math_vi" / revision, source="math_vi", cfg=cfg)


def test_corrupt_snapshot_never_reaches_reader(monkeypatch, tmp_path):
    monkeypatch.setattr(module, "verify_snapshot", lambda *a, **kw: {"status": "FAIL"})
    reader = Mock(side_effect=AssertionError("must not read invalid snapshot"))
    monkeypatch.setattr(module, "read_snapshot_frame", reader)
    with pytest.raises(ValueError, match="integrity"):
        module.sample_math({"revision": "a" * 40}, 42, raw_root=tmp_path)
    reader.assert_not_called()


def test_prepare_only_and_dry_run_do_not_import_client(monkeypatch, tmp_path, capsys):
    import json
    import sys
    import yaml
    from tests.test_math_translation import item
    root = tmp_path / "root"
    (root / "configs").mkdir(parents=True)
    (root / "configs/data.yaml").write_text(yaml.safe_dump({"seed": 42, "sources": {"math_vi": {}}}))
    (root / "configs/models.yaml").write_text(yaml.safe_dump({"generation": {}, "tiers": {"translator": {"provider": "fake", "model": "fake"}}}))
    monkeypatch.setattr(module, "ROOT", root)
    monkeypatch.setattr(module, "sample_math", lambda *a, **kw: [item(i, i % 4 + 2, f"s{i % 7}") for i in range(28)])
    output = tmp_path / "batch"
    assert module.main(["--dry-run", "--limit", "20", "--output-dir", str(output)]) == 0
    assert not output.exists()
    assert module.main(["--prepare-only", "--limit", "20", "--output-dir", str(output)]) == 0
    batch = json.loads((output / "batch.json").read_text())
    assert len(batch["items"]) == 20 and len({r["level"] for r in batch["items"]}) == 4
    assert not (output / "responses.jsonl").exists()
    batch["items"][0]["gold"] = "stale"
    (output / "batch.json").write_text(json.dumps(batch))
    with pytest.raises(ValueError): module.main(["--prepare-only", "--limit", "20", "--output-dir", str(output)])


def test_live_error_stops_after_one_wave_and_retains_unknown_usage(monkeypatch, tmp_path):
    import yaml
    from src.llm_client import LLMResponse
    import src.llm_client
    from src.math_translation import read_records
    from tests.test_math_translation import item
    (tmp_path / "configs").mkdir()
    (tmp_path / "configs/data.yaml").write_text(yaml.safe_dump({"seed": 42, "sources": {"math_vi": {}}}))
    (tmp_path / "configs/models.yaml").write_text(yaml.safe_dump({"generation": {}, "tiers": {"translator": {"provider": "fake", "model": "fake"}}}))
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "sample_math", lambda *a, **kw: [item(i) for i in range(20)])
    client = Mock()
    client.timeout = 10
    client.generate.return_value = LLMResponse(tier="translator", model="fake", error="quota")
    monkeypatch.setattr(src.llm_client, "get_client", lambda tier: client)
    output = tmp_path / "batch"
    args = ["--limit", "20", "--workers", "1", "--output-dir", str(output)]
    assert module.main(args) == 1 and client.generate.call_count == 1
    rows = read_records(output / "responses.jsonl")
    assert len(rows) == 1 and rows[0]["response"]["cost_usd"] is None
    assert rows[0]["response"]["input_tokens"] is None and "model_error" in rows[0]["quality_flags"]
