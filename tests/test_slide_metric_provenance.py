import copy
import json
from pathlib import Path
import subprocess
import sys

import pytest

from scripts.check_slide_metric_provenance import validate_manifest


ROOT = Path(__file__).resolve().parents[1]
CSV = ("run_id,model,accuracy,latency_ms,cost,unit,evidence_kind\n"
       "fixture-01,toy-accuracy,0.925,,,fraction,synthetic\n"
       "fixture-01,toy-latency,,12.345,,ms,synthetic\n"
       "fixture-01,toy-cost,,,0.00125,USD/request,synthetic\n")


@pytest.fixture
def sample(tmp_path):
    data = json.loads((ROOT / "examples/slide_metric_provenance_offline.json").read_text())
    (tmp_path / "synthetic.csv").write_text(CSV)
    return tmp_path, data


def run(sample):
    root, data = sample
    (root / "manifest.json").write_text(json.dumps(data))
    return validate_manifest(root, "manifest.json")


def test_example_and_inventory(sample):
    result = run(sample)
    assert result["status"] == "WARN"
    assert result["uncovered_slide_ids"] == ["S04"]
    assert [r["status"] for r in result["checks"]] == ["PASS"] * 3
    assert [r["source_record"] for r in result["checks"]] == [2, 3, 4]
    assert all(r["evidence_kind"] == "synthetic" for r in result["checks"])
    assert result["official_verification"] == "not_performed"
    assert all(len(r["source_sha256"]) == 64 for r in result["checks"])
    sample[1]["slide_ids"].remove("S04")
    assert run(sample)["status"] == "PASS"


@pytest.mark.parametrize("change,reason", [
    ({"row": {"model": "absent"}}, "source_row_missing"),
    ({"metric": "absent"}, "missing_metric_or_identity_or_metadata_column"),
    ({"unit": "percent"}, "unit_mismatch_or_unknown"),
    ({"display_value": "0.93"}, "display_value_mismatch"),
    ({"display_value": "0.920"}, "display_value_mismatch"),
    ({"evidence_kind": "official"}, "evidence_kind_mismatch"),
    ({"rounding": {"mode": "half_even", "decimals": True}}, "invalid_rounding"),
    ({"rounding": {"mode": "guess", "decimals": 2}}, "invalid_rounding"),
    ({"row": {}}, "invalid_row_identity"),
])
def test_rejected_binding(sample, change, reason):
    sample[1]["claims"][0].update(change)
    result = run(sample)
    assert result["status"] == "FAIL"
    assert result["checks"][0]["reason"] == reason


def test_duplicate_source_row(sample):
    (sample[0] / "synthetic.csv").write_text(CSV + CSV.splitlines()[1] + "\n")
    assert run(sample)["checks"][0]["reason"] == "source_row_duplicate"


@pytest.mark.parametrize("value", ["", "unknown", "null", "NaN", "Infinity", "1e101"])
def test_missing_not_zero(sample, value):
    (sample[0] / "synthetic.csv").write_text(CSV.replace("0.925", value))
    sample[1]["claims"][0]["display_value"] = "0.00"
    assert run(sample)["checks"][0]["reason"] == "missing_or_invalid_number"


@pytest.mark.parametrize("value,mode,decimals,display", [
    ("2.345", "half_even", 2, "2.34"),
    ("2.345", "half_up", 2, "2.35"),
    ("-2.345", "half_up", 2, "-2.35"),
    ("2.34500000000000000000000000001", "half_even", 2, "2.35"),
    ("2.34499999999999999999999999999", "half_up", 2, "2.34"),
    ("9007199254740993.5", "half_even", 0, "9007199254740994"),
    ("0", "half_even", 2, "0.00"),
])
def test_decimal_boundaries(sample, value, mode, decimals, display):
    (sample[0] / "synthetic.csv").write_text(CSV.replace("0.925", value))
    sample[1]["claims"][0].update(display_value=display,
                                rounding={"mode": mode, "decimals": decimals})
    assert run(sample)["checks"][0]["status"] == "PASS"


@pytest.mark.parametrize("source", ["../outside.csv", "/tmp/outside.csv",
                                       "https://example.org/data.csv", ".env.csv"])
def test_unsafe_path(sample, source):
    sample[1]["claims"][0]["source"] = source
    assert run(sample)["status"] == "FAIL"


def test_symlink_escape(sample, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside") / "outside.csv"
    outside.write_text(CSV)
    (sample[0] / "escape.csv").symlink_to(outside)
    sample[1]["claims"][0]["source"] = "escape.csv"
    assert run(sample)["status"] == "FAIL"


def test_duplicate_claim_and_json_key(sample):
    sample[1]["claims"].append(copy.deepcopy(sample[1]["claims"][0]))
    assert run(sample)["checks"][-1]["reason"] == "duplicate_claim_id"
    (sample[0] / "manifest.json").write_text('{"version":1,"version":1}')
    assert validate_manifest(sample[0], "manifest.json")["status"] == "FAIL"


def test_declared_official_never_certified(sample):
    (sample[0] / "synthetic.csv").write_text(CSV.replace("synthetic", "official"))
    for claim in sample[1]["claims"]:
        claim["evidence_kind"] = "official"
    result = run(sample)
    assert all(row["status"] == "PASS" for row in result["checks"])
    assert result["official_verification"] == "not_performed"


@pytest.mark.parametrize("text", [
    "model,model,accuracy\na,a,0.925\n",
    "model,accuracy\na,0.925,extra\n",
    "model,accuracy\na\n",
])
def test_invalid_csv_shape(sample, text):
    (sample[0] / "synthetic.csv").write_text(text)
    assert run(sample)["checks"][0]["reason"] == "invalid_csv_shape_or_headers"


@pytest.mark.parametrize("value", [None, "unknown", "NaN"])
def test_unknown_display_not_zero(sample, value):
    sample[1]["claims"][0]["display_value"] = value
    assert run(sample)["status"] == "FAIL"


@pytest.mark.parametrize("unit", ["unknown", "null", ""])
def test_unknown_source_unit(sample, unit):
    (sample[0] / "synthetic.csv").write_text(CSV.replace("fraction", unit))
    sample[1]["claims"][0]["unit"] = unit
    assert run(sample)["status"] == "FAIL"


def test_cli_read_only(sample):
    run(sample)
    before = {p.name: p.read_bytes() for p in sample[0].iterdir()}
    command = [sys.executable, str(ROOT / "scripts/check_slide_metric_provenance.py"),
               "--root", str(sample[0]), "--manifest", "manifest.json"]
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    assert completed.returncode == 2
    assert json.loads(completed.stdout)["uncovered_slide_ids"] == ["S04"]
    assert before == {p.name: p.read_bytes() for p in sample[0].iterdir()}
