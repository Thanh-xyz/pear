"""Offline notebook regression: execute shared evaluator, never model/network."""
from pathlib import Path
import json
import socket

import nbformat
import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/50_cache_tradeoff_offline.ipynb"


@pytest.fixture(scope="module")
def executed():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    namespace = {"__name__": "__main__"}
    # A hard failure if notebook execution unexpectedly attempts a connection.
    with pytest.MonkeyPatch.context() as patch:
        def denied(*args, **kwargs):
            raise AssertionError("Notebook must stay offline")
        patch.setattr(socket.socket, "connect", denied)
        patch.setattr(socket, "create_connection", denied)
        for cell in nb.cells:
            if cell.cell_type == "code":
                exec(compile(cell.source, str(NOTEBOOK), "exec"), namespace)
    return namespace


def test_shared_evaluator_sweep_and_denominators(executed):
    ns = executed
    df = ns["sweep"]
    assert len(df) == 20
    assert set(df.require_same_numbers) == {True, False}
    assert set(df.total_queries) == {200}
    assert set(df.cache_size) == {100}
    assert set(df.n_paraphrase) == set(df.n_adversarial) == {100}
    assert (df.evaluated_hits == df.correct_entry_hits + df.wrong_entry_hits + df.false_hits).all()
    assert (df.correct_hit_precision_denominator == df.evaluated_hits).all()
    np.testing.assert_allclose(df.correct_hit_precision, df.correct_entry_hits / df.evaluated_hits.replace(0, np.nan), equal_nan=True)
    assert (df.total_queries == df.evaluated_hits + df.misses).all()
    assert df.loc[df.require_same_numbers, "false_hits"].eq(0).all()
    assert df.loc[~df.require_same_numbers, "false_hits"].gt(0).all()


def test_controlled_wrong_entry_is_not_correct(executed):
    df = executed["collision"].set_index("require_same_numbers")
    row = df.loc[False]
    assert row.correct_entry_hits == 1 and row.wrong_entry_hits == 1
    assert row.fn == 1 and row.false_hits == 0
    assert row.precision == 1.0
    assert row.correct_hit_precision == 0.5
    assert row.correct_hit_precision_denominator == 2
    assert df.loc[True, "wrong_entry_hits"] == 0
    assert df.loc[True, "misses"] == 1


def test_exports_hashes_latency_and_reproducibility(executed):
    ns = executed
    import hashlib
    from dataclasses import asdict
    pairs = ns["generate_synthetic_pairs"](n_pairs=100, dim=64, seed=42)
    canonical = [{k: v.tolist() if isinstance(v, np.ndarray) else v for k, v in asdict(p).items()} for p in pairs]
    digest = hashlib.sha256(json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    assert digest == ns["pair_sha256"]
    manifest = json.loads((ns["RUN_DIR"] / "manifest.json").read_text())
    assert ns["metadata"]["review_status"] == "not_reviewed"
    assert ns["metadata"]["production_threshold"] is None
    for relative, expected in manifest["files"].items():
        path = ns["RUN_DIR"] / relative
        assert path.resolve().is_relative_to(ns["ARTIFACT_ROOT"].resolve())
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected
    exported = pd.read_csv(ns["outputs"]["csv"])
    pd.testing.assert_frame_equal(exported, ns["sweep"], check_dtype=False)
    for prefix, count in (("hit", "evaluated_hits"), ("miss", "misses")):
        for _, row in exported.iterrows():
            p50, p95 = row[f"{prefix}_latency_ms_p50"], row[f"{prefix}_latency_ms_p95"]
            if row[count] == 0:
                assert pd.isna(p50) and pd.isna(p95)
            else:
                assert 0 <= p50 <= p95


def test_notebook_scope_and_shared_functions():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    source = "\n".join(c.source for c in nb.cells)
    assert "from eval.cache_eval import" in source
    assert "save_cache_eval_outputs(rows" in source
    assert "new_report_run(" in source
    assert "not_reviewed" in source
    assert "không chọn threshold production" in source
    assert "100 paraphrase Flash thật" in source
    assert "def evaluate_cache_thresholds" not in source
