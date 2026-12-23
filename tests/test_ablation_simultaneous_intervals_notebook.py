"""AP585: validate displayed AP510 outputs, not merely notebook variable names."""
import copy
import hashlib
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import numpy as np
import pandas as pd
import pytest

from examples.ablation_simultaneous_intervals_offline import (
    SEED, VARIANTS, make_fixture, simultaneous_intervals,
)

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/ablation_simultaneous_intervals_offline.ipynb"
HELPER = ROOT / "examples/ablation_simultaneous_intervals_offline.py"

# These cells exist only in memory. The guard runs inside the fresh child kernel,
# before any notebook import; parent-side monkeypatches cannot protect that kernel.
PRELUDE = """
import socket
def _ap585_deny_network(*args, **kwargs):
    raise RuntimeError('AP585 network disabled in child kernel')
socket.socket.connect = _ap585_deny_network
socket.socket.connect_ex = _ap585_deny_network
socket.create_connection = _ap585_deny_network
for _probe in (lambda: socket.create_connection(('203.0.113.1', 443)),
               lambda: socket.socket().connect(('203.0.113.1', 443))):
    try:
        _probe()
    except RuntimeError as _exc:
        assert 'AP585 network disabled' in str(_exc)
    else:
        raise AssertionError('child kernel network guard failed')
import IPython.display as _display_module
import pandas as _pd
import matplotlib.pyplot as _plt
from matplotlib.collections import LineCollection as _LineCollection
_ap585_display = _display_module.display
_ap585_seen = {'metadata': [], 'tables': [], 'figures': []}
def _ap585_capture_display(*objects, **kwargs):
    for obj in objects:
        if isinstance(obj, dict):
            _ap585_seen['metadata'].append(obj.copy())
        elif isinstance(obj, _pd.DataFrame):
            _ap585_seen['tables'].append(obj.copy(deep=True).to_dict(orient='list'))
    return _ap585_display(*objects, **kwargs)
_display_module.display = _ap585_capture_display
_ap585_show = _plt.show
def _ap585_capture_show(*args, **kwargs):
    for number in _plt.get_fignums():
        figure = _plt.figure(number)
        assert len(figure.axes) == 1
        ax = figure.axes[0]
        _ap585_seen['figures'].append({
            'xlabel': ax.get_xlabel(), 'ylabel': ax.get_ylabel(),
            'title': ax.get_title(),
            'yticklabels': [t.get_text() for t in ax.get_yticklabels()],
            'yticks': ax.get_yticks().tolist(),
            'legend': [t.get_text() for t in ax.get_legend().get_texts()],
            'captions': [t.get_text() for t in figure.texts],
            'intervals': [{'label': c.get_label(),
                           'segments': [s.tolist() for s in c.get_segments()]}
                          for c in ax.collections if isinstance(c, _LineCollection)],
            'points': [{'x': list(line.get_xdata()), 'y': list(line.get_ydata())}
                       for line in ax.lines if line.get_marker() == 'o'],
        })
    return _ap585_show(*args, **kwargs)
_plt.show = _ap585_capture_show
"""

AUDIT = """
_ap585_seen['bootstrap'] = result['bootstrap'].to_dict(orient='list')
_ap585_seen['review_status'] = sorted(fixture.review_status.unique().tolist())
_ap585_seen['network_guard'] = (
    socket.socket.connect is _ap585_deny_network
    and socket.socket.connect_ex is _ap585_deny_network
    and socket.create_connection is _ap585_deny_network)
_ap585_display({'application/json': {'ap585': _ap585_seen}}, raw=True)
"""


@pytest.fixture(scope="module")
def executed_outputs():
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in (NOTEBOOK, HELPER)}
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    for cell in notebook.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    notebook.cells.insert(0, nbformat.v4.new_code_cell(PRELUDE))
    notebook.cells.append(nbformat.v4.new_code_cell(AUDIT))
    try:
        NotebookClient(notebook, timeout=120, kernel_name="python3",
                       resources={"metadata": {"path": str(ROOT)}}).execute()
    finally:
        assert before == {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in before}
    code = [c for c in notebook.cells if c.cell_type == "code"]
    assert all(c.execution_count is not None for c in code)
    outputs = [o for c in code for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    assert sum("image/png" in o.get("data", {}) for o in outputs) == 1
    payloads = [o["data"]["application/json"]["ap585"] for o in outputs
                if "ap585" in o.get("data", {}).get("application/json", {})]
    assert len(payloads) == 1
    markdown = "\n".join(c.source for c in notebook.cells if c.cell_type == "markdown")
    return payloads[0], markdown


def _assert_output_contract(payload):
    expected = simultaneous_intervals(make_fixture())
    meta = expected["metadata"]
    assert payload["network_guard"] is True
    assert payload["metadata"] == [meta]
    assert meta["family"] == sorted(VARIANTS)
    assert (meta["seed"], meta["alpha"], meta["n_groups"], meta["n_resamples"]) == (
        SEED, .05, 12, 4000)
    assert payload["review_status"] == ["not_reviewed"]
    assert len(payload["tables"]) == 1
    table = pd.DataFrame(payload["tables"][0])
    # Do not sort: this is a prespecified family, never a winner-ranked table.
    assert table.variant.tolist() == list(VARIANTS)
    pd.testing.assert_frame_equal(table, expected["table"], check_exact=False,
                                  rtol=1e-12, atol=1e-12)
    draws = pd.DataFrame(payload["bootstrap"])
    assert list(draws) == list(VARIANTS)
    assert draws.shape == (meta["n_resamples"], len(VARIANTS))
    pd.testing.assert_frame_equal(draws, expected["bootstrap"], check_exact=False,
                                  rtol=1e-12, atol=1e-12)
    delta = table.delta_accuracy.to_numpy()
    radius = np.quantile(np.abs(draws.to_numpy() - delta).max(axis=1),
                         1 - meta["alpha"], method=meta["quantile_method"])
    np.testing.assert_allclose(table.simultaneous_radius, radius, rtol=1e-12, atol=1e-12)
    np.testing.assert_allclose(table.simultaneous_low, delta - radius, atol=1e-12)
    np.testing.assert_allclose(table.simultaneous_high, delta + radius, atol=1e-12)
    pointwise = np.quantile(draws, [meta["alpha"] / 2, 1 - meta["alpha"] / 2],
                            axis=0, method=meta["quantile_method"])
    np.testing.assert_allclose(table[["pairwise_low", "pairwise_high"]].to_numpy().T,
                               pointwise, atol=1e-12)
    # No assertion that centered-max bands contain percentile intervals: not promised.
    assert len(payload["figures"]) == 1
    figure = payload["figures"][0]
    labels = ["Pairwise percentile CI", "Simultaneous centered-max band"]
    assert figure["legend"] == labels
    assert figure["yticklabels"] == list(VARIANTS)
    np.testing.assert_array_equal(figure["yticks"], np.arange(len(VARIANTS)))
    assert figure["xlabel"] == "Delta accuracy vs baseline (percentage points)"
    assert figure["ylabel"] == "Prespecified variant"
    assert figure["title"] == f"SYNTHETIC: all {len(VARIANTS)} contrasts; alpha={meta['alpha']}"
    assert figure["captions"] == [f"Row-weighted; {meta['n_rows']} rows / "
                                    f"{meta['n_groups']} groups; shared group draws; no winner"]
    assert len(figure["intervals"]) == len(figure["points"]) == 2
    for i, (low, high, offset) in enumerate((
        ("pairwise_low", "pairwise_high", -.1),
        ("simultaneous_low", "simultaneous_high", .1),
    )):
        interval = figure["intervals"][i]
        assert interval["label"] == labels[i]
        segments = np.asarray(interval["segments"])
        assert segments.shape == (len(VARIANTS), 2, 2)
        np.testing.assert_allclose(segments[:, :, 0], table[[low, high]] * 100, atol=1e-10)
        y = np.arange(len(VARIANTS)) + offset
        np.testing.assert_allclose(segments[:, :, 1], np.column_stack([y, y]), atol=1e-12)
        np.testing.assert_allclose(figure["points"][i]["x"], delta * 100, atol=1e-10)
        np.testing.assert_allclose(figure["points"][i]["y"], y, atol=1e-12)


def test_notebook_clean_kernel_displayed_tables_intervals_and_figure(executed_outputs):
    payload, markdown = executed_outputs
    _assert_output_contract(payload)
    for statement in ("SYNTHETIC", "Offline preparation only", "real evaluation stays open",
                      "not_reviewed", "approximate simultaneous band",
                      "No exact finite-sample coverage guarantee", "no winner",
                      "need not contain pairwise percentile intervals"):
        assert statement in markdown


@pytest.mark.parametrize("defect", ["missing_contrast", "ranked", "swapped_intervals",
                                    "radius", "metadata", "plot_label", "plot_units"])
def test_output_contract_rejects_semantic_regressions(executed_outputs, defect):
    payload = copy.deepcopy(executed_outputs[0])
    table = payload["tables"][0]
    if defect == "missing_contrast":
        for column in table:
            table[column].pop()
    elif defect == "ranked":
        for column in table:
            table[column].reverse()
    elif defect == "swapped_intervals":
        for side in ("low", "high"):
            a, b = f"pairwise_{side}", f"simultaneous_{side}"
            table[a], table[b] = table[b], table[a]
    elif defect == "radius":
        table["simultaneous_radius"][0] += .01
    elif defect == "metadata":
        payload["metadata"][0]["n_resamples"] -= 1
    elif defect == "plot_label":
        payload["figures"][0]["legend"].reverse()
    else:
        payload["figures"][0]["intervals"][0]["segments"][0][0][0] /= 100
    with pytest.raises(AssertionError):
        _assert_output_contract(payload)
