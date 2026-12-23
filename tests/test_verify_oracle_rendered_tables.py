"""AP676: reconcile actual Styler HTML against locked scoring and call ledgers."""
from copy import deepcopy
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re

import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/verify_oracle_control_offline.ipynb"
MARKER = "AP676_RAW_LEDGER="
GUARD = '''
import socket
def _ap676_blocked(*args, **kwargs):
    raise AssertionError('AP676 forbids network, DNS and default model factory')
for _name in ('connect', 'connect_ex', 'sendto'):
    setattr(socket.socket, _name, _ap676_blocked)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _ap676_blocked)
from src.chains import chain as _ap676_chain
_ap676_chain._default_client_factory = _ap676_blocked
'''


class StylerTable(HTMLParser):
    """Keep literal cell text, including unknown/False; no pandas NA coercion."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.headers, self.rows = [], []
        self.cell = None
        self.feed(html)
        assert self.headers and all(len(r) == len(self.headers) for r in self.rows)

    def handle_starttag(self, tag, attrs):
        classes = dict(attrs).get("class", "").split()
        if tag == "tr":
            self.row = []
        if (tag == "th" and "col_heading" in classes) or tag == "td":
            self.cell = (tag, [])

    def handle_data(self, data):
        if self.cell is not None:
            self.cell[1].append(data)

    def handle_endtag(self, tag):
        if self.cell is not None and tag == self.cell[0]:
            value = "".join(self.cell[1]).strip()
            (self.headers if tag == "th" else self.row).append(value)
            self.cell = None
        if tag == "tr" and self.row:
            self.rows.append(self.row)

    def records(self):
        assert len(set(self.headers)) == len(self.headers)
        return [dict(zip(self.headers, row)) for row in self.rows]


@pytest.fixture(scope="module")
def rendered():
    import nbformat
    from nbclient import NotebookClient

    originals = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in (
        NOTEBOOK, ROOT / "examples/verify_oracle_control_offline.py")}
    assert originals[NOTEBOOK].startswith("3607006091826446")
    assert originals[ROOT / "examples/verify_oracle_control_offline.py"].startswith("9110c0afaa8f5ceb")
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    # Export raw evidence only, never namespace DataFrames or score_run output.
    nb.cells.append(nbformat.v4.new_code_cell(
        "print(" + repr(MARKER) + "+json.dumps(dict(fixture=cached['fixture'], runs=runs)))"))
    nb = NotebookClient(nb, timeout=120, kernel_name="python3",
                        resources={"metadata": {"path": str(ROOT)}}).execute()
    html, raw = [], []
    for cell in nb.cells:
        if cell.cell_type != "code":
            continue
        assert cell.execution_count is not None
        for output in cell.outputs:
            assert output.output_type != "error"
            if "text/html" in output.get("data", {}):
                html.append(output.data["text/html"])
            if output.output_type == "stream":
                raw.extend(line[len(MARKER):] for line in output.text.splitlines()
                           if line.startswith(MARKER))
    assert len(html) == 7 and len(raw) == 1
    for path, digest in originals.items():
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    return html, json.loads(raw[0])


def independent_rows(raw):
    fixture = raw["fixture"]
    expected = {}
    for run in raw["runs"]:
        key = run["id"], run["config"], run["arm"]
        assert key not in expected
        calls = run["ledger"]
        solves = [c for c in calls if c["step"] == "solve"]
        grades = fixture["scoring"][run["id"]]["attempt_correctness"]
        grade = grades[len(solves) - 1] if solves and solves[-1]["response"]["text"] is not None else None
        events, attempt = [], 0
        for call in calls:
            attempt += call["step"] == "solve"
            if call["step"] == "verify":
                response = call["response"]
                verdict = json.loads(response["text"])["hop_le"] if response["error"] is None else None
                events.append((grades[attempt - 1], verdict))
        accepted = bool(events) and events[-1][1] is True
        expected[key] = dict(id=key[0], config=key[1], arm=key[2],
            final_solve_correct=grade, delivered_correct=grade if accepted else None,
            calls=len(calls), retries=max(0, len(solves) - 1), verify_rounds=len(events),
            false_accept=sum(g is False and v is True for g, v in events),
            false_reject=sum(g is True and v is False for g, v in events),
            unknown_verdict=sum(v is None for g, v in events), cost_usd=None,
            synthetic_cost_usd=len(calls) * fixture["synthetic_call_cost_usd"],
            latency_s=sum(c["response"]["latency_s"] for c in calls))
        assert all(c["response"]["cost_usd"] is None for c in calls)
    assert len(expected) == 28
    assert set(expected) == {(case["id"], config, arm) for case in fixture["cases"]
                             for config in ("C2", "C3") for arm in ("observed", "oracle")}
    return expected


def assert_cell(actual, expected):
    if expected is None:
        assert actual == "unknown"
    elif type(expected) is bool or isinstance(expected, str):
        assert actual == str(expected)
    else:
        assert float(actual) == pytest.approx(expected, abs=5.1e-7, rel=0)


def keyed(table, keys):
    records = table.records()
    result = {tuple(r[k] for k in keys): r for r in records}
    assert len(result) == len(records), "duplicate rendered keys"
    return result


def assert_rendered(html, raw):
    tables = [StylerTable(h) for h in html]
    expected = independent_rows(raw)
    visible = keyed(tables[1], ("id", "config", "arm"))
    assert visible.keys() == expected.keys()
    for key, row in expected.items():
        for column, value in row.items():
            assert_cell(visible[key][column], value)
    pairs = keyed(tables[2], ("id", "config"))
    assert set(pairs) == {key[:2] for key in expected} and len(pairs) == 14
    for key, pair in pairs.items():
        observed, oracle = (expected[(*key, arm)] for arm in ("observed", "oracle"))
        for arm, row in (("observed", observed), ("oracle", oracle)):
            assert_cell(pair[arm + ".final_solve_correct"], row["final_solve_correct"])
        for metric in ("calls", "retries", "synthetic_cost_usd", "latency_s"):
            assert_cell(pair["delta_" + metric], observed[metric] - oracle[metric])
        assert_cell(pair["delta_cost_usd"], None)
    summary = keyed(tables[3], ("config", "arm"))
    assert set(summary) == {(k[1], k[2]) for k in expected} and len(summary) == 4
    for key, actual in summary.items():
        group = [r for k, r in expected.items() if k[1:] == key]
        assert_cell(actual["n_runs"], len(group))
        for metric in ("calls", "retries", "verify_rounds", "synthetic_cost_usd", "latency_s"):
            assert_cell(actual[metric], sum(r[metric] for r in group))
        assert_cell(actual["cost_usd"], None)
        for metric in ("final_solve_correct", "delivered_correct"):
            graded = [r[metric] for r in group if r[metric] is not None]
            correct = sum(g is True for g in graded)
            assert_cell(actual[metric + "_n"], len(graded))
            assert_cell(actual[metric + "_true"], correct)
            assert_cell(actual[metric + "_accuracy"], correct / len(graded) if graded else None)
    provenance = tables[0].records()
    assert len(provenance) == 1
    for column, value in dict(runs=28, pairs=14, actual_cost_usd=None,
                              delta_direction="observed minus oracle", review_status="not_reviewed").items():
        assert_cell(provenance[0][column], value)
    for column, value in (("fixture_sha256", raw["fixture"]),
                          ("scoring_sha256", raw["fixture"]["scoring"])):
        digest = hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
            separators=(",", ":"), allow_nan=False).encode()).hexdigest()
        assert provenance[0][column] == digest
    # The selected pair is a second HTML rendering, not an extra population row.
    for selected in tables[4].records():
        assert selected == pairs[(selected["id"], selected["config"])]


def test_rendered_cells_match_ledgers_and_prelocked_scoring(rendered):
    assert_rendered(*rendered)


@pytest.mark.parametrize("table,column,replacement", [
    (2, "delta_calls", "-2"),
    (3, "delivered_correct_n", "7"),
    (1, "cost_usd", "0"),
    (2, "delta_cost_usd", "0"),
    (3, "cost_usd", "0.007000"),
    (1, "final_solve_correct", "unknown"),
])
def test_html_mutations_are_rejected(rendered, table, column, replacement):
    html, raw = rendered
    mutated = deepcopy(html)
    index = StylerTable(html[table]).headers.index(column)
    pattern = rf'(<td\b[^>]*class="data row0 col{index}"[^>]*>)(.*?)(</td>)'
    original = re.search(pattern, mutated[table], flags=re.S)
    assert original is not None and original.group(2).strip() != replacement
    mutated[table], count = re.subn(pattern, lambda m: m[1] + replacement + m[3],
                                    mutated[table], count=1, flags=re.S)
    assert count == 1
    with pytest.raises(AssertionError):
        assert_rendered(mutated, raw)
