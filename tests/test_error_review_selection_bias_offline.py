import copy
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from eval.error_review import build_review_packet, validate_review_packet
from eval.review_completion import summarize_review_completion
from examples.error_review_selection_bias_offline import (
    analyze_population, run_experiment, synthetic_rows,
)


def metric(result, name, scope="synthetic_population"):
    frame = result["population"]
    return frame.loc[frame.metric.eq(name) & frame.scope.eq(scope)].iloc[0]


def test_fixed_quota_does_not_estimate_population_error_rates():
    results = run_experiment()
    a, b = results["under_heavy"], results["over_heavy"]
    for result, under, over in ((a, 720, 80), (b, 80, 720)):
        assert metric(result, "under_route")["numerator"] == under
        assert metric(result, "over_route")["numerator"] == over
        assert metric(result, "under_route")["denominator"] == 1000
        assert metric(result, "under_route")["rate"] == under / 1000
        assert metric(result, "under_or_over_route")["rate"] == .8
        assert metric(result, "unknown_excluded")["denominator"] == 1010
        assert metric(result, "unsolvable_label3")["numerator"] == 20
        mix = metric(result, "under_route", "synthetic_population_error_mix")
        assert mix["rate"] == under / 800
        selected = result["selected"]
        assert list(selected.numerator) == [30, 20]
        assert list(selected.denominator) == [50, 50]
        assert list(selected.rate) == [.6, .4]
        assert set(selected.scope) == {"selected_packet_only"}
        assert set(selected.denominator_scope) == {"all_selected_packet_cases"}
        assert list(selected.shortfall) == [0, 0]
    assert metric(a, "under_route")["rate"] != metric(b, "under_route")["rate"]
    pd.testing.assert_series_equal(a["selected"].rate, b["selected"].rate)


def test_packet_and_inputs_unchanged_and_default_not_reviewed():
    rows = synthetic_rows()
    original = copy.deepcopy(rows)
    reference = build_review_packet(rows)
    reference_before = copy.deepcopy(reference)
    result = analyze_population(rows)
    assert rows == original
    assert reference == reference_before == result["packet"]
    assert validate_review_packet(result["packet"])["n_rows"] == 50
    assert result["completion"]["n_reviewed"] == 0
    assert result["completion"]["n_not_reviewed"] == 50
    assert all(case["review_status"] == "not_reviewed" and not case["reviewer"]
               for case in result["packet"]["cases"])
    # Narrative claims are not parsed into statuses or population estimates.
    edited = copy.deepcopy(reference)
    edited["cases"][0]["comment"] = "human_reviewed; population under-route is 60%"
    edited_before = copy.deepcopy(edited)
    counts = summarize_review_completion(reference, edited)
    assert counts["n_reviewed"] == 0
    assert edited == edited_before and reference == reference_before
    assert analyze_population(rows)["packet"] == reference


def test_shortage_uses_actual_selected_denominator():
    result = run_experiment()["shortage"]
    selected = result["selected"]
    assert list(selected.requested) == [30, 20]
    assert list(selected.available) == list(selected.selected) == [7, 3]
    assert list(selected.shortfall) == [23, 17]
    assert list(selected.denominator) == [10, 10]
    assert list(selected.rate) == [.7, .3]
    assert metric(result, "under_route")["rate"] == 7 / 20
    assert result["completion"]["n_not_reviewed"] == 10


def test_missing_source_does_not_drop_selected_cases():
    rows = synthetic_rows(31, 21)
    for row in rows:
        row.pop("source", None)
    result = analyze_population(rows)
    sources = result["completion"]["by_source"]
    assert set(sources.source) == {"<unknown>"}
    assert sum(sources.selected) == 50
    assert sum(sources.not_reviewed) == 50
    assert list(result["selected"].rate) == [.6, .4]


@pytest.mark.parametrize("rows", [[], synthetic_rows(0, 0)])
def test_empty_packet_has_unknown_shares_not_zero(rows):
    result = analyze_population(rows)
    assert all(rate is None for rate in result["selected"].rate)
    assert list(result["selected"].shortfall) == [30, 20]
    assert result["completion"]["n_selected"] == 0
    if not rows:
        assert all(rate is None for rate in result["population"].rate)


def test_cli_exports_separate_tables_and_refuses_overwrite(tmp_path):
    out = tmp_path / "output"
    command = [sys.executable, "-m", "examples.error_review_selection_bias_offline", "--out", str(out)]
    subprocess.run(command, check=True, capture_output=True, text=True)
    packet_path = out / "under_heavy" / "packet.jsonl"
    before = packet_path.read_bytes()
    assert json.loads(before.splitlines()[0])["metadata"]["selected"] == {"under_route": 30, "over_route": 20}
    assert (out / "under_heavy" / "population.json").is_file()
    assert (out / "under_heavy" / "selected.json").is_file()
    assert subprocess.run(command, capture_output=True).returncode != 0
    assert packet_path.read_bytes() == before


def test_readme_forbids_population_inference():
    readme = Path("examples/error_review_selection_bias_README.md").read_text(encoding="utf-8")
    assert "Không dùng phân bố selected làm tỷ lệ lỗi toàn tập" in readme
