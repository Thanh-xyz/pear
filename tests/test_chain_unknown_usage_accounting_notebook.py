"""AP411 independent declared-ledger oracle, offline only."""
from decimal import Decimal
import json
from pathlib import Path
from unittest.mock import Mock

import nbformat
import pandas as pd
import pytest

from notebooks.chain_unknown_usage_accounting_view import (
    TOKENS, execute_cases, fixture_sha256, fixtures, plot_accounting, tables,
)

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    guard = Mock(side_effect=AssertionError("AP411 network/default forbidden"))
    for target in ("src.chains.chain._default_client_factory", "socket.socket.connect",
                   "socket.socket.connect_ex", "socket.create_connection", "socket.getaddrinfo"):
        monkeypatch.setattr(target, guard)
    yield guard
    guard.assert_not_called()


@pytest.mark.parametrize("case", fixtures(), ids=lambda c: c.case)
def test_declared_ledger_oracle(case):
    result = execute_cases([case])[case.case]
    # Oracle uses integer-cent declarations, NOT production traces or sum helper.
    cents = [r["declared_cost_cents"] for r in case.ledger]
    if any(c is None for c in cents):
        assert result.cost_usd is None
    else:
        expected = sum(Decimal(c) / 100 for c in cents)
        assert result.cost_usd == pytest.approx(float(expected))
    for actual, expected in zip(result.traces, case.expected_traces):
        for key, value in expected.items():
            assert getattr(actual, key) == value
    for name in TOKENS:
        observations = [r[name] for r in case.expected_traces]
        assert getattr(result, name) == (None if None in observations else sum(observations))
    assert result.total_calls == len(case.responses)
    assert result.verify_loops == (2 if len(case.responses) == 5 else (1 if case.config == "C2" else 0))
    if case.config == "C2":
        assert result.verify_passed is True
    json.dumps(result.to_dict(), allow_nan=False)


def test_fixture_coverage_and_provenance():
    cases = fixtures()
    assert len(cases) == 22 and len({c.case for c in cases}) == 22
    assert fixture_sha256(cases) == fixture_sha256(fixtures())
    for step in ("analyze", "solve", "verify"):
        for mode in ("usage_missing", "cost_missing"):
            assert f"C2/{mode}/{step}" in {c.case for c in cases}
    assert len([c for c in cases if len(c.responses) == 5]) == 4


def test_subtotals_and_zero_are_not_unknown():
    cases = fixtures()
    trace, summary, ledger = tables(cases, execute_cases(cases))
    assert len(trace) == 54 and len(ledger) == 57
    assert summary.total_usd.isna().sum() == 15
    assert set(trace.review_status) == {"not_reviewed"}
    assert set(summary.basis) == {"synthetic/declared"}
    for case in cases:
        row = summary.set_index("case").loc[case.case]
        declared_trace_costs = [r["cost_usd"] for r in case.expected_traces if r["cost_usd"] is not None]
        if declared_trace_costs:
            assert row.trace_known_subtotal_usd == pytest.approx(sum(declared_trace_costs))
        else:
            assert pd.isna(row.trace_known_subtotal_usd)  # no observations != free
        if "/zero" in case.case:
            assert row.total_usd == 0 and row.total_state == "known"
    retry = trace[trace.case == "C2/retry_first_usage_missing/solve"]
    assert retry[retry.step == "solve"].cost_state.tolist() == ["unknown", "known"]
    internal = trace[trace.case == "C2/prior_provider_unknown/solve"]
    first = internal[(internal.step == "solve") & (internal.attempt == 1)].iloc[0]
    assert first.cost_state == "unknown" and first.usage_state == "known"


def test_figure_has_units_legends_and_no_unknown_total_marker():
    import matplotlib
    matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt
    cases = fixtures()
    _, summary, _ = tables(cases, execute_cases(cases))
    fig = plot_accounting(summary)
    money, count = fig.axes
    assert money.get_xlim()[0] == count.get_xlim()[0] == 0
    assert "USD" in money.get_xlabel() and "calls" in count.get_xlabel()
    assert len(money.lines) == summary.total_usd.notna().sum() == 7
    assert len([t for t in money.texts if t.get_text() == "total unknown"]) == 15
    assert all(ax.get_legend() is not None for ax in fig.axes)
    fig.canvas.draw()
    plt.close(fig)


def test_notebook_imports_shared_view_and_has_no_live_client():
    nb = nbformat.read(ROOT / "notebooks/chain_unknown_usage_accounting_offline.ipynb", as_version=4)
    nbformat.validate(nb)
    code = "\n".join(c.source for c in nb.cells if c.cell_type == "code")
    assert "chain_unknown_usage_accounting_view" in code
    assert "execute_cases(cases)" in code
    assert "Decimal" in code and "declared_cost_cents" in code
    assert "get_client(" not in code and "load_dotenv" not in code
    # Execute code cells under network guards too; Run All is checked separately.
    scope = {"__name__": "__main__"}
    for cell in nb.cells:
        if cell.cell_type == "code":
            exec(compile(cell.source, "AP411-notebook", "exec"), scope)
    assert scope["summary"].total_usd.isna().sum() == 15
