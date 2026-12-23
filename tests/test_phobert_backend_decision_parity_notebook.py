"""Synthetic tolerance parity must not be confused with decision parity."""
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd

from notebooks import phobert_backend_decision_parity_view as view
from src.routers.phobert import PhoBERTRouter

ROOT = Path(__file__).resolve().parents[1]


def test_locked_witnesses_and_denominators(monkeypatch):
    calls = []
    original = PhoBERTRouter.route

    def record(self, questions, threshold):
        calls.append((list(questions), threshold))
        return original(self, questions, threshold)

    monkeypatch.setattr(PhoBERTRouter, "route", record)
    result = view.run_demo()
    rows = result["decisions"].set_index("id")
    assert len(calls) == 2 and all(c[1] == .5 for c in calls)
    assert rows.numeric_parity.all()
    assert rows.loc["near-local", ["tier_A", "tier_B"]].tolist() == [0, 1]
    assert rows.loc["near-flash", ["tier_A", "tier_B"]].tolist() == [1, 2]
    assert not rows.query("stratum == 'near'").decision_parity.any()
    far = rows.query("stratum == 'far'")
    assert far.decision_parity.all() and (far.nearest_margin_A > .2).all()
    assert far.tier_A.tolist() == [0, 1, 2]
    assert (rows.max_abs_logit_delta <= view.LOGIT_ATOL).all()
    assert (rows.max_abs_probability_delta <= view.PROBABILITY_ATOL).all()
    m = result["metadata"]
    assert (m["decision_denominator"], m["probability_pair_denominator"]) == (5, 15)
    assert (m["numeric_parity_count"], m["decision_parity_count"]) == (5, 3)
    assert not m["model_inference_measured"] and not m["quantization_measured"]
    assert m["checkpoint_latency_ms"] is None and m["accuracy"] is None
    assert set(rows.review_status) == {"not_reviewed"}


def test_tables_margins_hash_and_reproducibility():
    a, b = view.run_demo(), view.run_demo()
    assert len(a["scores"]) == 30
    for key in ("scores", "decisions"):
        pd.testing.assert_frame_equal(a[key], b[key])
    assert a["metadata"] == b["metadata"]
    assert len(view.fixture_hash()) == 64
    assert view.SEED == 500
    scores = a["scores"]
    np.testing.assert_allclose(scores.signed_margin, scores.probability - .5)
    np.testing.assert_allclose(scores.abs_margin, scores.signed_margin.abs())
    assert len(view.select_rows(a["decisions"], "near-local")) == 1
    assert view.select_rows(a["decisions"], "absent").empty
    assert len(view.select_rows(a["decisions"])) == 5


def test_fresh_process_forbids_network_and_real_backends():
    script = '''
import sys
class RejectImports:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch', 'transformers', 'pyvi', 'onnxruntime'}:
            raise AssertionError(fullname)
def reject_network(event, args):
    if event in {'socket.connect', 'socket.getaddrinfo', 'socket.sendto'}:
        raise AssertionError(event)
sys.meta_path.insert(0, RejectImports())
sys.addaudithook(reject_network)
from notebooks.phobert_backend_decision_parity_view import run_demo
assert run_demo()['metadata']['decision_parity_count'] == 3
'''
    subprocess.run([sys.executable, "-B", "-c", script], check=True, cwd=ROOT)


def test_notebook_and_readme_contract():
    nb = json.loads((ROOT / "notebooks/phobert_backend_decision_parity_offline.ipynb").read_text())
    code = "\n".join("".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code")
    assert "run_demo()" in code and "select_rows" in code
    assert "sigmoid" not in code and "exp(" not in code
    readme = (ROOT / "examples/phobert_backend_decision_parity_README.md").read_text()
    # Match executable lines, not the earlier jupyter/nbconvert prerequisite.
    commands = readme.splitlines()
    pytest_command = (
        ".venv/bin/python -m pytest "
        "tests/test_phobert_backend_decision_parity_notebook.py"
    )
    nbconvert_command = (
        ".venv/bin/jupyter nbconvert --to notebook --execute --inplace "
        "notebooks/phobert_backend_decision_parity_offline.ipynb"
    )
    assert commands.index(pytest_command) < commands.index(nbconvert_command)
    assert "synthetic" in readme and "checkpoint" in readme
