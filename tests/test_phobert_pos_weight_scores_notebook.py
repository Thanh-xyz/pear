"""Execute AP562 cells offline and check the actual persisted Run All outputs."""
import builtins
import copy
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import socket

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import nbformat
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/phobert_pos_weight_scores_offline.ipynb"


# Independent presentation oracle: deliberately do not call build_demo or the
# production score/route helpers here. These are the frozen synthetic inputs.
CASES = ("unit_control", "promote_local", "suppress_early")
TIERS = ("local", "flash", "pro")
WEIGHTS = ((1, 1, 1), (3, .5, .25), (.5, .5, 2))
PROBABILITIES = (.6, .75, .9)


class _HTMLRows(HTMLParser):
    """Read rendered cell text, not the Styler's underlying namespace frame."""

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


def _check_displayed_tables(htmls):
    assert len(htmls) == 2
    score_rows = _HTMLRows(htmls[0]).rows
    assert score_rows[0][1:] == [
        "case", "tier", "p_original", "pos_weight", "weighted_score",
        "threshold", "original_pass", "weighted_pass", "route_original", "route_weighted",
    ]
    assert len(score_rows[1:]) == 9
    for i, cells in enumerate(score_rows[1:]):
        case_i, tier_i = divmod(i, 3)
        p, w = PROBABILITIES[tier_i], WEIGHTS[case_i][tier_i]
        q = w * p / (1 - p + w * p)
        assert cells == [str(i), CASES[case_i], TIERS[tier_i], f"{p:.4f}",
                         f"{w:.2f}", f"{q:.4f}", "0.70", str(p >= .7),
                         str(q >= .7), "flash", ("flash", "local", "pro")[case_i]]
    route_rows = _HTMLRows(htmls[1]).rows
    assert route_rows[0] == ["", "route_original", "route_weighted"]
    actual = [r for r in route_rows[1:] if r[0] in CASES]
    assert actual == [[c, "flash", route] for c, route in
                      zip(CASES, ("flash", "local", "pro"))]
    assert sum(r[1] != r[2] for r in actual) == 2


def _check_rendered_geometry(figures):
    assert len(figures) == 1
    figure = figures[0]
    assert "not a PhoBERT reliability diagram" in figure["title"]
    assert len(figure["axes"]) == 3
    for k, ax in enumerate(figure["axes"]):
        assert ax["title"] == f"{CASES[k]} (3 tier points)"
        assert ax["xlabel"] == "Original Bernoulli p (unitless)"
        assert ax["ylabel"] == ("Optimal weighted BCE score (unitless)" if k == 0 else "")
        assert ax["xlim"] == [0, 1] and ax["ylim"] == [0, 1]
        assert ax["legend"] == ["Identity (w=1)", "Fixed threshold 0.70"] + [
            f"{tier}: w={w:g}" for tier, w in zip(TIERS, WEIGHTS[k])]
        assert len(ax["lines"]) == 5 and len(ax["points"]) == 3
        grid = np.linspace(0, 1, 201)
        np.testing.assert_allclose(ax["lines"][0], [grid, grid], rtol=0, atol=1e-14)
        np.testing.assert_allclose(ax["lines"][1], [[0, 1], [.7, .7]])
        for j, (p, w) in enumerate(zip(PROBABILITIES, WEIGHTS[k])):
            q = w * p / (1 - p + w * p)
            expected_curve = w * grid / (1 - grid + w * grid)
            np.testing.assert_allclose(ax["lines"][j + 2], [grid, expected_curve],
                                       rtol=0, atol=1e-14)
            np.testing.assert_allclose(ax["points"][j], [[p, q]], rtol=0, atol=1e-14)


@pytest.fixture(scope="module")
def clean_kernel_presentation():
    """Run All in a new process; inject guards/capture without writing source."""
    from nbclient import NotebookClient

    original = NOTEBOOK.read_bytes()
    nb = nbformat.reads(original.decode(), as_version=4)
    guard = nbformat.v4.new_code_cell('''
import builtins, socket, json
def _ap591_block(*args, **kwargs):
    raise AssertionError('AP591 forbids network/model access')
for _name in ('connect', 'connect_ex'):
    setattr(socket.socket, _name, _ap591_block)
for _name in ('create_connection', 'getaddrinfo'):
    setattr(socket, _name, _ap591_block)
_ap591_import = builtins.__import__
def _ap591_offline(name, *args, **kwargs):
    if name.split('.')[0] in {'torch', 'transformers', 'huggingface_hub', 'requests', 'httpx', 'urllib3'}:
        _ap591_block()
    return _ap591_import(name, *args, **kwargs)
builtins.__import__ = _ap591_offline
import matplotlib.pyplot as _plt
_ap591_figures = []
_ap591_show = _plt.show
def _ap591_capture(*args, **kwargs):
    for number in _plt.get_fignums():
        f = _plt.figure(number)
        _ap591_figures.append({'title': f._suptitle.get_text(), 'axes': [
            {'title': a.get_title(), 'xlabel': a.get_xlabel(), 'ylabel': a.get_ylabel(),
             'xlim': list(a.get_xlim()), 'ylim': list(a.get_ylim()),
             'legend': [t.get_text() for t in a.get_legend().get_texts()],
             'lines': [[list(l.get_xdata()), list(l.get_ydata())] for l in a.lines],
             'points': [c.get_offsets().tolist() for c in a.collections]}
            for a in f.axes]})
    return _ap591_show(*args, **kwargs)
_plt.show = _ap591_capture
''')
    nb.cells.insert(0, guard)
    nb.cells.append(nbformat.v4.new_code_cell(
        "print('AP591_GEOMETRY=' + json.dumps(_ap591_figures))"))
    NotebookClient(nb, timeout=120, kernel_name="python3", resources={
        "metadata": {"path": str(ROOT / "notebooks")}}).execute()
    assert NOTEBOOK.read_bytes() == original
    outputs = [o for c in nb.cells if c.cell_type == "code" for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    htmls = [o.data["text/html"] for o in outputs if "text/html" in o.get("data", {})]
    geometry_text = "".join(o.get("text", "") for o in nb.cells[-1].outputs)
    figures = json.loads(geometry_text.split("AP591_GEOMETRY=", 1)[1])
    assert sum("image/png" in o.get("data", {}) for o in outputs) == 1
    artifact_dir = os.environ.get("AP591_ARTIFACT_DIR")
    if artifact_dir:
        target = Path(artifact_dir)
        target.mkdir(parents=True, exist_ok=True)
        nbformat.write(nb, target / "executed.ipynb")
        (target / "presentation.json").write_text(json.dumps({
            "source_sha256": hashlib.sha256(original).hexdigest(),
            "html": htmls, "figures": figures}, indent=2))
    return htmls, figures


def test_clean_kernel_actual_display_and_geometry(clean_kernel_presentation):
    htmls, figures = clean_kernel_presentation
    _check_displayed_tables(htmls)
    _check_rendered_geometry(figures)


def test_table_mutation_detected_without_namespace_change(clean_kernel_presentation):
    htmls, _ = clean_kernel_presentation
    mutated = list(htmls)
    assert "0.8182" in mutated[0]
    mutated[0] = mutated[0].replace("0.8182", "0.9182", 1)
    with pytest.raises(AssertionError):
        _check_displayed_tables(mutated)


def test_scatter_mutation_detected_without_namespace_change(clean_kernel_presentation):
    _, figures = clean_kernel_presentation
    mutated = copy.deepcopy(figures)
    mutated[0]["axes"][1]["points"][0][0][1] += .1
    with pytest.raises(AssertionError):
        _check_rendered_geometry(mutated)


@pytest.fixture
def executed(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("Network/model access forbidden in AP562")

    for name in ("connect", "connect_ex"):
        monkeypatch.setattr(socket.socket, name, blocked)
    for name in ("create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, blocked)
    original_import = builtins.__import__

    def offline_import(name, *args, **kwargs):
        if name.split(".")[0] in {"torch", "transformers", "huggingface_hub", "requests", "httpx", "urllib3"}:
            blocked()
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", offline_import)
    monkeypatch.chdir(ROOT / "notebooks")
    monkeypatch.setattr(plt, "show", lambda: None)
    namespace = {"__name__": "__main__"}
    try:
        for cell in nbformat.read(NOTEBOOK, as_version=4).cells:
            if cell.cell_type == "code":
                exec(compile(cell.source, str(NOTEBOOK), "exec"), namespace)
        yield namespace
    finally:
        plt.close("all")


def test_executed_numeric_witnesses_and_manifest(executed):
    ns = executed
    frame, manifest = ns["frame"], ns["manifest"]
    assert len(frame) == 9 and len(ns["witnesses"]) == 2
    assert ns["routes"].route_weighted.tolist() == ["flash", "local", "pro"]
    assert manifest["synthetic_only"] is True
    assert manifest["review_status"] == "not_reviewed"
    assert manifest["seed"] is None
    assert manifest["threshold"] == 0.7
    assert manifest["fixture_sha256"] == hashlib.sha256(ns["fixture_json"].encode()).hexdigest()
    assert manifest["harness_sha256"] == hashlib.sha256(
        (ROOT / "examples/phobert_pos_weight_scores_offline.py").read_bytes()
    ).hexdigest()
    # Frozen fixture fingerprint catches accidental presentation-side input changes.
    from examples.phobert_pos_weight_scores_offline import build_demo
    expected = build_demo()[ns["fixture_columns"]].to_json(orient="records", double_precision=15)
    assert ns["fixture_json"] == expected
    np.testing.assert_allclose(frame.p_ideal_recovered, frame.p_original)


def test_figure_axes_units_legend_and_identity(executed):
    axes = executed["axes"]
    assert len(axes) == 3
    for ax in axes:
        assert ax.get_xlim() == (0, 1) and ax.get_ylim() == (0, 1)
        assert "unitless" in ax.get_xlabel()
        assert ax.get_legend() is not None
        assert len(ax.collections) == 3
        identity = ax.lines[0]
        np.testing.assert_array_equal(identity.get_xdata(), identity.get_ydata())
    assert "unitless" in axes[0].get_ylabel()
    assert "not a PhoBERT reliability diagram" in executed["fig"]._suptitle.get_text()


def test_saved_clean_kernel_outputs_and_scope():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    assert nb.metadata.synthetic_only is True
    assert nb.metadata.review_status == "not_reviewed"
    assert nb.metadata.seed is None
    code = [c for c in nb.cells if c.cell_type == "code"]
    assert [c.execution_count for c in code] == list(range(1, len(code) + 1))
    outputs = [o for cell in code for o in cell.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    text = "\n".join(o.get("text", "") for o in outputs)
    assert "Numeric assertions PASS" in text
    assert "Routing changed: 2/3" in text
    assert '"review_status": "not_reviewed"' in text
    assert any("text/html" in o.get("data", {}) for o in outputs)
    _check_displayed_tables([
        o.data["text/html"] for o in outputs if "text/html" in o.get("data", {})
    ])
    images = [o.data["image/png"] for o in outputs if "image/png" in o.get("data", {})]
    assert len(images) == 1
    import base64
    assert base64.b64decode(images[0]).startswith(b"\x89PNG\r\n\x1a\n")
    source = "\n".join(c.source for c in code)
    assert "from examples.phobert_pos_weight_scores_offline import" in source
    assert "def ideal_weighted_score" not in source
    assert "def illustrative_route" not in source
