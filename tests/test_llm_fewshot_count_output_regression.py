"""AP634: rendered HTML/artist reconciliation against actual fake prompt calls.

Only the in-memory notebook copy is instrumented. Full column width makes list
membership inspectable (the default pandas repr elides these long cells).
No production prompt, fixture schedule, router or notebook is changed.
"""
import ast
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/llm_fewshot_count_offline.ipynb"
COUNTS = (0, 2, 4, 6)
IDS = [f"count-eval-{c}" for c in ("red", "blue", "green")]
FIELDS = ("latency_s", "cost_usd", "input_tokens", "output_tokens", "thinking_tokens")


class Rows(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("th", "td"):
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("th", "td") and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def tables(htmls):
    result = {}
    for html in htmls:
        rows = Rows(html).rows
        header = rows[0]
        # pandas' named index adds an extra header row for the missing table.
        if "request_denominator" in header:
            header[0] = "count"
            rows = [rows[0]] + rows[2:]
        records = [dict(zip(header, r, strict=True)) for r in rows[1:]]
        if "example_ids" in header:
            result["configs"] = records
        elif "n_calls" in header:
            result["summaries"] = records
        elif "request_denominator" in header:
            result["missing"] = records
        elif "tier" in header and "review_status" not in header:
            result["observations"] = records
    assert set(result) == {"configs", "summaries", "missing", "observations"}
    return result


def check_html(htmls, calls):
    t = tables(htmls)
    assert len(calls) == len(t["observations"]) == 12
    keyed = {(r["count"], r["id"]): r for r in t["observations"]}
    assert len(keyed) == 12
    assert len(t["configs"]) == len(t["summaries"]) == len(t["missing"]) == 4
    for count, config, summary, missing in zip(
            COUNTS, t["configs"], t["summaries"], t["missing"], strict=True):
        assert int(config["count"]) == int(summary["count"]) == int(missing["count"]) == count
        members = [f"count-train-{i}" for i in range(1, count + 1)]
        assert config["example_ids"] == "[" + ", ".join(members) + "]"
        assert config["eval_ids"] == "[" + ", ".join(IDS) + "]"
        group = [c for c in calls if c["count"] == count]
        assert [c["id"] for c in group] == IDS
        difficulties, latencies = [], []
        for call in group:
            row = keyed[(str(count), call["id"])]
            prompt = call["prompt"]
            prefix, query = prompt.rsplit("Đề bài cần đánh giá:\n", 1)
            questions = [line.removeprefix("Ví dụ: ") for line in prefix.splitlines()
                         if line.startswith("Ví dụ: ")]
            assert questions == [f"Synthetic count training item {i}: count {i} circles."
                                 for i in range(1, count + 1)]
            color = call["id"].removeprefix("count-eval-")
            assert query == f"Synthetic count evaluation: count {color} squares."
            assert call["prompt_sha256"] == sha256(prompt.encode("utf-8")).hexdigest()
            assert int(row["prompt_bytes"]) == call["prompt_bytes"] == len(prompt.encode("utf-8"))
            assert int(row["prompt_chars"]) == len(prompt) < len(prompt.encode("utf-8"))
            difficulty = json.loads(call["response"]["text"])["difficulty"]
            difficulties.append(difficulty)
            assert int(row["difficulty"]) == difficulty
            assert int(row["tier"]) == (0 if difficulty <= 2 else 1 if difficulty == 3 else 2)
            assert row["parse_error"] == "False" and row["error"] == "None"
            for field in FIELDS:
                expected = call["response"][field]
                if expected is None:
                    assert row[field] == "None"
                else:
                    assert float(row[field]) == pytest.approx(expected)
            if call["response"]["latency_s"] is not None:
                latencies.append(call["response"]["latency_s"])
        for field in ("expected_requests", "recorded_requests", "n_calls"):
            assert int(summary[field]) == len(group) == 3
        assert int(summary["n_parse_errors"]) == int(summary["n_client_errors"]) == 0
        assert ast.literal_eval(summary["difficulty_counts"]) == dict(Counter(map(str, difficulties)))
        assert len(latencies) == 2
        assert float(summary["mean_router_latency_s"]) == pytest.approx(sum(latencies) / len(latencies))
        assert summary["total_router_cost_usd"] == summary["known_router_cost_usd"] == "None"
        assert int(summary["unknown_cost_calls"]) == 3
        assert int(missing["request_denominator"]) == len(group)
        for field in FIELDS:
            assert int(missing[field + "_missing_requests"]) == sum(
                c["response"][field] is None for c in group)
    return t


def check_artists(figures, htmls, calls):
    t = check_html(htmls, calls)
    assert len(figures) == 1 and len(figures[0]) == 6
    expected_labels = [
        ("Difficulty (3 fake requests/count)", "Requests (count)", [str(i) for i in range(1, 6)]),
        ("Routing tier (3 fake requests/count)", "Requests (count)", [str(i) for i in range(3)]),
        ("Parse failures (denominator 3/count)", "Failed parses (count)", ["parse_error=True"]),
        ("Prompt size (3 requests/count)", "Prompt size (bytes/request)", ["Mean UTF-8 prompt bytes"]),
        ("SIMULATED router latency; not wall-clock", "Known-response mean (ms/request)", ["Simulated; 2 known/3 requests"]),
        ("Missing telemetry (denominator 3/count)", "Requests with unknown value (count)",
         [f + "_missing_requests" for f in FIELDS]),
    ]
    rows = t["observations"]
    groups = [[r for r in rows if int(r["count"]) == c] for c in COUNTS]
    heights = [
        [sum(int(r["difficulty"]) == d for r in g) for d in range(1, 6) for g in groups],
        [sum(int(r["tier"]) == tier for r in g) for tier in range(3) for g in groups],
        [sum(r["parse_error"] == "True" for r in g) for g in groups],
        [sum(int(r["prompt_bytes"]) for r in g) / len(g) for g in groups],
        [float(s["mean_router_latency_s"]) * 1000 for s in t["summaries"]],
        [int(m[f + "_missing_requests"]) for f in FIELDS for m in t["missing"]],
    ]
    for ax, (title, ylabel, legend), values in zip(figures[0], expected_labels, heights, strict=True):
        assert (ax["title"], ax["ylabel"], ax["legend"]) == (title, ylabel, legend)
        assert ax["xlabel"] == "Train examples (count)"
        assert ax["ticks"] == [0, 1, 2, 3] and ax["ticklabels"] == list(map(str, COUNTS))
        assert ax["heights"] == pytest.approx(values)
        assert ax["ylim"][0] == 0 and ax["ylim"][1] >= max(values)


GUARD = '''
import socket, json
from copy import deepcopy
def _deny(*a, **kw):
    raise AssertionError('AP634 forbids network/default model clients')
for _name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    if hasattr(socket.socket, _name):
        setattr(socket.socket, _name, _deny)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _deny)
from src.routers import llm_router
llm_router._default_client_factory = _deny
from examples import llm_fewshot_count_offline as _harness
_generate = _harness.ScheduledClient.generate
_calls = []
def _record(self, prompt):
    result = _generate(self, prompt)
    _calls.append(deepcopy(self.ledger[-1]))
    assert self.ledger[-1]['prompt'] == prompt
    return result
_harness.ScheduledClient.generate = _record
import pandas as _pd
_pd.set_option('display.max_colwidth', None)
import matplotlib.pyplot as _plt
_figures = []
_show = _plt.show
def _capture(*a, **kw):
    for number in _plt.get_fignums():
        _figures.append([{
            'title': ax.get_title(), 'xlabel': ax.get_xlabel(), 'ylabel': ax.get_ylabel(),
            'legend': [t.get_text() for t in ax.get_legend().get_texts()],
            'ticks': list(ax.get_xticks()), 'ticklabels': [t.get_text() for t in ax.get_xticklabels()],
            'ylim': list(ax.get_ylim()), 'heights': [p.get_height() for p in ax.patches]
        } for ax in _plt.figure(number).axes])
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
        "print('AP634_CAPTURE=' + json.dumps({'calls': _calls, 'figures': _figures}, default=float))"))
    try:
        NotebookClient(nb, timeout=120, kernel_name="python3", resources={
            "metadata": {"path": str(ROOT)}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == original
    codes = [c for c in nb.cells if c.cell_type == "code"]
    assert all(c.execution_count is not None for c in codes)
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    assert sum("image/png" in o.get("data", {}) for o in outputs) == 1
    htmls = [o.data["text/html"] for o in outputs if "text/html" in o.get("data", {})]
    text = "".join(o.get("text", "") for o in nb.cells[-1].outputs)
    return htmls, json.loads(text.split("AP634_CAPTURE=", 1)[1])


def test_html_prompt_membership_bytes_and_observed_denominators(presentation):
    htmls, capture = presentation
    check_html(htmls, capture["calls"])


def test_six_panel_heights_labels_and_units(presentation):
    htmls, capture = presentation
    check_artists(capture["figures"], htmls, capture["calls"])


def test_denominator_cell_mutation_rejected(presentation):
    htmls, capture = presentation
    mutated = list(htmls)
    index = next(i for i, h in enumerate(mutated) if "request_denominator" in h)
    # The denominator is the final cell of each visible missing-table row.
    mutated[index], n = re.subn(r"(<td>)3(</td>\s*</tr>)", r"\g<1>2\2", mutated[index], count=1)
    assert n == 1
    with pytest.raises(AssertionError):
        check_html(mutated, capture["calls"])


@pytest.mark.parametrize("mutation", ["unit_label", "seconds_as_ms", "missing_as_zero"])
def test_latency_evidence_mutations_rejected(presentation, mutation):
    htmls, capture = presentation
    figures = deepcopy(capture["figures"])
    ax = figures[0][4]
    if mutation == "unit_label":
        ax["ylabel"] = "Known-response mean (s/request)"
    elif mutation == "seconds_as_ms":
        ax["heights"] = [v / 1000 for v in ax["heights"]]
    else:
        ax["heights"] = [v * 2 / 3 for v in ax["heights"]]
    with pytest.raises(AssertionError):
        check_artists(figures, htmls, capture["calls"])
