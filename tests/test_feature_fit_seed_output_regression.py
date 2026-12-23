"""AP638: clean-kernel HTML/artist regression against ID-level predictions.

Only synthetic fit-seed sensitivity is tested, never population uncertainty.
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
NOTEBOOK = ROOT / "notebooks/85_feature_fit_seed_stability_offline.ipynb"
SEEDS = (11, 23, 37, 53, 71)
CONFIGS = ("embedding_only", "embedding_manual", "embedding_manual_source")


def _digest(value):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False,
                     allow_nan=False, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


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


def _records(html):
    rows = _Rows(html).rows
    assert rows and all(len(r) == len(rows[0]) for r in rows)
    return [dict(zip(rows[0][1:], row[1:])) for row in rows[1:]]


def _oracle(detail):
    """Do not use the helper's metrics, deltas or summary as an oracle."""
    fixture = detail["fixture"]
    members = {s: [{k: r[k] for k in ("id", "group_id", "question")} for r in fixture[s]]
               for s in ("train", "eval")}
    assert detail["membership"] == members
    assert len(members["train"]) == 24 and len(members["eval"]) == 12
    for key in ("id", "group_id", "question"):
        assert not {r[key] for r in members["train"]} & {r[key] for r in members["eval"]}
    gold = {r["id"]: r["gold"] for r in fixture["eval"]}
    assert len(gold) == 12
    expected_keys = {(s, c) for s in SEEDS for c in CONFIGS}
    predictions = detail["predictions"]
    assert len(predictions) == 180
    assert {(r["seed"], r["config"]) for r in predictions} == expected_keys
    accuracy = {}
    for seed, config in expected_keys:
        rows = [r for r in predictions if (r["seed"], r["config"]) == (seed, config)]
        assert len(rows) == 12 and {r["id"] for r in rows} == set(gold)
        accuracy[seed, config] = sum(r["prediction"] == gold[r["id"]] for r in rows) / 12
    delta = {(s, c): accuracy[s, c] - accuracy[s, CONFIGS[0]]
             for s in SEEDS for c in CONFIGS[1:]}
    return members, accuracy, delta


def _close(actual, expected):
    # pandas HTML defaults to six decimal places.
    assert float(actual) == pytest.approx(expected, abs=5.1e-7, rel=0)


def _check_html(htmls, detail):
    assert len(htmls) == 9
    members, accuracy, delta = _oracle(detail)
    metadata = dict(r for r in _Rows(htmls[0]).rows[1:])
    assert metadata == dict(fixture_sha256=_digest(detail["fixture"]),
        membership_sha256=_digest(members), fit_seeds=str(list(SEEDS)), configs="3",
        source_variant_diagnostic_only="True", cost_usd="None", usage="None",
        review_status="not_reviewed")
    membership, fits, metrics, deltas, summary, ds, selected, selected_delta = map(_records, htmls[1:])
    assert membership == [dict(split=s, rows=str(len(rows)),
        distinct_groups=str(len({r["group_id"] for r in rows})),
        split_membership_sha256=_digest(rows)) for s, rows in members.items()]
    keys = [(int(r["seed"]), r["config"]) for r in fits]
    assert len(keys) == len(set(keys)) == 15 and set(keys) == set(accuracy)
    full = {(r["seed"], r["config"]): r for r in detail["fit_manifest"]}
    assert set(full) == set(accuracy)
    for row, key in zip(fits, keys):
        record = full[key]
        inputs = record["fit_inputs"]
        assert row["head"] == record["head"] == "RandomForestClassifier"
        assert row["fit_calls"] == "1" and record["fit_calls"] == 1
        assert row["train_rows"] == "24"
        assert inputs["train_ids"] == [r["id"] for r in members["train"]]
        assert inputs["y"] == [r["gold"] for r in detail["fixture"]["train"]]
        assert len(inputs["X"]) == 24
        assert int(row["feature_columns"]) == len(inputs["feature_names"])
        assert row["membership_sha256"] == record["membership_sha256"] == _digest(members)
        assert row["fit_input_sha256"] == record["fit_input_sha256"] == _digest(inputs)
        assert row["eval_features_sha256"] == record["eval_features_sha256"]
        params = json.loads(row["parameters"])
        assert params == record["parameters"] and params["random_state"] == key[0]
        assert {k: params[k] for k in ("n_estimators", "max_depth", "max_features", "bootstrap", "n_jobs")} == {
            "n_estimators": 13, "max_depth": 3, "max_features": "sqrt", "bootstrap": True, "n_jobs": 1}
    for config in CONFIGS:
        cells = [r for r in fits if r["config"] == config]
        for field in ("fit_input_sha256", "eval_features_sha256"):
            assert len({r[field] for r in cells}) == 1
    for rows, expected, field in ((metrics, accuracy, "accuracy"), (deltas, delta, "delta_accuracy")):
        keys = [(int(r["seed"]), r["config"]) for r in rows]
        assert len(keys) == len(set(keys)) == len(expected) and set(keys) == set(expected)
        for r, key in zip(rows, keys):
            _close(r[field], expected[key])
            if field == "delta_accuracy":
                assert r["baseline"] == CONFIGS[0]
    for rows, expected, configs in ((summary, accuracy, CONFIGS), (ds, delta, CONFIGS[1:])):
        assert [r["config"] for r in rows] == list(configs)
        for r in rows:
            values = [expected[s, r["config"]] for s in SEEDS]
            for field, value in (("mean", sum(values) / 5), ("min", min(values)), ("max", max(values))):
                _close(r[field], value)
            if expected is delta:
                signs = [1 if v > 0 else -1 for v in values if v]
                counts = {"positive": sum(v > 0 for v in values), "zero": values.count(0),
                          "negative": sum(v < 0 for v in values),
                          "sign_changes_nonzero_sorted_seed": sum(a != b for a, b in zip(signs, signs[1:]))}
                assert all(int(r[k]) == v for k, v in counts.items())
    for rows, expected, field in ((selected, accuracy, "accuracy"),
                                  (selected_delta, delta, "delta_accuracy")):
        assert len(rows) == 1
        row = rows[0]
        assert row["seed"] == "11" and row["config"] == CONFIGS[-1]
        _close(row[field], expected[11, CONFIGS[-1]])
        if field == "delta_accuracy":
            assert row["baseline"] == CONFIGS[0]


def _check_artists(figures, detail):
    _, accuracy, delta = _oracle(detail)
    assert len(figures) == 1 and len(figures[0]["axes"]) == 2
    assert figures[0]["title"] == "SYNTHETIC fit-seed sensitivity — source variant diagnostic only; no population CI"
    for i, ax in enumerate(figures[0]["axes"]):
        assert ax["ticks"] == list(range(5))
        assert ax["ticklabels"] == list(map(str, SEEDS))
        assert ax["xlabel"] == "Locked classifier fit seed (categorical; same membership)"
        assert ax["collections"] == 0  # no CI bands/errorbars
        configs = CONFIGS if i == 0 else CONFIGS[1:]
        assert ax["legend"] == list(configs)
        assert len(ax["lines"]) == 3
        for line, config in zip(ax["lines"], configs):
            assert line["label"] == config and line["x"] == list(range(5))
            expected = accuracy if i == 0 else delta
            assert line["y"] == pytest.approx([100 * expected[s, config] for s in SEEDS], abs=1e-10)
        if i == 0:
            assert ax["ylabel"] == "Accuracy (% of fixed eval rows)" and ax["ylim"] == [0, 100]
            assert ax["title"] == "Fixed fixture: accuracy (n=12 eval rows/cell)"
        else:
            assert ax["ylabel"] == "Paired accuracy delta (percentage points)"
            assert ax["title"] == "Same-seed delta vs embedding_only"
            assert ax["lines"][-1]["y"] == [0, 0]


GUARD = r'''
import sys, socket, json
from pathlib import Path
_repo = Path.cwd().resolve()
def _deny(*a, **kw):
    raise AssertionError('AP638 forbids network/artifact writes')
for _name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    if hasattr(socket.socket, _name): setattr(socket.socket, _name, _deny)
for _name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, _name, _deny)
sys.dont_write_bytecode = True
def _audit(event, args):
    if event == 'open' and isinstance(args[0], (str, bytes)):
        path, mode, flags = args
        if (isinstance(mode, str) and any(x in mode for x in 'wax+')) or (flags and flags & (1|2|64|512|1024)):
            assert not Path(path).resolve().is_relative_to(_repo), 'AP638 forbids repository writes'
sys.addaudithook(_audit)
from examples import feature_fit_seed_stability_offline as _h
_h.write_artifacts = _deny
_run = _h.run_example
_details = []
def _record(*a, **kw):
    assert not a and not kw
    value = _run()
    _details.append(json.loads(json.dumps({k: value[k] for k in
        ('fixture', 'membership', 'predictions', 'fit_manifest')})))
    return value
_h.run_example = _record
import matplotlib.pyplot as _plt
_figures = []
_show = _plt.show
def _capture(*a, **kw):
    for number in _plt.get_fignums():
        f = _plt.figure(number)
        _figures.append({'title': f._suptitle.get_text(), 'axes': [
            {'title': ax.get_title(), 'xlabel': ax.get_xlabel(), 'ylabel': ax.get_ylabel(),
             'ticks': list(ax.get_xticks()), 'ticklabels': [t.get_text() for t in ax.get_xticklabels()],
             'ylim': list(ax.get_ylim()), 'collections': len(ax.collections),
             'legend': [t.get_text() for t in ax.get_legend().get_texts()],
             'lines': [{'label': l.get_label(), 'x': list(l.get_xdata()), 'y': list(l.get_ydata())}
                       for l in ax.lines]} for ax in f.axes]})
    return _show(*a, **kw)
_plt.show = _capture
'''


@pytest.fixture(scope="module")
def presentation(tmp_path_factory):
    original = NOTEBOOK.read_bytes()
    nb = nbformat.reads(original.decode(), as_version=4)
    for c in nb.cells:
        if c.cell_type == "code":
            c.outputs, c.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell(
        "assert len(_details) == 1\nprint('AP638_CAPTURE=' + json.dumps({'detail': _details[0], 'figures': _figures}, default=float))"))
    # In-memory copy only: kernel resources use a temporary IPython directory.
    scratch = tmp_path_factory.mktemp("AP638")
    try:
        NotebookClient(nb, timeout=120, kernel_name="python3", resources={
            "metadata": {"path": str(ROOT)}}, ipython_hist_file=str(scratch / "history.sqlite")).execute()
    finally:
        assert NOTEBOOK.read_bytes() == original
    codes = [c for c in nb.cells if c.cell_type == "code"]
    assert [c.execution_count for c in codes] == list(range(1, len(codes) + 1))
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    assert sum("image/png" in o.get("data", {}) for o in outputs) == 1
    htmls = [o.data["text/html"] for o in outputs if "text/html" in o.get("data", {})]
    text = "".join(o.get("text", "") for o in nb.cells[-1].outputs)
    capture = json.loads(text.split("AP638_CAPTURE=", 1)[1])
    return htmls, capture["figures"], capture["detail"]


def test_clean_kernel_html_from_id_predictions(presentation):
    htmls, _, detail = presentation
    _check_html(htmls, detail)


def test_accuracy_percent_and_same_seed_delta_artists(presentation):
    _, figures, detail = presentation
    _check_artists(figures, detail)


@pytest.mark.parametrize("mutation", ["seed", "membership", "percent"])
def test_visible_html_mutations_rejected(presentation, mutation):
    htmls, _, detail = presentation
    htmls = list(htmls)
    if mutation == "seed":
        htmls[3], count = re.subn(r"<td>11</td>", "<td>23</td>", htmls[3], count=1)
    elif mutation == "membership":
        old = _digest(detail["membership"])
        count = htmls[2].count(old)
        htmls[2] = htmls[2].replace(old, "0" * 64, 1)
    else:
        htmls[3], count = re.subn(r"<td>(0\.\d+)</td>",
            lambda m: f"<td>{float(m[1]) * 100:.6f}</td>", htmls[3], count=1)
    assert count
    with pytest.raises(AssertionError):
        _check_html(htmls, detail)


@pytest.mark.parametrize("mutation", ["seed_alignment", "percent", "delta_points", "numeric_seed_axis"])
def test_artist_mutations_rejected(presentation, mutation):
    _, figures, detail = presentation
    figures = deepcopy(figures)
    left, right = figures[0]["axes"]
    if mutation == "seed_alignment":
        values = left["lines"][0]["y"]
        j = next(i for i, v in enumerate(values) if v != values[0])
        values[0], values[j] = values[j], values[0]
    elif mutation == "percent":
        left["lines"][0]["y"] = [v / 100 for v in left["lines"][0]["y"]]
    elif mutation == "delta_points":
        line = next(l for l in right["lines"][:2] if any(l["y"]))
        line["y"] = [v / 100 for v in line["y"]]
    else:
        left["ticks"] = list(SEEDS)
    with pytest.raises(AssertionError):
        _check_artists(figures, detail)
