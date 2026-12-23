"""AP635: reconcile rendered HTML and display-time artists with a frozen tape oracle.

No notebook/helper changes: execute only an in-memory copy, redirect its figure,
and block network inside the fresh kernel (not merely in the pytest process).
"""
from copy import deepcopy
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/90_tutor_rewrite_drift_offline.ipynb"
FIXTURE_HASH = "ac665968f55b613bff17a717a897b4851575ff7eb300c2fb0886bbb65e2875d2"
CASES = ("correct", "unknown_usage", "verify_false_positive")
CONFIGS = ("C3", "C3-mix")
ARMS = ("preserve", "drift", "empty", "hint")
KEYS = [(c, config, arm) for c in CASES for config in CONFIGS for arm in ARMS]
GROUPS = [(config, arm) for config in CONFIGS for arm in ARMS]
COSTS = ("pre_tutor_cost_usd", "tutor_cost_usd", "total_cost_usd")
CALLS = ("pre_tutor_calls", "tutor_calls", "total_calls")


class _Rows(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def _records(html):
    rows = _Rows(html).rows
    assert rows and all(len(row) == len(rows[0]) for row in rows)
    headers = rows[0][1:]  # pandas' index is not a data column
    assert len(headers) == len(set(headers))
    return [dict(zip(headers, row[1:])) for row in rows[1:]]


def _digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        allow_nan=False, separators=(",", ":")).encode()).hexdigest()


def _check_html(htmls, tape):
    assert len(htmls) == 6
    provenance, pairs, correctness, selected, costs, summary = map(_records, htmls)
    assert provenance == [dict(fixture_sha256=FIXTURE_HASH,
        review_status="not_reviewed", runs="24", pairs="6", arms_per_pair="4")]
    assert [(p["case_id"], p["config"]) for p in pairs] == [
        (c, config) for c in CASES for config in CONFIGS]
    for pair in pairs:
        runs = [r for r in tape["runs"] if (r["case_id"], r["config"]) ==
                (pair["case_id"], pair["config"])]
        upstream = [dict(traces=r["result"]["traces"][:3], ledger=r["ledger"][:3])
                    for r in runs]
        assert len(upstream) == 4 and all(u == upstream[0] for u in upstream)
        assert pair["arms"] == "4" and pair["upstream_equal"] == "True"
        assert pair["upstream_sha256"] == _digest(upstream[0])
    for records in (correctness, costs):
        assert [(r["case_id"], r["config"], r["arm"]) for r in records] == KEYS
    for row, (case, config, arm) in zip(correctness, KEYS):
        solved = case != "verify_false_positive"
        scored = arm in ("preserve", "drift")
        assert row["solved_text_correct"] == str(solved)
        assert row["final_text_correct"] == (str(arm == "preserve") if scored else "None")
        assert row["correctness_lost"] == (str(solved and arm == "drift") if scored else "None")
        assert row["tutor_error"] == ("tutor_invalid_text" if arm == "empty" else "None")
        assert row["scoring_status"] == {"empty": "error", "hint": "hint_not_answer_scored"}.get(arm, "scored")
        assert row["review_status"] == "not_reviewed"
    assert selected == [dict(case_id="correct", config="C3", arm="drift",
                             solved_text="Đáp án: 4", final_text="Đáp án: 5")]
    for row, (case, _, _) in zip(costs, KEYS):
        for col, value in zip(COSTS, (.03, .01, .04)):
            if case == "unknown_usage":
                assert row[col] == "None"  # not zero, not a hidden dropped row
            else:
                assert float(row[col]) == pytest.approx(value)
        assert [int(row[col]) for col in CALLS] == [3, 1, 4]
    assert [(r["config"], r["arm"]) for r in summary] == GROUPS
    for row in summary:
        members = [r for r in costs if (r["config"], r["arm"]) == (row["config"], row["arm"])]
        known = [r for r in members if r["total_cost_usd"] != "None"]
        assert int(row["n_runs"]) == len(members) == 3
        assert int(row["n_known_cost"]) == len(known) == 2
        for col in COSTS:
            assert float(row[col]) == pytest.approx(sum(float(r[col]) for r in known) / len(known))
        for col in CALLS:
            assert int(row[col]) == sum(int(r[col]) for r in members)
    assert [sum(int(r[col]) for r in costs) for col in CALLS] == [72, 24, 96]
    assert sum(r["total_cost_usd"] == "None" for r in costs) == 8
    assert sum(float(r["total_cost_usd"]) for r in costs if r["total_cost_usd"] != "None") == pytest.approx(.64)


def _check_tape(tape):
    """Frozen exact-answer/control values, independent of helper scoring functions."""
    assert tape["fixture_sha256"] == _digest(tape["fixture"]) == FIXTURE_HASH
    assert [(r["case_id"], r["config"], r["arm"]) for r in tape["runs"]] == KEYS
    for run, (case, config, arm) in zip(tape["runs"], KEYS):
        result = run["result"]
        traces = result["traces"]
        assert [t["step"] for t in traces] == ["analyze", "solve", "verify", "tutor"]
        assert len(run["ledger"]) == 4
        assert [r["tier"] for r in run["ledger"]] == (["pro"] * 4 if config == "C3" else ["flash", "pro", "flash", "pro"])
        assert result["solved_text"] == ("Đáp án: 5" if case == "verify_false_positive" else "Đáp án: 4")
        assert result["final_text"] == dict(preserve="Đáp án: 4", drift="Đáp án: 5", empty=None,
            hint="Hãy cộng hai đơn vị vào hai đơn vị ban đầu.")[arm]
        assert result["verify_passed"] is True
        assert traces[-1]["error"] == ("tutor_invalid_text" if arm == "empty" else None)
        for stage, subset in (("pre_tutor", traces[:3]), ("tutor", traces[3:]), ("total", traces)):
            assert run["accounting"][stage]["calls"] == len(subset)
            for metric, per_call in dict(input_tokens=20, output_tokens=8,
                    thinking_tokens=2, cost_usd=.01, latency_s=.25).items():
                values = [t[metric] for t in subset]
                if case == "unknown_usage":
                    assert values == [None] * len(subset)
                    assert run["accounting"][stage][metric] is None
                else:
                    assert values == [per_call] * len(subset)
                    assert run["accounting"][stage][metric] == pytest.approx(sum(values))


def _check_artists(figures, htmls):
    summary = _records(htmls[-1])
    assert len(figures) == 1 and len(figures[0]) == 2
    for ax, columns in zip(figures[0], (COSTS, CALLS)):
        assert ax["legend"] == list(columns)
        assert ax["ticks"] == list(range(8))
        assert ax["labels"] == [f"{r['config']} / {r['arm']}\nknown {r['n_known_cost']}/{r['n_runs']}" for r in summary]
        assert ax["ylim"][0] == 0
        assert len(ax["bars"]) == 24
        for offset, col in enumerate(columns):
            for i, row in enumerate(summary):
                x, width, height = ax["bars"][offset * 8 + i]
                assert (x, width, height) == pytest.approx((i + (offset - 1) * .25, .25, float(row[col])))
                assert ax["ylim"][0] <= height <= ax["ylim"][1]
        assert ax["xlabel"] == "Config / arm; known-cost runs / all runs"
    assert figures[0][0]["ylabel"] == "Mean USD / run (known-cost runs only)"
    assert figures[0][1]["ylabel"] == "Calls summed over 3 runs per case/config arm"


GUARD = '''
import sys, socket, json, tempfile
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
def _deny(*a, **kw):
    raise AssertionError('AP635 forbids network')
for _name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    if hasattr(socket.socket, _name):
        setattr(socket.socket, _name, _deny)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _deny)
_tmp = tempfile.TemporaryDirectory(prefix='AP635-', dir='/tmp/opencode')
_artifact = Path(_tmp.name)
from examples import tutor_rewrite_drift_offline as _harness
_run = _harness.run_example
_tapes = []
def _record():
    result = _run()
    _tapes.append(result)
    return result
_harness.run_example = _record
import matplotlib.pyplot as _plt
_figures = []
_show = _plt.show
def _capture(*a, **kw):
    for number in _plt.get_fignums():
        _figures.append([dict(legend=[t.get_text() for t in ax.get_legend().get_texts()],
            ticks=[float(t) for t in ax.get_xticks()], labels=[t.get_text() for t in ax.get_xticklabels()],
            ylim=[float(v) for v in ax.get_ylim()], xlabel=ax.get_xlabel(), ylabel=ax.get_ylabel(),
            bars=[[float(b.get_x()+b.get_width()/2), float(b.get_width()), float(b.get_height())]
                  for b in ax.patches])
            for ax in _plt.figure(number).axes])
    return _show(*a, **kw)
_plt.show = _capture
'''


@pytest.fixture(scope="module")
def presentation():
    original = NOTEBOOK.read_bytes()
    nb = nbformat.reads(original.decode(), as_version=4)
    replacements = 0
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs, cell.execution_count = [], None
            cell.source, count = re.subn(r"ARTIFACT = ROOT / '[^']+'", "ARTIFACT = _artifact", cell.source)
            replacements += count
    assert replacements == 1
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell(
        "assert len(_tapes) == 1\n"
        "assert sorted(p.name for p in _artifact.iterdir()) == ['cost_calls.png']\n"
        "print('AP635_CAPTURE=' + json.dumps(dict(tape=_tapes[0], figures=_figures), ensure_ascii=False))\n"
        "_tmp.cleanup()\nassert not _artifact.exists()"))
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
    capture = json.loads(text.split("AP635_CAPTURE=", 1)[1])
    saved = nbformat.reads(original.decode(), as_version=4)
    saved_htmls = [o.data["text/html"] for c in saved.cells for o in c.get("outputs", [])
                   if "text/html" in o.get("data", {})]
    _check_tape(capture["tape"])
    _check_html(saved_htmls, capture["tape"])
    return htmls, capture


def test_rendered_tables_and_tape(presentation):
    htmls, capture = presentation
    _check_html(htmls, capture["tape"])


def test_display_time_artists_match_cost_table(presentation):
    htmls, capture = presentation
    _check_artists(capture["figures"], htmls)


def test_swapped_solve_final_html_rejected(presentation):
    htmls, capture = presentation
    mutated = list(htmls)
    # Swap actual cell contents, leaving headers intact; drift must remain visible.
    pattern = r"(<td>)(True|False|None)(</td>\s*<td>)(True|False|None)(</td>)"
    mutated[2], count = re.subn(pattern, lambda m: m[1]+m[4]+m[3]+m[2]+m[5], mutated[2])
    assert count > 0 and mutated[2] != htmls[2]
    with pytest.raises(AssertionError):
        _check_html(mutated, capture["tape"])


def test_known_cost_denominator_html_rejected(presentation):
    htmls, capture = presentation
    mutated = list(htmls)
    mutated[-1], count = re.subn(r"(<td>)2(</td>)", r"\g<1>3\2", mutated[-1], count=1)
    assert count == 1
    with pytest.raises(AssertionError):
        _check_html(mutated, capture["tape"])


def test_unknown_cost_zero_html_rejected(presentation):
    htmls, capture = presentation
    mutated = list(htmls)
    assert "<td>None</td>" in mutated[4]
    mutated[4] = mutated[4].replace("<td>None</td>", "<td>0.0</td>", 1)
    with pytest.raises(AssertionError):
        _check_html(mutated, capture["tape"])


def test_wrong_mean_artist_rejected(presentation):
    htmls, capture = presentation
    figures = deepcopy(capture["figures"])
    figures[0][0]["bars"][0][2] *= 2 / 3  # wrong n_runs denominator
    with pytest.raises(AssertionError):
        _check_artists(figures, htmls)


@pytest.mark.parametrize("text", ["Đáp án: 4", "Đáp án: 5", ""])
def test_transport_failure_remains_unscored(text):
    # Supplemental scorer contract only: the tape contains invalid text, not transport faults.
    from examples.tutor_rewrite_drift_offline import answer_correct
    assert answer_correct(text, "4", error="transport_timeout") is None
