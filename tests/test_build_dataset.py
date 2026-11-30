"""CLI regression: pinned offline build, no .env/config client import, no overwrite."""
from pathlib import Path
import subprocess
import sys

import pandas as pd
import pytest
import yaml

from scripts import build_dataset
from src.data_quality import QualityError


def test_module_does_not_import_client_or_config_loader():
    code = "import sys; import scripts.build_dataset; assert 'src.config' not in sys.modules; assert 'src.llm_client' not in sys.modules; assert 'datasets' not in sys.modules"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_build_passes_pinned_normalization_and_group_contract(monkeypatch):
    cfg = {"seed": 42, "sources": {"vimathqa": {"n": 900}}, "split": {"train": .67, "val": .165, "test": .165}}
    marker = pd.DataFrame({"id": ["row"]})
    def normalize(actual, raw_root=None):
        assert actual == cfg and raw_root == Path("raw")
        return marker, marker
    def prepare(staging, findings, corrections, **kwargs):
        assert staging is marker and findings is marker and corrections == []
        assert kwargs["source_quotas"] == {"vimathqa": 900}
        return {"called": True}
    monkeypatch.setattr(build_dataset, "normalize_snapshots", normalize)
    monkeypatch.setattr(build_dataset, "prepare_dataset", prepare)
    assert build_dataset.build_dataset(cfg, corrections=[], raw_root=Path("raw")) == {"called": True}


def test_cli_existing_output_stops_before_reading_snapshots(tmp_path, monkeypatch, capsys):
    cfg = tmp_path / "data.yaml"
    cfg.write_text(yaml.safe_dump({"sources": {}}))
    decisions = tmp_path / "decisions.jsonl"
    decisions.write_text("")
    output = tmp_path / "version"
    output.mkdir()
    def forbidden(*args, **kwargs):
        raise AssertionError("Must not read snapshots when destination already exists")
    monkeypatch.setattr(build_dataset, "build_dataset", forbidden)
    assert build_dataset.main(["--config", str(cfg), "--corrections", str(decisions), "--output", str(output)]) == 1
    assert '"status": "FAIL"' in capsys.readouterr().out


def test_cli_requires_decision_file_and_rejects_invalid_version(tmp_path):
    cfg = tmp_path / "data.yaml"
    cfg.write_text("sources: {}")
    assert build_dataset.main(["--config", str(cfg), "--corrections", str(tmp_path / "missing")]) == 1
    with pytest.raises(SystemExit):
        build_dataset.main(["--version", "../bad"])
