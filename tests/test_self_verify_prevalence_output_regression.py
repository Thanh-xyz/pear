"""AP620: output-only regression with an independent finite-count oracle."""
import copy
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/self_verify_prevalence_shift_offline.ipynb"
WRONG = (0, 20, 50, 80, 100)


class Table(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("th", "td"):
            self.cell = ""

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag in ("th", "td") and self.cell is not None:
            self.row.append(self.cell.strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def tables(htmls):
    result = {}
    for html in htmls:
        rows = Table(html).rows
        if rows:
            header = rows[0][1:]  # pandas index is not a data column
            result[tuple(header)] = [dict(zip(header, row[1:])) for row in rows[1:]]
    return result


def oracle(n_wrong):
    # Locked AP327 specification, NOT imports/calls to fixture, score or transport.
    # Each five correct: four yes; each five incorrect: one yes.
    events = [(True, rank % 5 != 0) for rank in range(100 - n_wrong)]
    events += [(False, rank % 5 == 0) for rank in range(n_wrong)]
    tp, fn, fp, tn = [sum((c, y) == pair for c, y in events)
                      for pair in ((True, True), (True, False),
                                   (False, True), (False, False))]
    assert tp + fn + fp + tn == len(events) == 100
    accepted = tp + fp
    return dict(wrong_prevalence=n_wrong / 100, total=100,
                correct_before=tp + fn, wrong_before=fp + tn,
                accepted=accepted, accepted_correct=tp, accepted_wrong=fp,
                escalated=fn + tn, rejected_correct=fn, rejected_wrong=tn,
                missing_verdict=0, unknown_correctness=0,
                assumed_sensitivity=.8, assumed_specificity=.8,
                sensitivity=tp / (tp + fn) if tp + fn else None,
                observed_specificity=tn / (fp + tn) if fp + tn else None,
                acceptance_rate=accepted / 100, accepted_precision=tp / accepted,
                accepted_error_rate=fp / accepted, wrong_return_rate=fp / 100,
                escalation_rate=(fn + tn) / 100)


def check_html(htmls):
    parsed = tables(htmls)
    for marker in ("accepted_correct", "accepted_precision"):
        rows, = [v for k, v in parsed.items() if marker in k]
        assert len(rows) == 5
        for actual, wrong in zip(rows, WRONG):
            expected = oracle(wrong)
            for key, value in actual.items():
                if expected[key] is None:
                    assert value == "NaN", (key, wrong, value)
                else:
                    assert float(value) == pytest.approx(expected[key], abs=5.1e-7), (key, wrong)
    missing, = [v for k, v in parsed.items() if k == ("verdict", "count", "denominator")]
    assert missing == [dict(verdict=v, count=str(n), denominator="20")
                       for v, n in (("yes", 10), ("no", 9), ("unparseable", 1))]
    denominators, = [v for k, v in parsed.items() if k == ("metric", "numerator", "denominator")]
    assert {r["metric"]: (r["numerator"], r["denominator"]) for r in denominators} == {
        "sensitivity": ("accepted_correct", "correct_before"),
        "observed_specificity": ("rejected_wrong", "wrong_before"),
        "accepted_precision": ("accepted_correct", "accepted"),
        "accepted_error_rate": ("accepted_wrong", "accepted"),
        "wrong_return_rate": ("accepted_wrong", "total"),
        "acceptance_rate": ("accepted", "total"),
        "escalation_rate": ("escalated", "total")}


def check_artists(figures):
    assert len(figures) == 1 and len(figures[0]) == 2
    specs = [
        [("P(yes | correct), fixed", "assumed_sensitivity"),
         ("P(no | incorrect), fixed", "assumed_specificity")],
        [("Correct / accepted (precision)", "accepted_precision"),
         ("Wrong / accepted (accepted risk)", "accepted_error_rate"),
         ("Wrong accepted / all incoming", "wrong_return_rate")]]
    for ax, spec in zip(figures[0], specs):
        assert ax["xlabel"] == "Incorrect-solution prevalence [fraction, 0–1]"
        assert ax["ylabel"] == "Probability / risk [fraction, 0–1]"
        assert ax["xlim"] == [0, 1] and ax["ylim"] == [0, 1.05]
        assert ax["legend"] == [label for label, _ in spec]
        assert len(ax["lines"]) == len(spec)
        for line, (label, key) in zip(ax["lines"], spec):
            assert line["label"] == label
            np.testing.assert_allclose(line["x"], [w / 100 for w in WRONG], rtol=0, atol=1e-14)
            np.testing.assert_allclose(line["y"], [oracle(w)[key] for w in WRONG], rtol=0, atol=1e-14)


GUARD = '''
import socket, json, sys
def _deny(*a, **kw):
    raise AssertionError('AP620 network forbidden')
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
        _figures.append([dict(xlabel=ax.get_xlabel(), ylabel=ax.get_ylabel(),
            xlim=list(ax.get_xlim()), ylim=list(ax.get_ylim()),
            legend=[t.get_text() for t in ax.get_legend().get_texts()],
            lines=[dict(label=l.get_label(), x=list(l.get_xdata()), y=list(l.get_ydata())) for l in ax.lines])
            for ax in _plt.figure(number).axes])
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
        "assert not ({'torch', 'transformers', 'ollama', 'sentence_transformers'} & set(sys.modules))\n"
        "print('AP620_CAPTURE=' + json.dumps(dict(figures=_figures, probe=probe_local.to_dict('records')), default=float))"))
    try:
        NotebookClient(nb, timeout=120, kernel_name="python3",
                       resources={"metadata": {"path": str(ROOT)}}).execute()
    finally:
        assert original == NOTEBOOK.read_bytes()
    codes = [c for c in nb.cells if c.cell_type == "code"]
    assert all(c.execution_count is not None for c in codes)
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    assert sum("image/png" in o.get("data", {}) for o in outputs) == 1
    htmls = [o.data["text/html"] for o in outputs if "text/html" in o.get("data", {})]
    text = "".join(o.get("text", "") for o in codes[-1].outputs)
    captured = json.loads(text.split("AP620_CAPTURE=", 1)[1])
    target = os.environ.get("AP620_ARTIFACT_DIR")
    if target:
        target = Path(target)
        target.mkdir(parents=True, exist_ok=True)
        nbformat.write(nb, target / "executed.ipynb")
        (target / "presentation.json").write_text(json.dumps(dict(
            notebook_sha256=hashlib.sha256(original).hexdigest(), html=htmls, **captured), indent=2))
    return htmls, captured


def test_displayed_html_counts_rates_endpoints_and_denominators(presentation):
    check_html(presentation[0])
    assert [oracle(w)["accepted_precision"] for w in (20, 50, 80)] == pytest.approx([16 / 17, .8, .5])


def test_lines_at_display_not_post_execution_namespace(presentation):
    check_artists(presentation[1]["figures"])


def test_missing_verdict_not_negative_or_incorrect(presentation):
    probe = presentation[1]["probe"]
    assert len(probe) == 20
    assert sum(e["correctness"] == "correct" for e in probe) == 10
    assert sum(e["correctness"] == "incorrect" for e in probe) == 10
    missing = [e for e in probe if e["verdict"] == "unparseable"]
    assert len(missing) == 1 and missing[0]["correctness"] == "correct"


def test_displayed_precision_mutation_rejected(presentation):
    htmls = list(presentation[0])
    index, = [i for i, h in enumerate(htmls) if "accepted_precision" in h and "assumed_specificity" in h]
    assert "0.941176" in htmls[index]
    htmls[index] = htmls[index].replace("0.941176", "0.841176", 1)
    with pytest.raises(AssertionError):
        check_html(htmls)


@pytest.mark.parametrize("mutation", ["precision", "prevalence"])
def test_display_time_line_mutation_rejected(presentation, mutation):
    figures = copy.deepcopy(presentation[1]["figures"])
    line = figures[0][1]["lines"][0]
    if mutation == "precision":
        line["y"][1] += .1
    else:
        line["x"] = [1 - x for x in line["x"]]
    with pytest.raises(AssertionError):
        check_artists(figures)
