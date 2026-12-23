"""AP602: independent oracle for actual HTML and artists at display time.

No expected values come from the notebook namespace or run_equivalence.
The frozen inputs below intentionally duplicate the synthetic specification.
"""
import copy
import hashlib
from html.parser import HTMLParser
import json
import math
import os
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/phobert_temperature_equivalence_offline.ipynb"
TEMPERATURES = (.5, 1., 2., 4.)
TAUS = (.2, .5, .7, .85)
HEADS = ("local", "flash", "pro")
FIXTURES = (
    ("multiple_eligible", (1., 3., 4.)),
    ("flash_first", (-2., 1., 3.)),
    ("pro_only", (-3., -2., 2.)),
    ("fallback_pro", (-2., -3., -4.)),
    ("intentional_zero_boundary", (0., -1., -2.)),
    ("temperature_route_shift", (.8, 2., 3.)),
)


def _sigmoid(z):
    return 1 / (1 + math.exp(-z))


def _eligible(logits, temperature, tau, mode):
    # Work in logit space, rather than reusing probability/route helpers.
    cutoff = math.log(tau / (1 - tau)) * (temperature if mode == "fixed" else 1)
    return [i for i, z in enumerate(logits) if z >= cutoff]


def _route(eligible):
    return eligible[0] if eligible else 2


def _changes(mode, temperature):
    return sum(_route(_eligible(z, temperature, tau, mode)) !=
               _route(_eligible(z, 1, tau, "fixed"))
               for _, z in FIXTURES for tau in TAUS)


class _Rows(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in {"th", "td"}:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in {"th", "td"} and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def _records(html):
    rows = _Rows(html).rows
    assert rows and all(len(r) == len(rows[0]) for r in rows)
    return [dict(zip(rows[0][1:], r[1:])) for r in rows[1:]]


def _check_html(htmls):
    assert len(htmls) == 3
    summary, view = _records(htmls[1]), _records(htmls[2])
    assert len(summary) == len(view) == 8
    assert [(r["threshold_mode"], float(r["temperature"])) for r in summary] == [
        (m, t) for m in ("equivalent", "fixed") for t in TEMPERATURES]
    for row in summary:
        changes = _changes(row["threshold_mode"], float(row["temperature"]))
        assert int(row["decisions"]) == 24
        assert int(row["analytic_matches"]) == 24
        assert int(row["reference_matches"]) == 24 - changes
        assert int(row["route_changes"]) == changes
    assert sum(int(r["reference_matches"]) for r in summary[:4]) == 96
    assert [(float(r["temperature"]), r["threshold_mode"]) for r in view] == [
        (t, m) for t in TEMPERATURES for m in ("fixed", "equivalent")]
    for row in view:
        t, mode = float(row["temperature"]), row["threshold_mode"]
        eligible = _eligible(FIXTURES[-1][1], t, .7, mode)
        applied = .7 if mode == "fixed" else _sigmoid(math.log(.7 / .3) / t)
        assert row["fixture_id"] == "temperature_route_shift"
        assert float(row["tau"]) == .7
        assert float(row["applied_tau"]) == pytest.approx(applied, abs=5.1e-7)
        assert int(row["route"]) == int(row["analytic_route"]) == _route(eligible)
        assert int(row["reference_route"]) == 1
        assert row["matches_reference"] == str(_route(eligible) == 1)
        assert row["analytic_eligibility_matches"] == "True"
        assert int(row["eligible_count"]) == len(eligible)
        assert row["eligible_heads"] == (", ".join(HEADS[i] for i in eligible)
                                           or "(none: fallback Pro)")
        assert row["review_status"] == "not_reviewed"
        for head, z in zip(HEADS, FIXTURES[-1][1]):
            assert float(row["p_" + head]) == pytest.approx(_sigmoid(z / t), abs=5.1e-7)
    fallback = [r for r in view if float(r["temperature"]) == 4 and r["threshold_mode"] == "fixed"]
    assert len(fallback) == 1 and fallback[0]["eligible_count"] == "0"
    assert fallback[0]["route"] == "2"


def _check_artists(figures):
    assert len(figures) == 1 and len(figures[0]) == 2
    left, right = figures[0]
    assert left["xlabel"] == "Synthetic fixture (6 decisions / 18 scores)"
    assert left["ylabel"] == "Independent sigmoid probability (unitless)"
    assert left["title"] == "Cheapest-eligible, not highest score"
    assert left["ylim"] == [0, 1.08]
    assert left["xticklabels"] == [name.replace("_", "\n") for name, _ in FIXTURES]
    assert left["legend"] == ["Local sigmoid", "Flash sigmoid", "Pro sigmoid", "Applied τ=.5"]
    assert len(left["lines"]) == 4
    for i in range(3):
        np.testing.assert_array_equal(left["lines"][i][0], np.arange(6))
        np.testing.assert_allclose(left["lines"][i][1],
                                   [_sigmoid(z[i]) for _, z in FIXTURES], rtol=0, atol=1e-14)
    np.testing.assert_array_equal(left["lines"][3], [[0, 1], [.5, .5]])
    annotations = [[HEADS[_route(_eligible(z, 1, .5, "fixed"))].title() +
                    (" fallback" if not _eligible(z, 1, .5, "fixed") else ""), [i, 1.01]]
                   for i, (_, z) in enumerate(FIXTURES)]
    assert left["annotations"] == annotations
    assert annotations[0][0] == "Local"  # Pro has highest score, but is not cheapest.
    assert annotations[3][0] == "Pro fallback"  # No eligible head, unlike pro_only.
    assert right["xlabel"] == "Temperature T (unitless)"
    assert right["ylabel"] == "Route changes vs T_ref=1 (decisions / 24 per bar)"
    assert right["title"] == "Fixed vs transported threshold; total N=192"
    assert right["ylim"] == [0, 24]
    assert list(map(float, right["xticklabels"])) == list(TEMPERATURES)
    assert right["legend"] == ["fixed", "equivalent"]
    assert len(right["bars"]) == 8
    for bar, (mode, offset, i, t) in zip(right["bars"], [
            (m, offset, i, t) for m, offset in (("fixed", -.19), ("equivalent", .19))
            for i, t in enumerate(TEMPERATURES)]):
        np.testing.assert_allclose(bar, [i + offset, .38, _changes(mode, t)], atol=1e-14, rtol=0)


GUARD = '''
import builtins, socket, json
def _ap602_block(*args, **kwargs):
    raise AssertionError('AP602 forbids network/DNS/real model backends')
for _name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    if hasattr(socket.socket, _name):
        setattr(socket.socket, _name, _ap602_block)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _ap602_block)
_ap602_import = builtins.__import__
def _ap602_offline(name, *args, _original=_ap602_import, _block=_ap602_block, **kwargs):
    if name.split('.')[0] in {'torch', 'transformers', 'onnxruntime', 'pyvi', 'huggingface_hub', 'openai', 'anthropic', 'requests', 'httpx', 'urllib3'}:
        _block()
    return _original(name, *args, **kwargs)
builtins.__import__ = _ap602_offline
from src.routers.phobert import PhoBERTRouter
for _name in ('_load_local_checkpoint', '_load_pytorch_logits_fn', '_load_onnx_logits_fn'):
    setattr(PhoBERTRouter, _name, _ap602_block)
import matplotlib.pyplot as _ap602_plt
_ap602_figures = []
_ap602_show = _ap602_plt.show
def _ap602_capture(*args, **kwargs):
    for number in _ap602_plt.get_fignums():
        f = _ap602_plt.figure(number)
        _ap602_figures.append([
            {'title': a.get_title(), 'xlabel': a.get_xlabel(), 'ylabel': a.get_ylabel(),
             'ylim': list(a.get_ylim()), 'xticklabels': [t.get_text() for t in a.get_xticklabels()],
             'legend': [t.get_text() for t in a.get_legend().get_texts()],
             'lines': [[list(l.get_xdata()), list(l.get_ydata())] for l in a.lines],
             'annotations': [[t.get_text(), list(t.xy)] for t in a.texts],
             'bars': [[p.get_x() + p.get_width()/2, p.get_width(), p.get_height()] for p in a.patches]}
            for a in f.axes])
    return _ap602_show(*args, **kwargs)
_ap602_plt.show = _ap602_capture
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
        "print('AP602_ARTISTS=' + json.dumps(_ap602_figures, default=float))"))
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
    figures = json.loads(text.split("AP602_ARTISTS=", 1)[1])
    target = os.environ.get("AP602_ARTIFACT_DIR")
    if target:
        target = Path(target)
        target.mkdir(parents=True, exist_ok=True)
        nbformat.write(nb, target / "executed.ipynb")
        (target / "presentation.json").write_text(json.dumps({
            "source_sha256": hashlib.sha256(original).hexdigest(),
            "html": htmls, "figures": figures}, indent=2))
    return htmls, figures


def test_actual_html_against_analytic_oracle(presentation):
    _check_html(presentation[0])


def test_display_time_artists_against_analytic_oracle(presentation):
    _check_artists(presentation[1])


def test_html_mutation_rejected_without_namespace_change(presentation):
    htmls = list(presentation[0])
    assert "0.844828" in htmls[2]
    htmls[2] = htmls[2].replace("0.844828", "0.944828", 1)
    with pytest.raises(AssertionError):
        _check_html(htmls)
    _check_html(presentation[0])


def test_bar_mutation_rejected_without_namespace_change(presentation):
    figures = copy.deepcopy(presentation[1])
    figures[0][1]["bars"][0][2] += 1
    with pytest.raises(AssertionError):
        _check_artists(figures)
    _check_artists(presentation[1])
