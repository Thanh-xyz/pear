"""AP604: independent ID joins versus rendered HTML and figure artists.

Only the input fixture is injected; neither analyze nor notebook dataframes are
used as an oracle. Execution is on an in-memory copy in a fresh offline kernel.
"""
from copy import deepcopy
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re

import pytest


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/83_chain_source_composition_offline.ipynb"


def fixed_input():
    records, manifest = [], []
    cases = [
        ("e1", "easy", False, True), ("e2", "easy", False, True),
        ("h1", "hard", True, True), ("h2", "hard", True, False),
        ("unknown", "easy", None, None), ("error", "hard", None, None),
    ]
    for id_, source, left, right in cases:
        meta = dict(id=id_, source=source, split="val", mode="full")
        manifest.append(meta)
        for config, correct in (("C0", left), ("C2", right)):
            row = dict(meta, config=config, correct=correct,
                       final_text=None if id_ == "error" else "synthetic")
            if id_ == "error":
                row["error"] = "synthetic transport failure"
            records.append(row)
    for i in range(8):
        for prefix, source, config, correct in (
            ("left", "easy", "C0", True), ("right", "hard", "C2", False)
        ):
            meta = dict(id=f"{prefix}-{i}", source=source, split="val", mode="full")
            manifest.append(meta)
            records.append(dict(meta, config=config, correct=correct, final_text="synthetic"))
    return dict(records=records, manifest=manifest,
                source_weights={"easy": .75, "hard": .25})


def independently_join(fixture):
    def key(row):
        return row["split"], row["id"], row["mode"]

    def summary(rows):
        sides = [{key(r): r for r in rows if r["config"] == c} for c in ("C0", "C2")]
        left, right = sides
        common = left.keys() & right.keys()
        errors = [k for k in common if left[k].get("error") or right[k].get("error")]
        graded = [k for k in common if k not in errors
                  and type(left[k]["correct"]) is bool and type(right[k]["correct"]) is bool]
        a = sum(left[k]["correct"] for k in graded) / len(graded) if graded else None
        b = sum(right[k]["correct"] for k in graded) / len(graded) if graded else None
        return dict(n_left=len(left), n_right=len(right), n_left_only=len(left.keys()-right.keys()),
                    n_right_only=len(right.keys()-left.keys()), n_matched=len(common),
                    n_pair_graded=len(graded), n_error=len(errors),
                    n_unknown=len(common)-len(graded)-len(errors),
                    left_match_coverage=len(common)/len(left) if left else None,
                    right_match_coverage=len(common)/len(right) if right else None,
                    left_accuracy=a, right_accuracy=b,
                    delta_accuracy=b-a if graded else None)

    rows = fixture["records"]
    left = {key(r) for r in rows if r["config"] == "C0"}
    right = {key(r) for r in rows if r["config"] == "C2"}
    scopes = {"overall": summary(rows), "common_scope": summary([r for r in rows if key(r) in left & right])}
    sources = {}
    for source in sorted(fixture["source_weights"]):
        manifest = {key(r) for r in fixture["manifest"] if r["source"] == source}
        result = summary([r for r in rows if key(r) in manifest])
        n = len(manifest)
        result.update(n_manifest=n, left_observed=result["n_left"], right_observed=result["n_right"],
                      left_observed_fraction=result["n_left"]/n,
                      right_observed_fraction=result["n_right"]/n,
                      left_graded_pair_fraction=result["n_pair_graded"]/result["n_left"] if result["n_left"] else None,
                      right_graded_pair_fraction=result["n_pair_graded"]/result["n_right"] if result["n_right"] else None)
        sources[source] = result
    missing = [s for s, r in sources.items() if r["delta_accuracy"] is None]
    weighted = None if missing else sum(fixture["source_weights"][s]*r["delta_accuracy"] for s, r in sources.items())
    return scopes, sources, weighted, missing


class TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.row, self.cell = [], [], None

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
        elif tag == "tr" and self.row:
            self.rows.append(self.row)


def rendered_tables(nb):
    tables = []
    for cell in nb.cells:
        for output in cell.get("outputs", []):
            html = output.get("data", {}).get("text/html", "")
            if "<table" in html:
                parser = TableParser()
                parser.feed(html)
                headers = parser.rows[0]
                tables.append([dict(zip(headers, row)) for row in parser.rows[1:]])
    return tables


def table_with(tables, column):
    found = [t for t in tables if t and column in t[0]]
    assert len(found) == 1, column
    return found[0]


def numeric(actual, expected):
    if expected is None:
        assert actual in ("None", "NaN", "nan"), actual
    else:
        assert float(actual) == pytest.approx(expected, abs=5.1e-7)


FIGURE_CAPTURE = """
display({'application/json': {'ap604_figure': {
    'xlabel': ax.get_xlabel(), 'title': ax.get_title(),
    'labels': [t.get_text() for t in ax.get_yticklabels()],
    'bars': [{'x': p.get_x(), 'y': p.get_y()+p.get_height()/2,
              'width': p.get_width()} for p in ax.patches],
    'annotations': [{'text': t.get_text(), 'xy': list(t.xy)}
                    for t in ax.texts if hasattr(t, 'xy')],
    'texts': [t.get_text() for t in ax.texts],
}}}, raw=True)
"""


@pytest.fixture(scope="module", params=["complete", "missing_hard"])
def rendered(request):
    import nbformat
    from nbclient import NotebookClient

    fixture = fixed_input()
    if request.param == "missing_hard":
        fixture["records"] = [r for r in fixture["records"] if r["source"] != "hard"]
    before = hashlib.sha256(NOTEBOOK.read_bytes()).hexdigest()
    nb = nbformat.read(NOTEBOOK, as_version=4)
    # Kernel transport is established before these guards; notebook networking
    # (including DNS) is denied before any original cell is executed.
    bootstrap = """
import socket
def _ap604_denied(*args, **kwargs):
    raise AssertionError('AP604 network forbidden')
socket.create_connection = _ap604_denied
socket.getaddrinfo = _ap604_denied
socket.socket.connect = _ap604_denied
socket.socket.connect_ex = _ap604_denied
from pathlib import Path
import sys, json
sys.path.insert(0, str(Path.cwd()))
from examples import chain_source_composition_offline as _ap604_helper
_ap604_input = json.loads(INPUT_JSON)
_ap604_helper.fixed_fixture = lambda: json.loads(json.dumps(_ap604_input))
""".replace("INPUT_JSON", repr(json.dumps(fixture)))
    nb.cells.insert(0, nbformat.v4.new_code_cell(bootstrap))
    # Capture artists of the very figure displayed as PNG, not a second plot.
    plot_cells = [c for c in nb.cells if c.cell_type == "code" and "display(fig)" in c.source]
    assert len(plot_cells) == 1
    plot_cells[0].source += "\n" + FIGURE_CAPTURE
    NotebookClient(nb, timeout=120, kernel_name="python3",
                   resources={"metadata": {"path": str(ROOT)}}).execute()
    assert hashlib.sha256(NOTEBOOK.read_bytes()).hexdigest() == before
    codes = [c for c in nb.cells if c.cell_type == "code"]
    assert all(c.execution_count is not None for c in codes)
    assert not any(o.output_type == "error" for c in codes for o in c.outputs)
    assert sum("image/png" in o.get("data", {}) for c in codes for o in c.outputs) == 1
    return nb, fixture


def assert_row_keys(rows, key, expected):
    """Require complete, unique rendered identities before comparing values."""
    keys = [row[key] for row in rows]
    assert len(keys) == len(expected) and set(keys) == set(expected), (
        f"row keys for {key}: expected {sorted(expected)}, got {keys}"
    )


def check_rendered(nb, fixture):
    scopes, sources, weighted, missing = independently_join(fixture)
    tables = rendered_tables(nb)
    coverage_rows = table_with(tables, "n_manifest")
    assert_row_keys(coverage_rows, "source", sources)
    for row in coverage_rows:
        expected = sources[row["source"]]
        for field in row:
            if field not in ("", "source"):
                numeric(row[field], expected[field])
    scope_rows = table_with(tables, "scope")
    assert_row_keys(scope_rows, "scope", scopes)
    for row in scope_rows:
        expected = scopes[row["scope"]]
        numeric(row["n_manifest_full_population"], len(fixture["manifest"]))
        for field, value in expected.items():
            numeric(row[field], value)
    source_tables = [t for t in tables if t and "source" in t[0] and "delta_accuracy" in t[0]]
    assert len(source_tables) == 1
    assert_row_keys(source_tables[0], "source", sources)
    for row in source_tables[0]:
        for field in ("n_pair_graded", "left_accuracy", "right_accuracy", "delta_accuracy"):
            numeric(row[field], sources[row["source"]][field])
    weights = table_with(tables, "locked_weight_fraction")
    assert {r["source"]: float(r["locked_weight_fraction"]) for r in weights} == fixture["source_weights"]
    assert sum(float(r["locked_weight_fraction"]) for r in weights) == 1
    row, = table_with(tables, "weighted_delta")
    numeric(row["weighted_delta"], weighted)
    numeric(row["weight_sum"], 1)
    assert row["renormalized"] == "False"
    assert row["missing_weighted_sources"] == (", ".join(missing) or "(none)")
    overall = scopes["overall"]
    if not missing:
        assert overall["delta_accuracy"] == .25
        assert weighted == .625 != overall["delta_accuracy"]
    figures = [o["data"]["application/json"]["ap604_figure"] for c in nb.cells
               for o in c.get("outputs", []) if "ap604_figure" in o.get("data", {}).get("application/json", {})]
    fig, = figures
    assert "percentage points" in fig["xlabel"]
    assert "not marginal accuracy" in fig["title"]
    deltas = [r["delta_accuracy"] for r in sources.values()] + [weighted]
    bars = {round(p["y"]): p for p in fig["bars"]}
    assert set(bars) == {i for i, d in enumerate(deltas) if d is not None}
    for i, delta in enumerate(deltas):
        if delta is None:
            continue
        assert bars[i]["x"] == 0
        assert bars[i]["width"] == pytest.approx(delta*100)
        assert {"text": f"{delta*100:+.1f} pp", "xy": [delta*100, i]} in fig["annotations"]
    for i, (source, result) in enumerate(sources.items()):
        assert fig["labels"][i] == f"{source} (graded pairs n={result['n_pair_graded']})"
    if missing:
        assert sum("missing — no renormalization" in t for t in fig["texts"]) == len(missing)+1
    text = json.dumps([o for c in nb.cells for o in c.get("outputs", [])], ensure_ascii=False)
    for warning in ("WARNING ONLY", "NOT AN OFFICIAL METRIC", "marginal accuracy", "do not report as improvement"):
        assert warning in text


def test_independent_rendered_output(rendered):
    check_rendered(*rendered)


@pytest.mark.parametrize("table_column,key", [
    ("n_manifest", "source"), ("scope", "scope"), ("delta_accuracy", "source"),
])
@pytest.mark.parametrize("corruption", ["delete_row", "duplicate_key", "duplicate_row"])
def test_negative_controls_reject_missing_or_duplicate_rows(rendered, table_column, key, corruption):
    nb, fixture = rendered
    changed = deepcopy(nb)
    mutations = 0
    for cell in changed.cells:
        for output in cell.get("outputs", []):
            data = output.get("data", {})
            html = data.get("text/html", "")
            if "<table" not in html:
                continue
            parser = TableParser()
            parser.feed(html)
            headers = parser.rows[0]
            if table_column not in headers or key not in headers:
                continue
            rows = re.findall(r"<tr\b[^>]*>.*?</tr>", html, flags=re.DOTALL)
            assert len(rows) == 3  # header plus two source/scope identities
            first, second = parser.rows[1:]
            first_key, second_key = first[headers.index(key)], second[headers.index(key)]
            assert first_key != second_key
            if corruption == "delete_row":
                replacement = ""
            elif corruption == "duplicate_row":
                replacement = rows[2] + rows[2]
            else:
                # Preserve row count: duplicate only the identity, not the row.
                replacement = rows[2].replace(f"<td>{second_key}</td>", f"<td>{first_key}</td>")
                assert replacement != rows[2]
            data["text/html"] = html.replace(rows[2], replacement, 1)
            mutations += 1
    assert mutations == 1
    with pytest.raises(AssertionError, match="row keys"):
        check_rendered(changed, fixture)


@pytest.mark.parametrize("corruption", ["weighted_delta", "figure_unit"])
def test_negative_controls_reject_display_corruption(rendered, corruption):
    nb, fixture = rendered
    changed = deepcopy(nb)
    mutations = 0
    for cell in changed.cells:
        for output in cell.get("outputs", []):
            data = output.get("data", {})
            if corruption == "weighted_delta" and "weighted_delta" in data.get("text/html", ""):
                # Edit the actual rendered numeric cell, including the missing case.
                parser = TableParser()
                parser.feed(data["text/html"])
                value = dict(zip(parser.rows[0], parser.rows[1]))["weighted_delta"]
                old = f"<td>{value}</td>"
                assert data["text/html"].count(old) >= 1
                data["text/html"] = data["text/html"].replace(old, "<td>0.123</td>", 1)
                mutations += 1
            if corruption == "figure_unit" and "ap604_figure" in data.get("application/json", {}):
                data["application/json"]["ap604_figure"]["xlabel"] = "Paired accuracy delta (fraction)"
                mutations += 1
    assert mutations == 1
    with pytest.raises(AssertionError):
        check_rendered(changed, fixture)
