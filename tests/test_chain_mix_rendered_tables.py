"""AP662: reconcile actual Styler HTML, not merely notebook namespaces.

No UUID/CSS selector or optional HTML parsing dependency is required. Fresh
outputs come from a clean kernel with network/default clients denied throughout.
"""
from copy import deepcopy
from dataclasses import dataclass
from html.parser import HTMLParser
import json
from pathlib import Path
import socket

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

from examples import chain_mix_policy_offline as harness


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/chain_mix_policy_offline.ipynb"


class TableParser(HTMLParser):
    """Read visible cell text and spans; ignore styles and arbitrary table IDs."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.sections = {"thead": [], "tbody": []}
        self.section = self.cell = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag in self.sections:
            self.section = tag
        elif tag == "tr" and self.section:
            self.sections[self.section].append([])
        elif tag in ("td", "th") and self.section:
            self.cell = [dict(attrs), []]

    def handle_data(self, text):
        if self.cell is not None:
            self.cell[1].append(text)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            attrs, text = self.cell
            self.sections[self.section][-1].append((attrs, "".join(text).strip()))
            self.cell = None
        elif tag == self.section:
            self.section = None


def expand(rows):
    """Expand rowspan/colspan, including sparsified MultiIndex headings."""
    grid = {}
    for r, cells in enumerate(rows):
        col = 0
        for attrs, text in cells:
            while (r, col) in grid:
                col += 1
            for dr in range(int(attrs.get("rowspan", 1))):
                for dc in range(int(attrs.get("colspan", 1))):
                    assert (r + dr, col + dc) not in grid
                    grid[r + dr, col + dc] = (attrs, text)
            col += int(attrs.get("colspan", 1))
    return [[grid[r, c] for c in range(max(c for rr, c in grid if rr == r) + 1)]
            for r in range(len(rows))]


@dataclass
class VisibleTable:
    columns: list
    index: list
    values: list


def parse_table(html):
    parser = TableParser(html)
    head, body = (expand(parser.sections[s]) for s in ("thead", "tbody"))
    assert head and body
    positions = [i for i, (a, _) in enumerate(body[0])
                 if "data" in a.get("class", "").split()]
    columns = [tuple(row[i][1] for row in head
                     if "col_heading" in row[i][0].get("class", "").split())
               for i in positions]
    index = [tuple(t for a, t in row if "row_heading" in a.get("class", "").split())
             for row in body]
    return VisibleTable(columns, index, [[row[i][1] for i in positions] for row in body])


def visible(value):
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return "unknown"
    if isinstance(value, float):
        return f"{value:.6f}"
    # Styler's default escape=None emits strings as HTML (some prompt templates
    # contain angle-bracket placeholders). Compare their visible HTML text, not
    # hidden markup, exactly as for the actual td fragment.
    class Text(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.parts = []

        def handle_data(self, data):
            self.parts.append(data)

    parser = Text()
    parser.feed(str(value))
    return "".join(parser.parts).strip()


def assert_visible(html, frame):
    table = parse_table(html)
    cols = [c if isinstance(c, tuple) else (c,) for c in frame.columns]
    idx = [i if isinstance(i, tuple) else (i,) for i in frame.index]
    assert table.columns == [tuple(map(str, c)) for c in cols]
    assert table.index == [tuple(map(str, i)) for i in idx]
    assert table.values == [[visible(v) for v in row] for row in frame.itertuples(index=False, name=None)]
    return table


def html_tables(nb):
    return [o["data"]["text/html"] for c in nb.cells if c.cell_type == "code"
            for o in c.outputs if "text/html" in o.get("data", {})]


@pytest.fixture(scope="module")
def oracle():
    """Independent schedules -> totals, gold, dispatch and traces -> display rows."""
    def denied(*args, **kwargs):
        raise AssertionError("AP662: network/default client forbidden")

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("src.chains.chain._default_client_factory", denied)
        mp.setattr(socket.socket, "connect", denied)
        mp.setattr(socket.socket, "connect_ex", denied)
        mp.setattr(socket, "create_connection", denied)
        mp.setattr(socket, "getaddrinfo", denied)
        payload = harness.run_example()
    fixture = harness.fixed_fixture()
    assert payload["fixture_sha256"] == harness.fixture_hash(fixture)
    rows, calls, pairs = [], [], []
    for case in fixture["cases"]:
        pair = dict(id=case["id"], gold=case["gold"])
        for config, schedule in case["schedules"].items():
            run = next(r for r in payload["runs"] if (r["id"], r["config"]) == (case["id"], config))
            assert len(schedule) == len(run["ledger"]) == len(run["result"]["traces"])
            solves = [c for c in schedule if c["step"] == "solve"]
            verifies = [c for c in schedule if c["step"] == "verify"]
            row = dict(id=case["id"], config=config,
                       correct=solves[-1]["response"]["text"] == "Đáp án: " + case["gold"],
                       verify_passed=json.loads(verifies[-1]["response"]["text"])["hop_le"],
                       verify_loops=len(verifies), calls=len(schedule))
            for metric in harness.METRICS:
                values = [c["response"].get(metric) for c in schedule]
                missing = sum(v is None for v in values)
                row[metric] = None if missing else sum(values)
                row[metric + "_unknown_calls"] = missing
                if missing:
                    assert run["result"][metric] is None
                else:
                    assert run["result"][metric] == pytest.approx(row[metric])
            rows.append(row)
            pair.update({config + "_" + k: v for k, v in row.items() if k not in ("id", "config")})
            for i, (expected, call, trace) in enumerate(zip(schedule, run["ledger"], run["result"]["traces"]), 1):
                tier = "pro" if config == "C2" or expected["step"] == "solve" else "flash"
                assert expected["tier"] == call["actual_tier"] == trace["tier"] == tier
                assert (expected["step"], expected["attempt"]) == (trace["step"], trace["attempt"]) == (call["step"], call["attempt"])
                assert trace["text"] == expected["response"]["text"]
                calls.append(dict(id=case["id"], config=config, call_index=i,
                                  step=expected["step"], attempt=expected["attempt"],
                                  expected_tier=tier, tier=tier, trace_tier=tier,
                                  prompt=call["prompt"], response=expected["response"]["text"],
                                  review_status="not_reviewed",
                                  **{m: expected["response"].get(m) for m in harness.METRICS}))
        a, b = rows[-2:]
        pair["mix_minus_c2_cost_usd"] = (None if any(r["cost_usd"] is None for r in (a, b))
                                          else b["cost_usd"] - a["cost_usd"])
        pairs.append(pair)
    summaries = []
    for config in ("C2", "C2-mix"):
        subset = [r for r in rows if r["config"] == config]
        cost = [r["cost_usd"] for r in subset if r["cost_usd"] is not None]
        latency = [r["latency_s"] for r in subset if r["latency_s"] is not None]
        summaries.append(dict(config=config, n=len(subset),
                              accuracy=sum(r["correct"] for r in subset) / len(subset),
                              correctness_known_n=len(subset), correctness_unknown_n=0,
                              mean_cost_known_usd=sum(cost) / len(cost), cost_known_n=len(cost),
                              cost_unknown_n=len(subset)-len(cost),
                              synthetic_latency_p50_s=float(pd.Series(latency).quantile(.5)),
                              synthetic_latency_p95_s=float(pd.Series(latency).quantile(.95)),
                              latency_known_n=len(latency), latency_unknown_n=len(subset)-len(latency),
                              verify_loops_total=sum(r["verify_loops"] for r in subset)))
    reconciliation = pd.DataFrame(rows, dtype=object)
    columns = ["id", "config", "calls", "verify_loops", "correct", "verify_passed"]
    for m in harness.METRICS:
        columns.extend([m, m + "_unknown_calls"])
    reconciliation = reconciliation[columns].copy()
    reconciliation["ledger_calls"] = [len(r["ledger"]) for r in payload["runs"]]
    reconciliation["trace_calls"] = [len(r["result"]["traces"]) for r in payload["runs"]]
    assert len(rows) == 10 and len(calls) == 46
    return dict(summary=pd.DataFrame(summaries, dtype=object),
                paired=pd.DataFrame(pairs, dtype=object),
                calls=pd.DataFrame(calls, dtype=object), reconciliation=reconciliation)


@pytest.fixture(scope="module")
def fresh():
    nb = nbformat.read(NOTEBOOK, 4)
    for c in nb.cells:
        if c.cell_type == "code":
            c.outputs = []
            c.execution_count = None
    nb.cells.insert(0, nbformat.v4.new_code_cell("""
from unittest.mock import patch as _patch
def _denied(*args, **kwargs):
    raise AssertionError('AP662: offline guard')
_guards = [_patch(target, _denied) for target in (
    'socket.socket.connect', 'socket.socket.connect_ex',
    'socket.create_connection', 'socket.getaddrinfo')]
for _guard in _guards:
    _guard.start()
"""))
    # Bootstrap src via the notebook, then its own guarded run; retain the default
    # client denial after that cell too (filters must not instantiate a client).
    nb.cells.append(nbformat.v4.new_code_cell("""
_client_guard = _patch('src.chains.chain._default_client_factory', _denied)
_client_guard.start()
show_synthetic(filter_pairs(), 'AP662 all paired rows')
show_synthetic(filter_cached(), 'AP662 all 46 ledger calls')
show_synthetic(filter_pairs('missing_telemetry'), 'AP662 unknown pair')
# Prove guards are active without any network request.
import socket as _socket
import src.chains.chain as _chain
for _fn, _args in ((_socket.create_connection, (('invalid', 1),)),
                   (_chain._default_client_factory, ('pro',))):
    try:
        _fn(*_args)
    except AssertionError as _error:
        assert str(_error) == 'AP662: offline guard'
    else:
        raise AssertionError('offline guard not active')
"""))
    result = NotebookClient(nb, timeout=120, kernel_name="python3",
                            resources={"metadata": {"path": str(ROOT)}}).execute()
    assert all(c.execution_count is not None for c in result.cells if c.cell_type == "code")
    assert not any(o.output_type == "error" for c in result.cells if c.cell_type == "code" for o in c.outputs)
    return result


@pytest.mark.parametrize("source", ["saved", "fresh"])
def test_actual_default_tables(source, fresh, oracle):
    nb = nbformat.read(NOTEBOOK, 4) if source == "saved" else fresh
    tables = html_tables(nb)
    expected = [oracle["summary"], oracle["paired"].loc[lambda f: f.id == "mix_not_cheaper"],
                oracle["calls"].loc[lambda f: f.id == "mix_not_cheaper"], oracle["reconciliation"]]
    assert len(tables) == (4 if source == "saved" else 7)
    for html, frame in zip(tables, expected):
        assert_visible(html, frame)


def test_all_rendered_calls_pairs_unknown_and_witness(fresh, oracle):
    tables = html_tables(fresh)
    assert_visible(tables[4], oracle["paired"])
    assert_visible(tables[5], oracle["calls"])
    missing = oracle["paired"].loc[lambda f: f.id == "missing_telemetry"]
    assert_visible(tables[6], missing)
    rendered = parse_table(tables[6])
    values = dict(zip((c[0] for c in rendered.columns), rendered.values[0]))
    assert values["mix_minus_c2_cost_usd"] == "unknown"
    for config in ("C2", "C2-mix"):
        for metric in harness.METRICS:
            assert values[config + "_" + metric] == "unknown"
            assert values[config + "_" + metric + "_unknown_calls"] == "1"
    witness = parse_table(tables[1])
    values = dict(zip((c[0] for c in witness.columns), witness.values[0]))
    for key, expected in {"C2_calls": "3", "C2_verify_loops": "1", "C2_cost_usd": "0.300000",
                          "C2-mix_calls": "7", "C2-mix_verify_loops": "3", "C2-mix_cost_usd": "0.340000",
                          "mix_minus_c2_cost_usd": "0.040000", "C2-mix_verify_passed": "True",
                          "C2-mix_correct": "False"}.items():
        assert values[key] == expected


@pytest.mark.parametrize("column,new_text", [("tier", "wrong-tier"), ("cost_usd", "99.000000")])
def test_single_html_cell_mutation_detected(fresh, oracle, column, new_text):
    import re

    original = html_tables(fresh)[2]
    frame = oracle["calls"].loc[lambda f: f.id == "mix_not_cheaper"]
    pos = list(frame.columns).index(column)
    # Semantic class only, deliberately independent of Styler UUID.
    pattern = rf'(<td\b[^>]*class="[^"]*\bcol{pos}\b[^"]*"[^>]*>)(.*?)(</td>)'
    mutated, count = re.subn(pattern, lambda m: m[1] + new_text + m[3], deepcopy(original), count=1, flags=re.S)
    assert count == 1 and mutated != original
    assert_visible(original, frame)
    with pytest.raises(AssertionError):
        assert_visible(mutated, frame)


def test_parser_multilevel_headers_index_and_uuid_independence():
    frame = pd.DataFrame([[.3, .1, None], [.34, .2, 1], [.2, .1, 2]],
                         columns=pd.MultiIndex.from_tuples([("cost", "USD"), ("cost", "other"), ("calls", "unknown")], names=["metric", "unit"]),
                         index=pd.MultiIndex.from_tuples([("same", "C2"), ("same", "mix"), ("other", "C2")], names=["id", "config"]),
                         dtype=object)
    for uuid in ("arbitrary", "another_uuid"):
        assert_visible(frame.style.set_uuid(uuid).format(na_rep="unknown").to_html(), frame)
