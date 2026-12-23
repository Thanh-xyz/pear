"""AP626: independent numeric oracle for saved and clean-kernel HTML, not markers."""
import ast
from copy import deepcopy
from html import escape
from html.parser import HTMLParser
import math
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/phobert_padding_invariance_offline.ipynb"
CONDITIONS = ("solo", "batch2", "batch4", "reordered", "pad_changed",
              "attended_changed", "ignored_mask")
# Deliberately frozen here: never import fixture/expected values from the view.
TOKENS = {"short": [1, 2], "long": [1, 2, 3, 4, 5, 6],
          "tiny": [2], "medium": [4, 5, 6, 7]}


def _oracle():
    rows, deltas = {}, {}
    for condition in CONDITIONS:
        for id_, original in TOKENS.items():
            tokens = [1, 3] if (id_, condition) == ("short", "attended_changed") else original[:]
            width = len(tokens) if condition == "solo" else (
                4 if condition == "batch2" and id_ in {"tiny", "medium"} else 6)
            pads = list(range(len(tokens), width))
            ids = tokens + [97 if condition == "pad_changed" else 17] * len(pads)
            total = sum(ids) if condition == "ignored_mask" else sum(tokens)
            logits = [total / 10, -total / 10, (total - 10) / 10]
            probability = [1 / (1 + math.exp(-x)) for x in logits]
            rows[id_, condition] = dict(
                id=id_, condition=condition, input_ids=ids,
                attention_mask=[1] * len(tokens) + [0] * len(pads),
                valid_tokens=len(tokens), pad_tokens=len(pads), pad_positions=pads,
                logits=logits, probability=probability, review_status="not_reviewed")
            if condition != "solo":
                base = rows[id_, "solo"]
                deltas[id_, condition] = dict(id=id_, condition=condition, **{
                    "max_abs_delta_" + field: max(abs(a - b) for a, b in zip(
                        rows[id_, condition][field], base[field]))
                    for field in ("logits", "probability")})
    assert len(rows) == 28 and len(deltas) == 24
    assert rows["short", "solo"]["logits"] == [.3, -.3, -.7]
    invariant = [r for (i, c), r in deltas.items() if c in CONDITIONS[1:5]]
    assert len(invariant) == 16
    assert all(r["max_abs_delta_probability"] == r["max_abs_delta_logits"] == 0
               for r in invariant)
    return rows, deltas


class _Table(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in {"td", "th"}:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in {"td", "th"} and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def _records(html):
    rows = _Table(html).rows
    assert rows and all(len(r) == len(rows[0]) for r in rows)
    assert len(set(rows[0])) == len(rows[0])
    return [dict(zip(rows[0][1:], row[1:])) for row in rows[1:]]


def _check(actual, expected, keys=("id", "condition")):
    indexed = {tuple(row[k] for k in keys): row for row in actual}
    assert len(indexed) == len(actual) == len(expected), "missing/duplicate rows"
    assert indexed.keys() == expected.keys(), "ID/condition mismatch"
    for key, want in expected.items():
        row = indexed[key]
        assert row.keys() == want.keys()
        for field, value in want.items():
            if isinstance(value, list):
                parsed = ast.literal_eval(row[field])
                assert isinstance(parsed, list) and len(parsed) == len(value)
                assert parsed == pytest.approx(value, abs=1e-12, rel=1e-12)
            elif isinstance(value, (float, int)):
                # Scalar deltas in pandas HTML are rounded to six decimals.
                assert float(row[field]) == pytest.approx(value, abs=5.1e-7, rel=1e-12)
            else:
                assert row[field] == value


def _htmls(nb):
    return [o.data["text/html"] for c in nb.cells if c.cell_type == "code"
            for o in c.outputs if "text/html" in o.get("data", {})]


def _check_html(htmls, *, full):
    assert len(htmls) == (4 if full else 3)
    rows, deltas = _oracle()
    short = {k: r for k, r in rows.items() if k[0] == "short"}
    _check(_records(htmls[0]), short)
    tokens = {("short", "batch4", str(p)): dict(
        id="short", condition="batch4", position=p, input_id=t,
        attention_mask=int(p < 2), region="attend" if p < 2 else "PAD (ignored)")
        for p, t in enumerate([1, 2, 17, 17, 17, 17])}
    _check(_records(htmls[1]), tokens, ("id", "condition", "position"))
    _check(_records(htmls[2]), deltas)
    if full:
        _check(_records(htmls[3]), rows)


GUARD = '''
import builtins, socket, sys
def _blocked(*args, **kwargs):
    raise AssertionError('AP626 forbids network and real model/runtime imports')
for _name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    if hasattr(socket.socket, _name):
        setattr(socket.socket, _name, _blocked)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _blocked)
_original_import = builtins.__import__
def _offline(name, *args, **kwargs):
    top = name.split('.')[0]
    if top in {'torch', 'onnx', 'huggingface_hub', 'pyvi', 'requests', 'httpx', 'openai', 'anthropic'}:
        _blocked()
    if top in {'transformers', 'onnxruntime'}:
        module = sys.modules.get(top)
        if module is None or getattr(module, '__file__', None) is not None:
            _blocked()
    return _original_import(name, *args, **kwargs)
builtins.__import__ = _offline
from notebooks import phobert_padding_invariance_view as _view
_run_original = _view.run_demo
_view.run_demo = lambda *args, **kwargs: _run_original(_work_root)
'''


@pytest.fixture(scope="module")
def presentation(tmp_path_factory):
    target = tmp_path_factory.mktemp("ap626")
    original = NOTEBOOK.read_bytes()
    saved = nbformat.reads(original.decode(), as_version=4)
    nb = deepcopy(saved)
    for c in nb.cells:
        if c.cell_type == "code":
            c.outputs, c.execution_count = [], None
    setup = f"import sys\nsys.path.insert(0, {str(ROOT)!r})\n_work_root = {str(target)!r}\n"
    nb.cells.insert(0, nbformat.v4.new_code_cell(setup + GUARD))
    # Additional rendered table exposes all 28 predictions (saved UI shows 7).
    nb.cells.append(nbformat.v4.new_code_cell(
        "with __import__('pandas').option_context('display.max_rows', 100, "
        "'display.max_columns', None, 'display.max_colwidth', 200):\n"
        "    display(result['rows'].drop(columns=['text']))"))
    try:
        NotebookClient(nb, timeout=120, kernel_name="python3", resources={
            "metadata": {"path": str(ROOT)}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == original
    assert all(c.execution_count is not None for c in nb.cells if c.cell_type == "code")
    assert not any(o.output_type == "error" for c in nb.cells for o in c.get("outputs", []))
    return _htmls(saved), _htmls(nb)


@pytest.mark.parametrize("source", [0, 1], ids=["saved", "clean-kernel"])
def test_html_against_independent_oracle(presentation, source):
    _check_html(presentation[source], full=bool(source))


def _render(records):
    columns = list(records[0])
    def tr(values):
        return "<tr>" + "".join("<td>" + escape(str(v)) + "</td>" for v in values) + "</tr>"
    return "<table>" + tr([""] + columns) + "".join(
        tr([i] + [r[c] for c in columns]) for i, r in enumerate(records)) + "</table>"


@pytest.mark.parametrize("source", [0, 1], ids=["saved", "clean-kernel"])
@pytest.mark.parametrize("mutation", ["swap-id", "mask", "zero-delta"])
def test_mutated_html_is_rejected(presentation, source, mutation):
    htmls = list(presentation[source])
    table = 0 if mutation == "mask" else 2
    records = _records(htmls[table])
    if mutation == "swap-id":
        a = next(r for r in records if r["id"] == "short" and r["condition"] == "attended_changed")
        b = next(r for r in records if r["id"] == "long" and r["condition"] == "attended_changed")
        a["id"], b["id"] = b["id"], a["id"]
    elif mutation == "mask":
        next(r for r in records if r["condition"] == "batch4")["attention_mask"] = "[1, 1, 1, 0, 0, 0]"
    else:
        next(r for r in records if r["id"] == "short" and r["condition"] == "ignored_mask")[
            "max_abs_delta_probability"] = "0.000000"
    htmls[table] = _render(records)
    with pytest.raises(AssertionError):
        _check_html(htmls, full=bool(source))


def test_matching_is_keyed_not_positional(presentation):
    htmls = [_render(list(reversed(_records(h)))) for h in presentation[1]]
    _check_html(htmls, full=True)
