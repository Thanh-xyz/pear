"""Saved clean-kernel notebook evidence, synthetic fixture and helper parity."""
import copy
import hashlib
import json
from pathlib import Path

import nbformat
import pytest

from eval.route_error_impact import summarize_route_error_impact

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/processed/autopilot/20261222-sol2/artifacts/AP136"
NB = ROOT / "notebooks/64_route_error_impact_offline.ipynb"


def load(name):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def hash_contract():
    nb = nbformat.read(NB, as_version=4)
    cell = next(c for c in nb.cells if "fixture-hash-contract" in c.metadata.get("tags", []))
    namespace = {}
    exec(compile(cell.source, str(NB), "exec"), namespace)
    return namespace


def test_fixture_pinned_hash_and_mutation_detection():
    contract = hash_contract()
    fixture = load("fixture.json")
    manifest = load("manifest.json")
    contract["verify_fixture"](fixture, manifest["fixture_sha256"])
    nb = nbformat.read(NB, as_version=4)
    assert f'EXPECTED_FIXTURE_SHA256 = "{manifest["fixture_sha256"]}"' in "\n".join(c.source for c in nb.cells)
    assert fixture["seed"] == 136 and fixture["synthetic_only"] is True
    assert len(fixture["rows"]) == 14
    assert all(r["review_status"] == "not_reviewed" for r in fixture["rows"])
    changed = copy.deepcopy(fixture)
    changed["rows"][0]["correct_local"] = "tampered"
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        contract["verify_fixture"](changed, manifest["fixture_sha256"])


@pytest.mark.parametrize("name", ["overall", "by_source", "by_label", "by_source_label"])
def test_saved_tables_equal_helper_and_denominators(name):
    result = summarize_route_error_impact(load("fixture.json")["rows"])
    expected = [result[name]] if name == "overall" else result[name].to_dict("records")
    actual = load(f"{name}.json")
    assert actual == expected
    for metric in ("n_total", "n_valid", "unknown_excluded", "under_route", "over_route", "unsolvable_label3"):
        assert sum(row[metric] for row in actual) == result["overall"][metric]
    for row in actual:
        assert row["n_valid"] + row["unknown_excluded"] == row["n_total"]
        for route in ("exact", "under_route", "over_route", "unsolvable_label3"):
            assert sum(row[f"{route}_{outcome}"] for outcome in ("correct", "wrong", "unknown")) == row[route]


def test_required_edge_cases_remain_unknown_not_zero():
    result = summarize_route_error_impact(load("fixture.json")["rows"])
    s = result["overall"]
    assert (s["n_total"], s["n_valid"], s["unknown_excluded"]) == (14, 12, 2)
    assert [s[f"under_route_{o}"] for o in ("correct", "wrong", "unknown")] == [2, 1, 1]
    assert s["unsolvable_label3"] == 2
    assert s["over_route_cost_known_count"] == s["unknown_wasted_cost_count"] == 2
    assert s["over_route_cost_coverage"] == 0.5
    assert s["over_route_wasted_cost_usd"] is None
    assert s["known_wasted_cost_usd"] == pytest.approx(0.008)
    assert s["known_net_cost_delta_usd"] == pytest.approx(0.006)
    assert "<missing>" in set(result["by_source"].source)
    assert "<unknown>" in set(result["by_label"].label)


def test_artifact_manifest_hashes_and_pngs():
    manifest = load("manifest.json")
    assert len(manifest["files"]) == 11
    for name, expected in manifest["files"].items():
        path = OUT / name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected
        if path.suffix == ".png":
            assert path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
            assert path.stat().st_size > 10000
    for name, expected in manifest["helpers"].items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected


def test_saved_notebook_execution_and_figures():
    nb = nbformat.read(NB, as_version=4)
    code = [c for c in nb.cells if c.cell_type == "code"]
    assert all(c.execution_count is not None for c in code)
    assert [c.execution_count for c in code] == list(range(1, len(code) + 1))
    outputs = [o for c in code for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    assert sum("image/png" in o.get("data", {}) for o in outputs) >= 2
    source = "\n".join(c.source for c in code)
    assert 'summary = summarize_route_error_impact(fixture["rows"])' in source
    assert "classify_route_error" not in source
    prose = "\n".join(c.source for c in nb.cells if c.cell_type == "markdown")
    for phrase in ("not_reviewed", "30 under-route / 20 over-route remains open", "không đồng nghĩa trả sai", "Không suy luận nhân quả"):
        assert phrase in prose
