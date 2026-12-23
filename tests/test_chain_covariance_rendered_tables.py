"""AP651: validate actual HTML values, not the notebook's kernel variables.

Only synthetic records are used. Run All stays in memory; the source notebook
and harness are read-only. Numeric tolerance follows pandas' six-decimal HTML.
"""
import ast
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path
import statistics

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

from examples.chain_cost_pair_covariance_offline import fixed_fixture, run_example


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/chain_cost_pair_covariance_offline.ipynb"
PANELS = ("neighbor_pairs", "reverse_pairs")


class _RenderedTableParser(HTMLParser):
    """Read pandas' flat HTML table without optional lxml/html5lib packages."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.headers = []
        self.in_header = False
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "thead":
            self.in_header = True
        elif tag == "tr":
            self.row = []
        elif tag in ("th", "td"):
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag == "thead":
            self.in_header = False
        elif tag in ("th", "td") and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            (self.headers if self.in_header else self.rows).append(self.row)
            self.row = None


def _read_table(html):
    parser = _RenderedTableParser()
    parser.feed(html)
    parser.close()
    header = parser.headers[0]
    rows = parser.rows
    assert len(parser.headers) in (1, 2)
    if len(parser.headers) == 2:
        # pandas emits the named index as a separate header, not a data row.
        assert all(value == "" for value in parser.headers[1][1:])
    assert rows and all(len(row) == len(header) for row in rows)
    table = pd.DataFrame([row[1:] for row in rows],
                         columns=header[1:], index=[row[0] for row in rows])
    # Match pandas' numeric inference without changing tuple/ID text columns.
    for column in table:
        try:
            table[column] = pd.to_numeric(table[column], errors="raise")
        except ValueError:
            pass
    return table


def test_stdlib_parser_preserves_named_index_values_and_escaped_text():
    original = pd.DataFrame({"value": [1.25, -2.5],
                             "ids": ["('a', 'b')", "x < y & z"]},
                            index=pd.Index(["first", "second"], name="panel"))
    parsed = _read_table(original.to_html())
    assert list(parsed.index) == list(original.index)
    assert list(parsed.columns) == list(original.columns)
    assert parsed.value.tolist() == original.value.tolist()
    assert parsed.ids.tolist() == original.ids.tolist()


@pytest.fixture(scope="module")
def rendered(tmp_path_factory):
    scratch = tmp_path_factory.mktemp("ap651")
    original = NOTEBOOK.read_bytes()
    notebook = nbformat.reads(original.decode(), as_version=4)
    for cell in notebook.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    # This cell runs after the fresh kernel's transport has initialized. Block
    # outbound sockets and the project's model factory, not Jupyter startup.
    guard = f'''
import sys, socket
sys.path.insert(0, {str(ROOT)!r})
from unittest.mock import patch
import src.chains.chain as _chain
def _deny(*args, **kwargs):
    raise RuntimeError("AP651 offline guard")
_guards = [patch.object(socket, 'create_connection', _deny),
           patch.object(socket.socket, 'connect', _deny),
           patch.object(socket.socket, 'connect_ex', _deny),
           patch.object(_chain, '_default_client_factory', _deny)]
for _guard in _guards:
    _guard.start()
for _probe in (lambda: socket.create_connection(('192.0.2.1', 443)),
               lambda: _chain._default_client_factory('pro')):
    try:
        _probe()
    except RuntimeError as _error:
        assert str(_error) == 'AP651 offline guard'
    else:
        raise AssertionError('offline guard not installed')
'''
    notebook.cells.insert(0, nbformat.v4.new_code_cell(guard))
    # Run with cwd in tmp_path: any relative file output is confined there.
    # The notebook discovers ROOT from cwd, so supply its normal root explicitly
    # in the in-memory source only (no change to notebook on disk).
    for cell in notebook.cells[1:]:
        if cell.cell_type == "code":
            cell.source = cell.source.replace("ROOT = Path.cwd()", f"ROOT = Path({str(ROOT)!r})")
    executed = NotebookClient(
        notebook, timeout=180, kernel_name="python3",
        resources={"metadata": {"path": str(scratch)}},
    ).execute()
    assert NOTEBOOK.read_bytes() == original
    outputs = [o for c in executed.cells if c.cell_type == "code" for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    html = [o["data"]["text/html"] for o in outputs
            if "text/html" in o.get("data", {}) and "<table" in o["data"]["text/html"]]
    assert len(html) == 6  # provenance, source hashes, manifest, marginals, variance, CI
    return html


def _tables(html):
    tables = [_read_table(text) for text in html]
    manifest, marginal, variance, interval = tables[2:]
    assert list(variance.index) == list(interval.index) == list(PANELS)
    assert len(manifest) == 8 and len(marginal) == 4
    assert not manifest.isna().any().any()
    assert not marginal.isna().any().any()
    assert not variance.isna().any().any()
    assert not interval.isna().any().any()
    return manifest, marginal, variance, interval


def _close(actual, expected):
    # pandas' default float rendering rounds to six places; near zero use
    # absolute error, not a broad relative tolerance that hides changed values.
    assert float(actual) == pytest.approx(float(expected), rel=0, abs=0.00000051)


def _validate(html):
    manifest, marginal, variance, interval = _tables(html)
    panels = fixed_fixture()
    expected_manifest = pd.DataFrame(panels[PANELS[0]]["group_manifest"])
    assert panels[PANELS[0]]["group_manifest"] == panels[PANELS[1]]["group_manifest"]
    seen = []
    assert list(manifest["group"]) == sorted(expected_manifest["group"].unique())
    for _, row in manifest.iterrows():
        expected = expected_manifest[expected_manifest["group"] == row["group"]]
        assert row["split"] == "synthetic"
        assert row["n_variants"] == len(expected) == 2
        ids = ast.literal_eval(row["variant_ids"])
        assert ids == tuple(expected["id"])
        seen.extend(ids)
    assert len(seen) == len(set(seen)) == 16
    assert set(seen) == set(expected_manifest["id"])

    assert list(zip(marginal.panel, marginal.config)) == [
        (p, c) for p in PANELS for c in ("C2", "C2-mix")]
    harness = {r["panel"]: r for r in run_example()["rows"]}
    variances = {}
    for panel in PANELS:
        records = panels[panel]["records"]
        # Independent identity join: deliberately not analyze_panel/pivot or
        # notebook variables, and insensitive to log row order.
        by_config = {c: {r["id"]: r["cost_usd"] for r in reversed(records)
                         if r["config"] == c} for c in ("C2", "C2-mix")}
        assert set(by_config["C2"]) == set(by_config["C2-mix"]) == set(seen)
        x = [by_config["C2"][i] for i in sorted(seen)]
        y = [by_config["C2-mix"][i] for i in sorted(seen)]
        delta = [r - l for l, r in zip(x, y)]
        for config in by_config:
            row = marginal[(marginal.panel == panel) & (marginal.config == config)].iloc[0]
            costs = list(by_config[config].values())
            assert row.n_ids == len(costs) == 16
            assert ast.literal_eval(row.sorted_cost_multiset_synthetic_usd) == tuple(sorted(costs))
            _close(row.mean_synthetic_usd_per_question, statistics.mean(costs))
        vx, vy = statistics.variance(x), statistics.variance(y)
        cov, vd = statistics.covariance(x, y), statistics.variance(delta)
        group_deltas = [statistics.mean(
            by_config["C2-mix"][i] - by_config["C2"][i]
            for i in expected_manifest[expected_manifest["group"] == g]["id"])
            for g in sorted(expected_manifest["group"].unique())]
        expected = dict(n_rows=16, n_log_rows=32, n_groups=8,
                        left_mean=statistics.mean(x), right_mean=statistics.mean(y),
                        mean_delta=statistics.mean(delta), sample_variance_left=vx,
                        sample_variance_right=vy, sample_covariance=cov,
                        sample_variance_delta=vd, variance_from_covariance=vx + vy - 2 * cov,
                        exact_cluster_bootstrap_mean_variance=statistics.pvariance(group_deltas) / 8)
        assert set(variance.columns) == set(expected)
        for column, value in expected.items():
            _close(variance.loc[panel, column], value)
        assert statistics.mean(delta) == 0
        _close(vd, vx + vy - 2 * cov)
        # Also reconcile the displayed identity, allowing propagated rounding.
        v = variance.loc[panel]
        assert abs(v.sample_variance_delta - (
            v.sample_variance_left + v.sample_variance_right - 2 * v.sample_covariance)) <= 0.0000021
        variances[panel] = v.sample_variance_delta
        h = harness[panel]
        ci_expected = {key: h[key] for key in (
            "mean_delta", "ci95_low", "ci95_high", "n_rows", "n_groups", "seed", "n_bootstrap")}
        ci_expected["width_synthetic_usd_per_question"] = h["ci95_high"] - h["ci95_low"]
        assert set(interval.columns) == set(ci_expected)
        for column, value in ci_expected.items():
            _close(interval.loc[panel, column], value)
        assert h["seed"] == 541 and h["n_bootstrap"] == 2000 and h["n_groups"] == 8
    assert variances["reverse_pairs"] / variances["neighbor_pairs"] == pytest.approx(21, abs=0.00001)


def test_rendered_values_match_manifest_independent_pairing_and_harness(rendered):
    _validate(rendered)


@pytest.mark.parametrize("mutation", ["covariance", "n_groups", "panel_labels"])
def test_validator_rejects_corrupted_rendered_output(rendered, mutation):
    corrupted = deepcopy(rendered)
    index = 5 if mutation == "n_groups" else 4
    table = _read_table(corrupted[index])
    if mutation == "covariance":
        table.loc["neighbor_pairs", "sample_covariance"] += 1
    elif mutation == "n_groups":
        table.loc["neighbor_pairs", "n_groups"] = 7
    else:
        table.index = table.index[::-1]
    corrupted[index] = table.to_html()
    with pytest.raises(AssertionError):
        _validate(corrupted)
