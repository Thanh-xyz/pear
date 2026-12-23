"""AP633: reconcile rendered HTML with a prediction/fixture oracle, offline."""
from collections import Counter
from copy import deepcopy
from html.parser import HTMLParser
import json
from pathlib import Path
import re

import nbformat
from nbclient import NotebookClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/calibration_crossfit_optimism_offline.ipynb"
EVALUATIONS = {"in_sample", "oof", "confirmation"}


class _Rows(HTMLParser):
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


def _tables(htmls):
    tables = {}
    for html in htmls:
        rows = _Rows(html).rows
        assert rows and all(len(row) == len(rows[0]) for row in rows)
        columns = tuple(rows[0][1:])
        assert columns not in tables
        tables[columns] = [dict(zip(columns, row[1:])) for row in rows[1:]]
    return tables


def _table(tables, column):
    matches = [rows for columns, rows in tables.items() if column in columns]
    assert len(matches) == 1
    return matches[0]


def _keyed(rows, key, expected):
    result = {r[key]: r for r in rows}
    assert len(result) == len(rows) and set(result) == set(expected)
    return result


def _number(text, expected):
    if expected is None:
        assert text in {"NaN", "null", "None"}  # Never a numeric zero.
    else:
        assert float(text) == pytest.approx(expected, abs=5.1e-7, rel=0)


def _oracle(result):
    """No call to project metrics or use of its precomputed summary/bins."""
    fixture = {r["id"]: r for r in result["manifest"]["fixture"]}
    assert len(fixture) == 192
    summaries, bins = {}, {}
    for name in EVALUATIONS:
        rows = [r for r in result["predictions"] if r["evaluation"] == name]
        split = "confirmation" if name == "confirmation" else "calibration"
        expected = {i for i, r in fixture.items() if r["split"] == split}
        assert Counter(r["id"] for r in rows) == Counter({i: 1 for i in expected})
        for row in rows:
            assert {k: row[k] for k in fixture[row["id"]]} == fixture[row["id"]]
            assert 0 <= row["prediction"] <= 1
        ece = 0.
        for index in range(8):
            selected = [r for r in rows if min(int(r["prediction"] * 8), 7) == index]
            mean = sum(r["prediction"] for r in selected) / len(selected) if selected else None
            positive = sum(r["label"] for r in selected) / len(selected) if selected else None
            gap = abs(mean - positive) if selected else None
            if selected:
                ece += len(selected) * gap / len(rows)
            bins[name, str(index)] = dict(lower=index / 8, upper=(index + 1) / 8,
                count=len(selected), mean_pred=mean, frac_pos=positive, abs_gap=gap)
        summaries[name] = dict(n_rows=len(rows), n_groups=len({r["group_id"] for r in rows}),
            n_bins=8, ece=ece,
            brier=sum((r["prediction"] - r["label"]) ** 2 for r in rows) / len(rows))
    return summaries, bins


def _check_html(htmls, result):
    tables = _tables(htmls)
    assert len(tables) == 7
    metrics, bins = _oracle(result)
    summary = _keyed(_table(tables, "n_bins"), "evaluation", EVALUATIONS)
    gaps = _keyed(_table(tables, "ece_minus_in_sample"), "evaluation", EVALUATIONS)
    for name in EVALUATIONS:
        for key, value in metrics[name].items():
            _number(summary[name][key], value)
        for metric in ("ece", "brier"):
            _number(gaps[name][metric], metrics[name][metric])
            _number(gaps[name][metric + "_minus_in_sample"],
                    metrics[name][metric] - metrics["in_sample"][metric])
    bin_rows = _table(tables, "bin_index")
    assert len(bin_rows) == 24
    assert Counter((r["evaluation"], r["bin_index"]) for r in bin_rows) == Counter({k: 1 for k in bins})
    for row in bin_rows:
        for key, value in bins[row["evaluation"], row["bin_index"]].items():
            _number(row[key], value)
    edges = _table(tables, "shared_bin_edge_probability_0_1")
    assert len(edges) == 9
    for i, row in enumerate(edges):
        _number(row["shared_bin_edge_probability_0_1"], i / 8)
    manifest = result["manifest"]
    fixture = manifest["fixture"]
    calibration = [r for r in fixture if r["split"] == "calibration"]
    confirmation = {r["group_id"] for r in fixture if r["split"] == "confirmation"}
    folds = _keyed(_table(tables, "fold"), "fold", map(str, range(4)))
    seen = Counter()
    for fold in manifest["folds"]:
        index = fold["fold"]
        train = [r for r in calibration if r["fold"] != index]
        evaluation = [r for r in calibration if r["fold"] == index]
        seen.update(r["id"] for r in evaluation)
        visible = folds[str(index)]
        for prefix, rows in (("fit", train), ("evaluation", evaluation)):
            ids = [r["id"] for r in rows]
            groups = sorted({r["group_id"] for r in rows})
            assert fold[prefix] == {"ids": ids, "groups": groups}
            assert visible[prefix + "_groups"] == ", ".join(groups)
            _number(visible[prefix + "_n_rows"], len(ids))
            _number(visible[prefix + "_n_groups"], len(groups))
        assert not set(fold["fit"]["groups"]) & confirmation
        assert not set(fold["fit"]["groups"]) & set(fold["evaluation"]["groups"])
        for key in ("group_overlap", "confirmation_fit_overlap"):
            _number(visible[key], 0)
        assert visible["fit_sha256"] == fold["fit_sha256"]
    assert seen == Counter({r["id"]: 1 for r in calibration})
    assert manifest["oof_counts"] == dict(seen)
    coverage, = _table(tables, "ids_with_exactly_one_oof")
    for key, value in dict(calibration_ids_denominator=72, ids_with_exactly_one_oof=72,
                           final_fit_n_groups=24, locked_confirmation_n_groups=40,
                           final_fit_confirmation_overlap=0).items():
        _number(coverage[key], value)
    assert not {r["group_id"] for r in calibration} & confirmation
    # pandas truncates this one hash in the unmodified notebook's HTML.
    visible_hash = coverage["final_fit_sha256"]
    assert visible_hash == manifest["final_fit_sha256"] or (
        visible_hash.endswith("...") and len(visible_hash) >= 20
        and manifest["final_fit_sha256"].startswith(visible_hash[:-3]))
    checks = _keyed(_table(tables, "check"), "check", (
        "folds", "final_state", "final_fit_sha256", "oof_counts", "confirmation_locked",
        "all_predictions_unchanged", "calibration_metrics_unchanged", "confirmation_brier_changed"))
    assert all(r["passed"] == "True" for r in checks.values())


GUARD = '''
import socket, sys, json
def _deny(*a, **kw):
    raise AssertionError('AP633 forbids network')
for _name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    if hasattr(socket.socket, _name):
        setattr(socket.socket, _name, _deny)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _deny)
sys.dont_write_bytecode = True
sys.path.insert(0, AP361_REPO_ROOT)
from copy import deepcopy
from examples import calibration_crossfit_optimism_offline as _harness
_original_run = _harness.run_control
_original_fit = _harness.fit_tier_calibrator
_runs, _fits = [], []
def _fit(scores, labels, method):
    _fits.append([list(scores), list(labels), method])
    return _original_fit(scores, labels, method=method)
_harness.fit_tier_calibrator = _fit
def _run(rows=None, **kw):
    if rows is None and FLIP_CONFIRMATION:
        rows = _harness.make_fixture()
        for row in rows:
            if row['split'] == 'confirmation':
                row['label'] = 1 - row['label']
    value = _original_run(rows=rows, **kw)
    _runs.append(deepcopy(value))
    return value
_harness.run_control = _run
'''


@pytest.fixture(scope="module")
def presentation(tmp_path_factory):
    original = NOTEBOOK.read_bytes()
    captures = []
    for flipped in (False, True):
        work = tmp_path_factory.mktemp("AP633-kernel")
        nb = nbformat.reads(original.decode(), as_version=4)
        for cell in nb.cells:
            if cell.cell_type == "code":
                cell.outputs, cell.execution_count = [], None
        nb.cells.insert(0, nbformat.v4.new_code_cell(
            f"AP361_REPO_ROOT = {str(ROOT)!r}\nFLIP_CONFIRMATION = {flipped!r}\n" + GUARD))
        nb.cells.append(nbformat.v4.new_code_cell(
            "print('AP633_CAPTURE=' + json.dumps({'runs': _runs, 'fits': _fits}, allow_nan=False))"))
        try:
            NotebookClient(nb, timeout=120, kernel_name="python3",
                           resources={"metadata": {"path": str(work)}}).execute()
        finally:
            assert NOTEBOOK.read_bytes() == original
        assert not list(work.iterdir())
        codes = [c for c in nb.cells if c.cell_type == "code"]
        assert all(c.execution_count is not None for c in codes)
        outputs = [o for c in codes for o in c.outputs]
        assert not any(o.output_type == "error" for o in outputs)
        htmls = [o.data["text/html"] for o in outputs if "text/html" in o.get("data", {})]
        text = "".join(o.get("text", "") for o in nb.cells[-1].outputs)
        capture = json.loads(text.split("AP633_CAPTURE=", 1)[1])
        assert len(capture["runs"]) == 2 and len(capture["fits"]) == 10
        for run_index, run in enumerate(capture["runs"]):
            calibration = [r for r in run["manifest"]["fixture"] if r["split"] == "calibration"]
            parts = [[r for r in calibration if r["fold"] != fold] for fold in range(4)] + [calibration]
            assert capture["fits"][run_index * 5:(run_index + 1) * 5] == [
                [[r["score"] for r in rows], [r["label"] for r in rows], "isotonic"] for rows in parts]
        captures.append((htmls, capture["runs"]))
    return captures


def test_rendered_tables_and_confirmation_label_control(presentation):
    for htmls, runs in presentation:
        _check_html(htmls, runs[0])
        for key in ("folds", "final_state", "final_fit_sha256", "oof_counts", "confirmation_locked"):
            assert runs[0]["manifest"][key] == runs[1]["manifest"][key]
        assert [r["prediction"] for r in runs[0]["predictions"]] == [r["prediction"] for r in runs[1]["predictions"]]
    before, after = (capture[1][0] for capture in presentation)
    for a, b in zip(before["manifest"]["fixture"], after["manifest"]["fixture"]):
        assert {k: v for k, v in a.items() if k != "label"} == {k: v for k, v in b.items() if k != "label"}
        assert b["label"] == (1 - a["label"] if a["split"] == "confirmation" else a["label"])
    assert before["manifest"]["final_state"] == after["manifest"]["final_state"]
    assert before["manifest"]["folds"] == after["manifest"]["folds"]
    assert [r["prediction"] for r in before["predictions"]] == [r["prediction"] for r in after["predictions"]]
    old, new = _oracle(before)[0], _oracle(after)[0]
    assert old["in_sample"] == new["in_sample"] and old["oof"] == new["oof"]
    assert old["confirmation"]["brier"] != new["confirmation"]["brier"]
    assert old["confirmation"]["ece"] != new["confirmation"]["ece"]


@pytest.mark.parametrize("corruption", ["metric", "coverage", "null"])
def test_visible_html_mutation_rejected(presentation, corruption):
    htmls, runs = presentation[0]
    altered = deepcopy(htmls)
    marker, old, new = {
        "metric": ("n_bins", "0.166667", "0.176667"),
        "coverage": ("ids_with_exactly_one_oof", "72", "71"),
        "null": ("bin_index", "NaN", "0.000000"),
    }[corruption]
    index, = [i for i, html in enumerate(altered)
              if marker in next(iter(_tables([html])))]
    altered[index], count = re.subn(r"(<td>\s*)" + re.escape(old) + r"(\s*</td>)",
                                  lambda m: m[1] + new + m[2], altered[index], count=1)
    assert count == 1
    with pytest.raises(AssertionError):
        _check_html(altered, runs[0])
