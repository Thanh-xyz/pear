"""AP637: independent request replay versus clean-kernel HTML and artists."""
import copy
from html.parser import HTMLParser
import json
import math
from pathlib import Path
import re

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/cache_capacity_replay_offline.ipynb"
# Frozen request specification, intentionally not imported from the harness.
SCHEDULES = {"short_reuse": "AAABBBCCC", "long_reuse": "ABCABCABC",
             "policy_witness": "ABACAB"}


def _oracle(schedule, capacity, policy):
    residents, history, events = [], [], []
    for position, key in enumerate(schedule):
        cold = key not in history
        distance = None
        if not cold:
            previous = max(i for i, item in enumerate(history) if item == key)
            distance = len(set(history[previous + 1:]))
        hit, evicted = key in residents, None
        if hit and policy == "LRU":
            residents.remove(key)
            residents.append(key)
        elif not hit:
            if len(residents) == capacity:
                evicted = residents.pop(0)
            residents.append(key)
        events.append(dict(position=position, question_id=key, reuse_distance=distance,
                           compulsory=cold, hit=hit, evicted=evicted,
                           residents=residents.copy(), resident_entries=len(residents),
                           latency_modeled_ms=1.0 if hit else 21.5))
        history.append(key)
    hits = sum(e["hit"] for e in events)
    misses = len(events) - hits
    total = hits + 21.5 * misses
    summary = dict(requests=len(events), hits=hits, misses=misses, solver_calls=misses,
                   compulsory_misses=len(set(schedule)),
                   noncompulsory_misses=misses - len(set(schedule)),
                   evictions=sum(e["evicted"] is not None for e in events),
                   working_set_entries=len(set(schedule)), hit_rate=hits / len(events),
                   latency_total_modeled_ms=total, latency_mean_modeled_ms=total / len(events),
                   latency_hit_modeled_ms=1.0 if hits else None,
                   latency_miss_modeled_ms=21.5 if misses else None)
    return summary, events


class _Rows(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("th", "td"):
            self.cell = []

    def handle_data(self, text):
        if self.cell is not None:
            self.cell.append(text)

    def handle_endtag(self, tag):
        if tag in ("th", "td") and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def _records(html):
    rows = _Rows(html).rows
    assert rows and all(len(row) == len(rows[0]) for row in rows)
    return [dict(zip(rows[0][1:], row[1:])) for row in rows[1:]]


def _check_rows(actual, expected):
    assert len(actual) == len(expected)
    for row, wanted in zip(actual, expected):
        assert row.keys() == wanted.keys()
        for key, value in wanted.items():
            text = row[key]
            if value is None:
                assert text in ("NaN", "None", "null")
            elif isinstance(value, bool):
                assert text == str(value)
            elif isinstance(value, (int, float)):
                assert float(text) == pytest.approx(value, abs=5.1e-7, rel=0)
            elif isinstance(value, list):
                assert text == "[" + ", ".join(value) + "]"
            else:
                assert text == value


def _check_html(htmls):
    assert len(htmls) == 5
    summaries, ledgers, latencies = [], [], []
    for name, schedule in SCHEDULES.items():
        for capacity in (1, 2, 3):
            for policy in ("FIFO", "LRU"):
                summary, _ = _oracle(schedule, capacity, policy)
                keys = dict(schedule=name, capacity=capacity, policy=policy)
                summaries.append({**keys, **{k: summary[k] for k in (
                    "working_set_entries", "requests", "hits", "misses", "solver_calls",
                    "compulsory_misses", "noncompulsory_misses", "evictions", "hit_rate")}})
                ledgers.append({**keys, **{"ledger_" + k: summary[k] for k in (
                    "requests", "hits", "misses", "compulsory_misses",
                    "noncompulsory_misses", "evictions")}})
                latencies.append({**keys, **{k: summary[k] for k in (
                    "requests", "hits", "misses", "latency_total_modeled_ms",
                    "latency_mean_modeled_ms", "latency_hit_modeled_ms", "latency_miss_modeled_ms")}})
    selected = _oracle(SCHEDULES["policy_witness"], 2, "LRU")[1]
    traces = [dict(schedule=name, **{k: e[k] for k in (
        "position", "question_id", "reuse_distance", "compulsory")})
        for name, schedule in SCHEDULES.items() for e in _oracle(schedule, 1, "FIFO")[1]]
    for html, wanted in zip(htmls, (summaries, ledgers, selected, traces, latencies)):
        _check_rows(_records(html), wanted)


def _check_artists(figures):
    assert len(figures) == 2
    assert all(len(fig) == 3 for fig in figures)
    for ax, (name, schedule) in zip(figures[0], SCHEDULES.items()):
        assert ax["title"] == f"{name}: n={len(schedule)} requests; working set=3"
        assert ax["xlabel"] == "Capacity (entries)"
        assert ax["ylabel"] == "Hit rate (hits / requests)"
        assert ax["xticks"] == [1, 2, 3] and ax["ylim"] == [0, 1]
        assert ax["legend"] == ["FIFO", "LRU"]
        assert len(ax["lines"]) == 2 and not ax["points"]
        for line, policy, marker in zip(ax["lines"], ("FIFO", "LRU"), ("o", "x")):
            assert line["label"] == policy and line["marker"] == marker
            assert line["x"] == [1, 2, 3]
            assert line["y"] == pytest.approx([
                _oracle(schedule, c, policy)[0]["hit_rate"] for c in (1, 2, 3)])
    for ax, (name, schedule) in zip(figures[1], SCHEDULES.items()):
        events = _oracle(schedule, 1, "FIFO")[1]
        assert ax["title"] == f"{name}: working set=3 entries"
        assert ax["xlabel"] == "Request position (zero-based)"
        assert ax["ylabel"] == "Reuse distance (distinct intervening IDs)"
        assert ax["xticks"] == list(range(len(schedule)))
        assert ax["ylim"] == [-0.9, 2.8]
        assert ax["legend"] == ["Reuse distance (distinct IDs)", "First use (null; marker only)"]
        assert len(ax["lines"]) == 1 and len(ax["points"]) == 1
        line = ax["lines"][0]
        assert line["label"] == "Reuse distance (distinct IDs)" and line["marker"] == "o"
        assert line["x"] == list(range(len(schedule)))
        assert len(line["y"]) == len(events)
        for value, event in zip(line["y"], events):
            if event["reuse_distance"] is None:
                assert math.isnan(value)  # first use must not become distance zero
            else:
                assert value == event["reuse_distance"]
        assert ax["points"][0] == [[e["position"], -0.5] for e in events if e["compulsory"]]
        assert ax["texts"] == [[e["question_id"], [e["position"],
            -0.5 if e["compulsory"] else e["reuse_distance"]]] for e in events]


GUARD = '''
import socket, json
def _deny(*a, **kw):
    raise AssertionError('AP637 forbids network')
for _name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    if hasattr(socket.socket, _name):
        setattr(socket.socket, _name, _deny)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _deny)
import matplotlib.pyplot as _plt
_figures = []
_show = _plt.show
def _capture(*a, **kw):
    for number in _plt.get_fignums():
        fig = _plt.figure(number)
        _figures.append([dict(title=ax.get_title(), xlabel=ax.get_xlabel(), ylabel=ax.get_ylabel(),
            xticks=list(ax.get_xticks()), ylim=list(ax.get_ylim()),
            legend=[t.get_text() for t in ax.get_legend().get_texts()],
            lines=[dict(x=list(line.get_xdata()), y=list(line.get_ydata()),
                        label=line.get_label(), marker=line.get_marker()) for line in ax.lines],
            points=[p.get_offsets().tolist() for p in ax.collections],
            texts=[[t.get_text(), list(t.xy)] for t in ax.texts]) for ax in fig.axes])
    return _show(*a, **kw)
_plt.show = _capture
'''


@pytest.fixture(scope="module")
def presentation():
    original = NOTEBOOK.read_bytes()
    nb = nbformat.reads(original.decode(), as_version=4)
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell(
        "print('AP637_CAPTURE=' + json.dumps({'figures': _figures, 'runs': result['runs'], "
        "'provenance': provenance}, default=float))"))
    try:
        NotebookClient(nb, timeout=120, kernel_name="python3", resources={
            "metadata": {"path": str(ROOT)}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == original
    codes = [c for c in nb.cells if c.cell_type == "code"]
    assert [c.execution_count for c in codes] == list(range(1, len(codes) + 1))
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    assert sum("image/png" in o.get("data", {}) for o in outputs) == 2
    htmls = [o.data["text/html"] for o in outputs if "text/html" in o.get("data", {})]
    text = "".join(o.get("text", "") for o in nb.cells[-1].outputs)
    capture = json.loads(text.split("AP637_CAPTURE=", 1)[1])
    saved = nbformat.reads(original.decode(), as_version=4)
    _check_html([o.data["text/html"] for c in saved.cells for o in c.get("outputs", [])
                 if "text/html" in o.get("data", {})])
    return htmls, capture


def test_displayed_html_and_full_request_replay(presentation):
    htmls, capture = presentation
    _check_html(htmls)
    runs = capture["runs"]
    assert len(runs) == 18 and sum(len(r["events"]) for r in runs) == 144
    expected_keys = [(s, c, p) for s in SCHEDULES for c in (1, 2, 3) for p in ("FIFO", "LRU")]
    assert [(r["schedule"], r["summary"]["capacity"], r["summary"]["policy"]) for r in runs] == expected_keys
    for run, (name, capacity, policy) in zip(runs, expected_keys):
        summary, events = _oracle(SCHEDULES[name], capacity, policy)
        assert len(run["events"]) == len(events)
        for actual, expected in zip(run["events"], events):
            assert {k: actual[k] for k in expected if k != "resident_entries"} == {
                k: v for k, v in expected.items() if k != "resident_entries"}
        for key in summary.keys() - {"working_set_entries", "hit_rate"}:
            assert run["summary"][key] == summary[key]
    provenance = capture["provenance"]
    assert provenance["latency_kind"] == "modeled; not measured wall-clock"
    assert provenance["rebuild_overhead_modeled"] is False
    assert all(provenance[k] is None for k in ("wall_clock_latency_ms", "provider_cost_usd", "token_usage"))
    markdown = "\n".join(c.source for c in nbformat.read(NOTEBOOK, 4).cells if c.cell_type == "markdown")
    assert "**modeled**, not measured wall-clock" in markdown


def test_display_time_curves_and_reuse_distance(presentation):
    _check_artists(presentation[1]["figures"])


@pytest.mark.parametrize("table,column,old,new", [
    (0, "evictions", "2", "1"), (0, "capacity", "1", "2"),
    (2, "evicted", "B", "A"), (2, "reuse_distance", "NaN", "0.0"),
])
def test_visible_html_mutation_rejected(presentation, table, column, old, new):
    htmls = list(presentation[0])
    rows = _Rows(htmls[table]).rows
    index = rows[0].index(column)
    # Mutate a specific displayed cell without changing the namespace or other outputs.
    row_index = next(i for i in range(1, len(rows)) if rows[i][index] == old)
    matches = list(re.finditer(r"<tr\b[^>]*>.*?</tr>", htmls[table], re.S))
    match = matches[row_index]
    cells = list(re.finditer(r"<(?:td|th)\b[^>]*>.*?</(?:td|th)>", match.group(), re.S))
    cell = cells[index]
    changed = re.sub(r">[^<]*<", ">" + new + "<", cell.group(), count=1)
    offset = match.start() + cell.start()
    htmls[table] = htmls[table][:offset] + changed + htmls[table][offset + len(cell.group()):]
    with pytest.raises(AssertionError):
        _check_html(htmls)


@pytest.mark.parametrize("mutation", ["capacity", "hit_rate", "first_use", "cold_marker"])
def test_artist_mutation_rejected(presentation, mutation):
    figures = copy.deepcopy(presentation[1]["figures"])
    if mutation == "capacity":
        figures[0][0]["lines"][0]["x"][0] = 2
    elif mutation == "hit_rate":
        figures[0][0]["lines"][0]["y"][0] = 0.0
    elif mutation == "first_use":
        figures[1][0]["lines"][0]["y"][0] = 0.0
    else:
        figures[1][0]["points"][0][0][1] = 0.0
    with pytest.raises(AssertionError):
        _check_artists(figures)
