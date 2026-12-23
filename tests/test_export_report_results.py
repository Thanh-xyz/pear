"""Synthetic offline fixtures only; no evaluation or held-out execution."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pandas as pd
import pytest

from scripts.export_report_results import DEFAULT_INPUTS, export_results, main


def read(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def test_complete_csv_and_json_preserve_values_and_provenance(tmp_path):
    csv_path = tmp_path / "router.csv"
    csv_path.write_text('id,gold,source,cost_usd\n001,x^2 + X,NA,0\n', encoding="utf-8")
    json_path = tmp_path / "summary.json"
    json_path.write_text(json.dumps({"split": "val", "accuracy": 0.75,
                                     "cost_usd": None, "ci": {"low": 0.5}}))
    inputs = {"router": csv_path, "summary": json_path}
    targets = export_results(inputs, tmp_path / "results")
    for name, path in inputs.items():
        table = read(targets[name])
        assert table.source_path.tolist() == [str(path)]
        assert table.input_sha256.tolist() == [hashlib.sha256(path.read_bytes()).hexdigest()]
        assert table.export_status.tolist() == ["available"]
    row = read(targets["router"]).iloc[0]
    assert (row["id"], row.gold, row.source, row.cost_usd) == ("001", "x^2 + X", "NA", "0")
    row = read(targets["summary"]).iloc[0]
    assert (row.accuracy, row.cost_usd, row["ci.low"]) == ("0.75", "", "0.5")


def test_missing_defaults_are_pending_not_zero(tmp_path):
    out = tmp_path / "report" / "results"
    assert main(["--input-dir", str(tmp_path / "missing"), "--output-dir", str(out)]) == 0
    assert len(list(out.glob("*.csv"))) == len(DEFAULT_INPUTS)
    for path in out.glob("*.csv"):
        table = read(path)
        assert len(table) == 1
        assert table.export_status.tolist() == ["pending"]
        assert table.export_reason.tolist() == ["missing_input"]
        assert table.input_sha256.tolist() == [""]
        assert not any("accuracy" in col for col in table)


@pytest.mark.parametrize("content,suffix", [("[]", ".json"), ("{}", ".json"),
                                           ("", ".csv"), ("id,accuracy\n", ".csv")])
def test_empty_inputs_keep_real_hash_and_pending(tmp_path, content, suffix):
    source = tmp_path / ("empty" + suffix)
    source.write_text(content)
    target = export_results({"empty": source}, tmp_path / "out")["empty"]
    row = read(target).iloc[0]
    assert row.export_status == "pending"
    assert row.export_reason == "empty_input"
    assert row.input_sha256 == hashlib.sha256(source.read_bytes()).hexdigest()


@pytest.mark.parametrize("content,suffix", [
    ('{"accuracy": NaN}', ".json"), ('{"a":1,"a":2}', ".json"),
    ('{"a.b":1,"a":{"b":2}}', ".json"), ('[1,2]', ".json"),
    ('{broken', ".json"), ('id,id\n1,2\n', ".csv"),
    ('id,cost\n001\n', ".csv"), ('source_path\nfake\n', ".csv"),
])
def test_malformed_inputs_fail_before_any_output(tmp_path, content, suffix):
    source = tmp_path / ("bad" + suffix)
    source.write_text(content)
    out = tmp_path / "out"
    with pytest.raises(ValueError):
        export_results({"missing": tmp_path / "missing.csv", "bad": source}, out)
    assert not out.exists()


def test_json_record_list_and_partial_missing(tmp_path):
    source = tmp_path / "records.json"
    source.write_text('[{"id":"001","cost_usd":0},{"id":"002","cost_usd":null}]')
    targets = export_results({"real": source, "missing": tmp_path / "absent.json"}, tmp_path / "out")
    assert read(targets["real"]).cost_usd.tolist() == ["0", ""]
    assert read(targets["missing"]).export_status.tolist() == ["pending"]


def test_no_input_overwrite_or_path_traversal(tmp_path):
    source = tmp_path / "a.csv"
    source.write_text("id\n001\n")
    with pytest.raises(ValueError, match="overwrite"):
        export_results({"a": source}, tmp_path)
    with pytest.raises(ValueError, match="Unsafe"):
        export_results({"../escape": source}, tmp_path / "out")
    assert source.read_text() == "id\n001\n"


def test_direct_script_cli_and_repeatable_override(tmp_path):
    script = Path(__file__).resolve().parents[1] / "scripts/export_report_results.py"
    out = tmp_path / "results"
    result = subprocess.run([sys.executable, str(script), "--output-dir", str(out),
                             "--input", f"val={tmp_path / 'missing.json'}"],
                            capture_output=True, text=True, cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    assert [p.name for p in out.glob("*.csv")] == ["val.csv"]
    assert read(out / "val.csv").export_status.tolist() == ["pending"]


def test_export_is_deterministic(tmp_path):
    source = tmp_path / "a.json"
    source.write_text('[{"id":"001","accuracy":0.12345678901234567}]')
    inputs = {"a": source}
    target = export_results(inputs, tmp_path / "out")["a"]
    before = target.read_bytes()
    export_results(inputs, tmp_path / "out")
    assert target.read_bytes() == before
    assert read(target).accuracy.iloc[0] == "0.12345678901234567"


def test_json_numeric_arrays_preserve_types_and_precision(tmp_path):
    source = tmp_path / "arrays.json"
    source.write_text(
        '{"scalar":0.12345678901234567890123456789,'
        '"values":[1,-2,0.12345678901234567890123456789,1e400,'
        '123456789012345678901234567890,"001",true,null,'
        '[3.50],{"weight":2.50,"label":"2.50"}]}',
        encoding="utf-8",
    )
    targets = export_results(
        {"arrays": source, "missing": tmp_path / "absent.json"}, tmp_path / "out"
    )
    row = read(targets["arrays"]).iloc[0]
    # Inspect numeric tokens without float rounding/overflow in the test reader.
    numbers = []

    def number(token):
        numbers.append(token)
        return ("number", token)

    values = json.loads(row["values"], parse_int=number, parse_float=number)
    assert numbers == [
        "1", "-2", "0.12345678901234567890123456789", "1e400",
        "123456789012345678901234567890", "3.50", "2.50",
    ]
    assert values[5:8] == ["001", True, None]
    assert values[8] == [("number", "3.50")]
    assert values[9] == {"weight": ("number", "2.50"), "label": "2.50"}
    assert row.scalar == "0.12345678901234567890123456789"
    assert row.source_path == str(source)
    assert row.input_sha256 == hashlib.sha256(source.read_bytes()).hexdigest()
    assert row.export_status == "available"
    assert read(targets["missing"]).export_status.tolist() == ["pending"]
