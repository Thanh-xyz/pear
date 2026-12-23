"""AP130 notebook contracts: no network/client, shared diagnostics only."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import socket

import nbformat
import pandas as pd
import pytest

from eval.llm_router_diagnostics import summarize_llm_router_observations

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/63_llm_router_diagnostics_offline.ipynb"


@pytest.fixture(scope="module")
def executed(tmp_path_factory):
    ns = {"__name__": "__main__", "ARTIFACT_ROOT": tmp_path_factory.mktemp("ap130")}
    def denied(*args, **kwargs):
        raise AssertionError("Offline only: network/routing/client forbidden")
    nb = nbformat.read(NOTEBOOK, 4)
    nbformat.validate(nb)
    with pytest.MonkeyPatch.context() as patch:
        for target, attr in ((socket.socket, "connect"), (socket.socket, "connect_ex"),
                             (socket, "create_connection"), (socket, "getaddrinfo")):
            patch.setattr(target, attr, denied)
        patch.setattr("src.routers.llm_router._default_client_factory", denied)
        patch.setattr("src.routers.llm_router.LLMRouter.route_with_telemetry", denied)
        patch.setattr("src.routers.llm_router.LLMRouter.route", denied)
        for cell in nb.cells:
            if cell.cell_type == "code":
                exec(compile(cell.source, str(NOTEBOOK), "exec"), ns)
    return ns


def test_exact_counts_and_delegation(executed):
    ns = executed
    table = ns["table"]
    pd.testing.assert_frame_equal(table, summarize_llm_router_observations(ns["records"]))
    assert len(ns["records"]) == 32 and len(table) == 8
    assert set(table.source) == {"synthetic_A", "synthetic_B"}
    assert set(table.split) == {"synthetic_train", "synthetic_val"}
    assert set(table.router_tier) == {"local", "flash"}
    assert all(r["review_status"] == "not_reviewed" for r in ns["records"])
    for row in table.to_dict("records"):
        assert row["n_total"] == 4
        for name, count in (("valid_rating", 2), ("parse_error", 1), ("client_error", 1), ("fallback", 2)):
            assert row[f"n_{name}"] == count
            assert row[f"{name}_denominator"] == 4
            assert row[f"{name}_rate"] == count / 4
        assert row["cost_usd_known_subtotal"] == .02
        assert row["cost_usd_strict_total"] is None
        assert row["cost_usd_unknown_count"] == row["cost_usd_known_count"] == 2
        assert row["cost_usd_coverage"] == row["latency_s_coverage"] == .5
        scale = 1 if row["router_tier"] == "local" else 2
        assert row["latency_s_p50"] == 2 * scale
        assert row["latency_s_p95"] == pytest.approx(2.9 * scale)
        assert row["thinking_tokens_known_subtotal"] is row["thinking_tokens_strict_total"] is None
        assert row["thinking_tokens_unknown_count"] == 4


def test_filters_and_single_configuration(executed):
    ns = executed
    assert len(ns["filtered"]) == 1 and ns["filtered"].iloc[0].n_total == 4
    assert ns["empty_scope"].empty
    assert ns["empty_scope"].columns.tolist() == ns["table"].columns.tolist()
    rows = deepcopy(ns["records"])
    rows[0]["threshold"] = .7
    with pytest.raises(ValueError, match="One run/threshold"):
        ns["summarize_scope"](rows)
    rows = deepcopy(ns["records"])
    rows[0]["run_id"] = "another-run"
    with pytest.raises(ValueError, match="One run/threshold"):
        ns["summarize_scope"](rows)


@pytest.mark.parametrize("change", [{"parse_error": True}, {"error": "timeout"}, {"difficulty": None}])
def test_inconsistent_observations_rejected(executed, change):
    row = deepcopy(executed["records"][0])
    row["observation"].update(change)
    with pytest.raises(ValueError, match="Inconsistent"):
        executed["summarize_scope"]([row])


@pytest.mark.parametrize("field", ["cost_usd", "latency_s", "input_tokens", "output_tokens", "thinking_tokens"])
@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf")])
def test_nonfinite_rejected(executed, field, bad):
    row = deepcopy(executed["records"][0])
    row["observation"][field] = bad
    with pytest.raises(ValueError, match="finite measurement"):
        executed["summarize_scope"]([row])


def test_known_zero_all_unknown_and_error_fallback(executed):
    ns = executed
    zero = ns["summarize_scope"]([ns["records"][0]]).iloc[0]
    assert zero.cost_usd_strict_total == 0 and zero.cost_usd_coverage == 1
    missing = deepcopy(ns["records"][0])
    missing["observation"].update(cost_usd=None, latency_s=None)
    unknown = ns["summarize_scope"]([missing]).iloc[0]
    assert unknown.cost_usd_known_subtotal is unknown.cost_usd_strict_total is None
    assert unknown.latency_s_p50 is unknown.latency_s_p95 is None
    valid_pro = ns["summarize_scope"]([ns["records"][1]]).iloc[0]
    assert valid_pro.n_valid_rating == 1 and valid_pro.n_fallback == 0
    bad = deepcopy(ns["records"][2])
    bad["chosen_tier"] = 0
    with pytest.raises(ValueError, match="Pro fallback"):
        ns["summarize_scope"]([bad])


def test_artifacts_and_axes(executed):
    ns = executed
    out = ns["OUT"]
    manifest = json.loads((out / "manifest.json").read_text())
    assert len(manifest) == 9
    for name, digest in manifest.items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == digest
    assert ns["fixture_sha256"] == ns["content_hash"](json.loads((out / "fixture.json").read_text()))
    summary = json.loads((out / "summary.json").read_text())
    assert all(r["cost_usd_strict_total"] is None for r in summary)
    for ax in (ns["ax_counts"], ns["ax_coverage"], ns["ax_latency"]):
        assert ax.get_ylim()[0] == 0
        assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend() is not None
    for name in ("outcomes_by_source.png", "telemetry_coverage.png", "latency_known_only.png"):
        assert (out / name).read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


def test_saved_clean_run_all():
    nb = nbformat.read(NOTEBOOK, 4)
    counts = []
    for cell in nb.cells:
        if cell.cell_type == "code":
            assert cell.execution_count is not None
            counts.append(cell.execution_count)
            assert not any(output.output_type == "error" for output in cell.outputs)
    assert counts == list(range(1, len(counts) + 1))
    assert sum(output.output_type == "display_data" for cell in nb.cells if cell.cell_type == "code"
               for output in cell.outputs) >= 6
