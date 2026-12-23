"""Offline production-call, independent-score and saved Run All evidence."""
import ast
import json
from pathlib import Path
import socket
from unittest.mock import patch

import nbformat
import numpy as np
import pytest
from nbclient import NotebookClient

from notebooks.phobert_independent_scores_view import (
    FIXTURES, offline_only, plot_scores, run_demo, select_rows, source_hashes,
)
from src.routers.phobert import PhoBERTRouter

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/phobert_independent_scores_offline.ipynb"


@pytest.fixture(autouse=True)
def deny_network():
    with offline_only():
        yield


def test_actual_production_calls_oracle_and_controls():
    original_predict, original_route = PhoBERTRouter.predict_proba, PhoBERTRouter.route
    with patch.object(PhoBERTRouter, "predict_proba", autospec=True, side_effect=original_predict) as predict, \
         patch.object(PhoBERTRouter, "route", autospec=True, side_effect=original_route) as route, \
         patch.object(PhoBERTRouter, "_load_local_checkpoint", side_effect=AssertionError("No checkpoint")):
        result = run_demo()
    assert predict.call_count == 2
    assert route.call_count == 1
    rows = result["rows"].set_index("id")
    assert list(rows.production_tier) == ["local", "Pro", "Flash"]
    assert list(rows.wrong_softmax_tier) == ["Pro", "Pro", "Pro"]
    assert list(rows.positive_control_tier) == list(rows.production_tier)
    assert rows.decision_changed.sum() == 2
    assert rows.loc["synthetic-all-high", "score_sum"] > 2.8
    assert rows.loc["synthetic-all-low", "score_sum"] < .15
    assert set(rows.review_status) == {"not_reviewed"}
    assert set(rows.source) == {"synthetic"}
    import math
    for key, logits in FIXTURES:
        for tier, logit in zip(("local", "Flash", "Pro"), logits):
            assert rows.loc[key, f"score_{tier}"] == pytest.approx(1 / (1 + math.exp(-logit)), abs=1e-15)
    assert result["metadata"]["positive_control_matches"] == "3/3"
    assert len(result["metadata"]["logits_fn_batches"]) == 4
    assert select_rows(result["rows"], id="absent").empty
    assert len(select_rows(result["rows"], id="synthetic-all-high")) == 1


def test_guard_restoration_and_figure():
    before = socket.socket.connect
    with pytest.raises(RuntimeError):
        with offline_only():
            with pytest.raises(AssertionError, match="Network forbidden"):
                socket.create_connection(("example.invalid", 443))
            raise RuntimeError("injected")
    assert socket.socket.connect is before
    fig = plot_scores(run_demo()["rows"])
    ax = fig.axes[0]
    assert ax.get_ylim()[0] == 0
    assert len(ax.patches) == 9
    assert len(ax.get_legend().texts) == 4
    import matplotlib.pyplot as plt
    plt.close(fig)


def test_clean_kernel_and_saved_outputs():
    before = source_hashes()
    saved = nbformat.read(NOTEBOOK, as_version=4)
    executed = NotebookClient(nbformat.read(NOTEBOOK, as_version=4), timeout=120,
                              kernel_name="python3",
                              resources={"metadata": {"path": str(ROOT)}}).execute()
    for nb in (saved, executed):
        code = [c for c in nb.cells if c.cell_type == "code"]
        assert len(code) == 3
        assert all(c.execution_count is not None for c in code)
        outputs = [o for c in code for o in c.outputs]
        assert not any(o.output_type == "error" for o in outputs)
        assert sum("image/png" in o.get("data", {}) for o in outputs) == 1
        text = json.dumps(outputs)
        for marker in ("not_reviewed", "synthetic-all-high", "score_sum", "wrong_softmax_tier",
                       "fixture_sha256", "source_sha256", "3/3", "2/3", "unknown"):
            assert marker in text
        metadata_outputs = [o for o in code[0].outputs
                            if "text/plain" in o.get("data", {})]
        assert len(metadata_outputs) == 1
        metadata = ast.literal_eval(metadata_outputs[0].data["text/plain"])
        assert metadata["source_sha256"] == before
    assert source_hashes() == before


def test_source_change_rejected():
    hashes = source_hashes()
    with patch("notebooks.phobert_independent_scores_view.source_hashes",
               side_effect=[hashes, {**hashes, "src/routers/phobert.py": "changed"}]):
        with pytest.raises(RuntimeError, match="Source changed"):
            run_demo()
