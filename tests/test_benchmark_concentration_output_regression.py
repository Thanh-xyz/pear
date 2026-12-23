"""AP650: reconcile actual fresh-kernel displays and pre-show artists offline.

The oracle deliberately does not call run_example/exhaustive_reference. Tiny
synthetic laws are enumerated independently; this is not coverage validation.
"""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
import hashlib
from itertools import product
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/benchmark_group_concentration_offline.ipynb"
MIME = "application/vnd.ap650+json"
SIZES = {"balanced": (4, 4, 4), "concentrated": (8, 2, 2),
         "more_ids_same_groups": (16, 2, 2)}

BOOTSTRAP = r'''
import socket, sys, importlib.abc
def _deny(*args, **kwargs):
    raise RuntimeError("AP650 offline boundary")
socket.create_connection = _deny
socket.socket.connect = _deny
socket.socket.connect_ex = _deny
class _NoClients(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if any(fullname == p or fullname.startswith(p + '.') for p in (
            'openai', 'anthropic', 'ollama', 'transformers', 'sentence_transformers',
            'httpx', 'requests', 'eval.benchmark_live', 'src.clients', 'src.models')):
            raise RuntimeError("AP650 model/network client forbidden: " + fullname)
sys.meta_path.insert(0, _NoClients())
import pandas as _pd
for _name in ('read_csv', 'read_json', 'read_parquet', 'read_pickle'):
    setattr(_pd, _name, _deny)
# Exercise guards without contacting any endpoint or importing a model client.
for _probe in (lambda: socket.create_connection(('192.0.2.1', 443)),
               lambda: __import__('openai'), lambda: _pd.read_csv('forbidden.csv')):
    try:
        _probe()
    except RuntimeError:
        pass
    else:
        raise AssertionError('offline guard missing')
import IPython.display as _display_module
_original_display = _display_module.display
def _emit(value):
    _original_display({'application/vnd.ap650+json': value}, raw=True)
def _capture_display(*objects, **kwargs):
    for obj in objects:
        if isinstance(obj, _pd.DataFrame):
            _emit({'kind': 'table', 'columns': obj.columns.tolist(),
                   'index': obj.index.tolist(), 'index_names': obj.index.names,
                   'data': obj.to_numpy().tolist()})
        elif isinstance(obj, dict):
            _emit({'kind': 'provenance', 'value': obj})
    return _original_display(*objects, **kwargs)
_display_module.display = _capture_display
import matplotlib.pyplot as _plt
from matplotlib.collections import LineCollection, PathCollection
_original_show = _plt.show
def _capture_show(*args, **kwargs):
    for number in _plt.get_fignums():
        figure = _plt.figure(number)
        _emit({'kind': 'figure', 'title': figure._suptitle.get_text(), 'axes': [
            {'xlabel': ax.get_xlabel(), 'ylabel': ax.get_ylabel(),
             'title': ax.get_title(), 'ylim': list(ax.get_ylim()),
             'yticklabels': [t.get_text() for t in ax.get_yticklabels()],
             'legend': [t.get_text() for t in ax.get_legend().get_texts()],
             'collections': [
                 {'kind': 'segments', 'data': [s.tolist() for s in c.get_segments()]}
                 if isinstance(c, LineCollection) else
                 {'kind': 'offsets', 'data': c.get_offsets().tolist()}
                 if isinstance(c, PathCollection) else {'kind': type(c).__name__}
                 for c in ax.collections],
             'lines': [{'x': list(line.get_xdata()), 'y': list(line.get_ydata()),
                        'label': line.get_label()} for line in ax.lines]}
            for ax in figure.axes]})
    return _original_show(*args, **kwargs)
_plt.show = _capture_show
'''


@pytest.fixture(scope="module")
def captured():
    original = NOTEBOOK.read_bytes()
    nb = nbformat.reads(original.decode(), as_version=4)
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    nb.cells.insert(0, nbformat.v4.new_code_cell(BOOTSTRAP))
    nb.cells.append(nbformat.v4.new_code_cell("""
_emit({'kind': 'fixture', 'seed': SEED, 'draws': N_BOOTSTRAP,
       'review_status': review_status, 'fixture_json': fixture_json})
"""))
    NotebookClient(nb, timeout=120, kernel_name="python3",
                   resources={"metadata": {"path": str(ROOT)}}).execute()
    assert NOTEBOOK.read_bytes() == original, "Run All must preserve notebook bytes"
    outputs = [o for c in nb.cells if c.cell_type == "code" for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    assert any("image/png" in o.get("data", {}) for o in outputs)
    return [o["data"][MIME] for o in outputs if MIME in o.get("data", {})]


def _table(entry):
    names = entry["index_names"]
    index = (pd.MultiIndex.from_tuples([tuple(i) for i in entry["index"]], names=names)
             if len(names) > 1 else pd.Index(entry["index"], name=names[0]))
    return pd.DataFrame(entry["data"], columns=entry["columns"], index=index)


def _oracle(sizes, factor):
    # Canonical group order: gain, loss, neutral (not the schedule's order).
    weights = (sizes[0], sizes[2], sizes[1])
    deltas = (1, -1, 0)
    choices = list(product(range(3), repeat=3))
    law = [Fraction(sum(weights[g] * deltas[g] for g in choice),
                    sum(weights[g] for g in choice)) * factor for choice in choices]
    counts = Counter(law)
    values = sorted(counts)
    probabilities = [counts[v] / 27 for v in values]
    cdf = np.cumsum(probabilities)
    exact = [float(values[np.searchsorted(cdf, q)]) for q in (.025, .975)]
    rng = np.random.default_rng(340)
    lookup = dict(zip(choices, law))
    mc = [float(lookup[tuple(rng.integers(0, 3, 3))]) for _ in range(4096)]
    return (np.array([float(v) for v in law]), np.array(values, dtype=float),
            probabilities, exact, np.quantile(mc, [.025, .975]))


def _reconcile(entries):
    assert [e["kind"] for e in entries] == [
        "provenance", "table", "table", "table", "figure", "fixture"]
    provenance, schedule_e, sizes_e, metrics_e, figure, fixture = entries
    assert (fixture["seed"], fixture["draws"], fixture["review_status"]) == (340, 4096, "not_reviewed")
    p = provenance["value"]
    assert p["seed"] == 340 and p["n_bootstrap"] == 4096
    assert p["review_status"] == "not_reviewed"
    assert p["fixture_sha256"] == hashlib.sha256(fixture["fixture_json"].encode()).hexdigest()
    for path, digest in p["source_sha256"].items():
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest
    schedule = _table(schedule_e)
    assert schedule.index.tolist() == ["gain", "neutral", "loss"]
    assert schedule.columns.tolist() == ["accuracy delta (fraction)", "cost delta (USD/ID)"]
    np.testing.assert_allclose(schedule.to_numpy(dtype=float), [[1, .125], [0, 0], [-1, -.125]])
    sizes, metrics = _table(sizes_e), _table(metrics_e)
    assert sizes.index.tolist() == list(SIZES)
    assert metrics.index.names == ["metric", "scenario"]
    assert metrics.index.tolist() == [(m, s) for s in SIZES for m in ("accuracy", "cost")]
    assert metrics.columns.tolist() == [
        "unit", "eligible IDs", "eligible groups", "point delta", "MC CI95 low", "MC CI95 high",
        "27-list linear low", "27-list linear high", "exact percentile low", "exact percentile high",
        "resampling mean", "resampling SD"]
    axes = figure["axes"]
    assert len(axes) == 4 and "no coverage guarantee" in figure["title"]
    for y, (scenario, group_sizes) in enumerate(SIZES.items()):
        size = sizes.loc[scenario]
        n = sum(group_sizes)
        assert size["n_ID"] == n and size["n_group"] == 3
        assert size[["gain IDs", "neutral IDs", "loss IDs"]].tolist() == list(group_sizes)
        assert size["largest share (IDs/n_ID)"] == pytest.approx(max(group_sizes) / n)
        assert size["HHI (dimensionless)"] == pytest.approx(sum((v / n)**2 for v in group_sizes))
        for col, (metric, factor, unit) in enumerate((
                ("accuracy", Fraction(1), "accuracy fraction"),
                ("cost", Fraction(1, 8), "USD per ID"))):
            law, support, probabilities, exact, mc = _oracle(group_sizes, factor)
            row = metrics.loc[(metric, scenario)]
            point = float(Fraction(group_sizes[0] - group_sizes[2], n) * factor)
            assert row["unit"] == unit
            assert row["eligible IDs"] == n and row["eligible groups"] == 3
            for fields, expected in [(["point delta"], [point]),
                    (["MC CI95 low", "MC CI95 high"], mc),
                    (["exact percentile low", "exact percentile high"], exact),
                    (["27-list linear low", "27-list linear high"], np.quantile(law, [.025, .975])),
                    (["resampling mean", "resampling SD"], [law.mean(), law.std(ddof=0)])]:
                np.testing.assert_allclose(row[fields].to_numpy(dtype=float), expected, atol=1e-14)
            if scenario == "balanced":
                assert row["27-list linear low"] != row["exact percentile low"]
            top, pmf = axes[col], axes[2 + col]
            assert unit in top["xlabel"] and unit in pmf["xlabel"]
            assert top["yticklabels"] == list(SIZES)
            assert top["ylabel"] == "Scenario (3 groups each)"
            assert top["legend"] == ["MC percentile CI95", "Observed ID-weighted delta", "Exact-law percentile endpoints"]
            assert "4096 draws, seed 340" in top["title"]
            assert len(top["collections"]) == 9
            segment, observed, endpoints = top["collections"][3*y:3*y+3]
            assert [segment["kind"], observed["kind"], endpoints["kind"]] == ["segments", "offsets", "offsets"]
            np.testing.assert_allclose(segment["data"], [[[mc[0], y], [mc[1], y]]])
            np.testing.assert_allclose(observed["data"], [[point, y]])
            np.testing.assert_allclose(endpoints["data"], [[exact[0], y], [exact[1], y]])
            assert pmf["ylabel"] == "Probability (count / 27 ordered draws)"
            assert pmf["ylim"][0] == 0 and pmf["legend"] == list(SIZES)
            assert len(pmf["lines"]) == 3 and "not MC histogram" in pmf["title"]
            line = pmf["lines"][y]
            assert line["label"] == scenario
            np.testing.assert_allclose(line["x"], support, atol=1e-14)
            np.testing.assert_allclose(line["y"], probabilities, atol=1e-14)
            assert sum(line["y"]) == pytest.approx(1)


def test_actual_clean_kernel_tables_and_artists(captured):
    _reconcile(captured)
    text = "\n".join(c.source for c in nbformat.read(NOTEBOOK, as_version=4).cells
                     if c.cell_type == "markdown").lower()
    for warning in ("synthetic only", "not a real benchmark", "no population coverage guarantee",
                    "not effective independent sample size", "not_reviewed", "held-out"):
        assert warning in text


@pytest.mark.parametrize("mutation", ["eligible_groups", "ci_column", "cost_scale", "artist_ci", "pmf_mass"])
def test_corrupt_display_or_artist_is_detected(captured, mutation):
    entries = deepcopy(captured)
    table = entries[3]
    if mutation == "eligible_groups":
        table["data"][0][table["columns"].index("eligible groups")] = 12
    elif mutation == "ci_column":
        # MC and exact endpoints happen to agree; substitute the distinct list CI.
        table["data"][0][table["columns"].index("MC CI95 low")] = table["data"][0][table["columns"].index("27-list linear low")]
    elif mutation == "cost_scale":
        table["data"][3][table["columns"].index("point delta")] *= 100
    elif mutation == "artist_ci":
        entries[4]["axes"][0]["collections"][0]["data"][0][0][0] += .1
    else:
        entries[4]["axes"][3]["lines"][0]["y"][0] *= 100
    with pytest.raises(AssertionError):
        _reconcile(entries)
