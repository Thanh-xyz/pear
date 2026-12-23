"""AP600: reconcile rendered notebook values, not markers or PNG bytes.

The oracle is deliberately fixed independently of the demo's fixtures/threshold.
HTML uses six decimal places: comparisons allow half a displayed last digit.
"""
from copy import deepcopy
from html.parser import HTMLParser
import math
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import numpy as np
import pandas as pd
import pytest

from notebooks.phobert_independent_scores_view import offline_only, plot_scores

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/phobert_independent_scores_offline.ipynb"
TIERS = ("local", "Flash", "Pro")
LOGITS = {
    "synthetic-all-high": (3., 3., 3.),
    "synthetic-all-low": (-3., -3., -3.),
    "synthetic-flash-high": (-3., 3., 3.),
}
EXPECTED_TIERS = dict(zip(LOGITS, ("local", "Pro", "Flash")))
DISPLAY_ATOL = 5.01e-7


class _TableParser(HTMLParser):
    """Read actual table cells without optional pandas HTML dependencies."""

    def __init__(self):
        super().__init__()
        self.rows = []
        self.cell = None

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
        elif tag == "tr":
            self.rows.append(self.row)


def _html_outputs(nb):
    return [o for c in nb.cells if c.cell_type == "code"
            for o in c.outputs if "text/html" in o.get("data", {})]


def _displayed_rows(nb):
    outputs = _html_outputs(nb)
    assert len(outputs) == 1, "Expected exactly one displayed full fixture table"
    parser = _TableParser()
    parser.feed(outputs[0].data["text/html"])
    header, *body = parser.rows
    assert len(body) == 3
    assert all(len(row) == len(header) for row in body), "Truncated table"
    frame = pd.DataFrame([row[1:] for row in body], columns=header[1:])
    assert frame.id.is_unique
    assert list(frame.id) == list(LOGITS)
    return frame.set_index("id")


def _assert_displayed_values(nb):
    rows = _displayed_rows(nb)
    for key, logits in LOGITS.items():
        row = rows.loc[key]
        oracle = [1 / (1 + math.exp(-z)) for z in logits]
        exps = [math.exp(z - max(logits)) for z in logits]
        for tier, z, score, exp in zip(TIERS, logits, oracle, exps):
            assert float(row[f"logit_{tier}"]) == z
            assert float(row[f"score_{tier}"]) == pytest.approx(score, abs=DISPLAY_ATOL, rel=0)
            assert float(row[f"wrong_softmax_{tier}"]) == pytest.approx(
                exp / sum(exps), abs=DISPLAY_ATOL, rel=0)
        assert float(row.score_sum) == pytest.approx(sum(oracle), abs=DISPLAY_ATOL, rel=0)
        assert row.production_tier == EXPECTED_TIERS[key]
        assert row.positive_control_tier == EXPECTED_TIERS[key]
        assert row.wrong_softmax_tier == "Pro"
        assert row.decision_changed == str(EXPECTED_TIERS[key] != "Pro")
        assert row.source == "synthetic"
        assert row.review_status == "not_reviewed"
    assert sum(rows.decision_changed == "True") == 2  # denominator: three IDs
    assert float(rows.loc["synthetic-all-high", "score_sum"]) > 2.8
    assert float(rows.loc["synthetic-all-low", "score_sum"]) < .15
    assert not np.any(np.isclose(rows.score_sum.astype(float), 1.))
    return rows


@pytest.fixture(scope="module")
def notebooks():
    saved = nbformat.read(NOTEBOOK, as_version=4)
    fresh = deepcopy(saved)
    # Install guards INSIDE the new kernel before any notebook code executes.
    guard = nbformat.v4.new_code_cell("""
import socket
from unittest.mock import patch
from src.routers.phobert import PhoBERTRouter
def _ap600_forbidden(*args, **kwargs):
    raise AssertionError('AP600 forbids network and real checkpoints')
for _name in ('connect', 'connect_ex', 'sendto'):
    patch.object(socket.socket, _name, _ap600_forbidden).start()
for _name in ('create_connection', 'getaddrinfo'):
    patch.object(socket, _name, _ap600_forbidden).start()
for _name in ('_load_local_checkpoint', '_load_pytorch_logits_fn', '_load_onnx_logits_fn'):
    patch.object(PhoBERTRouter, _name, _ap600_forbidden).start()
# Prove both guards fail closed, without allowing any actual connection/load.
for _probe in (lambda: socket.create_connection(('example.invalid', 443)),
               lambda: PhoBERTRouter()._load_local_checkpoint()):
    try:
        _probe()
    except AssertionError:
        pass
    else:
        raise AssertionError('AP600 guard failed')
""")
    capture = nbformat.v4.new_code_cell("""
from IPython.display import display
_ax = fig.axes[0]
display({'application/json': {'ap600_figure': {
    'heights': [[float(p.get_height()) for p in c] for c in _ax.containers],
    'labels': [c.get_label() for c in _ax.containers],
    'legend': [t.get_text() for t in _ax.get_legend().texts],
    'ticks': [t.get_text() for t in _ax.get_xticklabels()],
    'threshold': [float(v) for v in _ax.lines[0].get_ydata()],
    'bar_count': len(_ax.patches),
}}}, raw=True)
""")
    # Use a structured MIME payload, not a repr/PNG or kernel-side helper table.
    fresh.cells.insert(0, guard)
    fresh.cells.append(capture)
    NotebookClient(fresh, timeout=120, kernel_name="python3",
                   resources={"metadata": {"path": str(ROOT)}}).execute()
    for nb in (saved, fresh):
        for cell in nb.cells:
            if cell.cell_type == "code":
                assert cell.execution_count is not None
                assert not any(o.output_type == "error" for o in cell.outputs)
    return saved, fresh


@pytest.mark.parametrize("version", (0, 1), ids=("saved", "clean-kernel"))
def test_actual_displayed_table_values(notebooks, version):
    _assert_displayed_values(notebooks[version])


@pytest.mark.parametrize("version", (0, 1), ids=("saved", "clean-kernel"))
def test_figure_object_heights_and_labels_match_displayed_table(notebooks, version):
    rows = _assert_displayed_values(notebooks[version])
    import matplotlib.pyplot as plt
    with offline_only():
        fig = plot_scores(rows.reset_index().assign(**{
            f"score_{tier}": rows[f"score_{tier}"].astype(float).to_numpy() for tier in TIERS
        }))
    try:
        ax = fig.axes[0]
        assert len(ax.patches) == 9
        assert ax.get_ylim()[0] == 0
        assert ax.get_xlabel() and "unitless" in ax.get_ylabel()
        assert [t.get_text() for t in ax.get_xticklabels()] == list(rows.index)
        assert [t.get_text() for t in ax.get_legend().texts] == [
            *TIERS, "illustrative threshold = 0.8"]
        for container, tier in zip(ax.containers, TIERS):
            assert container.get_label() == tier
            np.testing.assert_allclose([p.get_height() for p in container],
                                       rows[f"score_{tier}"].astype(float), rtol=0, atol=0)
    finally:
        plt.close(fig)


def test_actual_kernel_figure_matches_its_displayed_table(notebooks):
    fresh = notebooks[1]
    rows = _assert_displayed_values(fresh)
    payloads = [o.data["application/json"]["ap600_figure"]
                for c in fresh.cells if c.cell_type == "code" for o in c.outputs
                if "application/json" in o.get("data", {})]
    assert len(payloads) == 1
    figure = payloads[0]
    assert figure["bar_count"] == 9
    assert figure["labels"] == list(TIERS)
    assert figure["legend"] == [*TIERS, "illustrative threshold = 0.8"]
    assert figure["ticks"] == list(rows.index)
    assert figure["threshold"] == [.8, .8]
    assert np.shape(figure["heights"]) == (3, 3)
    np.testing.assert_allclose(figure["heights"],
                               rows[[f"score_{t}" for t in TIERS]].astype(float).to_numpy().T,
                               rtol=0, atol=DISPLAY_ATOL)


@pytest.mark.parametrize("version", (0, 1), ids=("saved", "clean-kernel"))
@pytest.mark.parametrize("mutation", ("score", "swapped-tier"))
def test_copied_output_corruption_is_detected(notebooks, version, mutation):
    copied = deepcopy(notebooks[version])
    output = _html_outputs(copied)[0]
    html = output.data["text/html"]
    if mutation == "score":
        changed = html.replace("<td>0.952574</td>", "<td>0.852574</td>", 1)
    else:
        # Preserve the overall tier counts while assigning two IDs the wrong tier.
        changed = html.replace("<td>local</td>", "<td>AP600_SWAP</td>", 1)
        changed = changed.replace("<td>Flash</td>", "<td>local</td>", 1)
        changed = changed.replace("<td>AP600_SWAP</td>", "<td>Flash</td>", 1)
    assert changed != html
    output.data["text/html"] = changed
    with pytest.raises(AssertionError):
        _assert_displayed_values(copied)
