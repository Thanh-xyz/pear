"""Acceptance checks for the runnable offline example, not checkpoint parity."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import Mock, call

import numpy as np
import pytest

from examples.phobert_preprocessing_offline import (
    FIXTURES, FORMULAS, fake_segmenter, fixture_sha256, run_example,
)
from src.routers.phobert import segment_vietnamese_for_phobert


@pytest.mark.parametrize("formula", FORMULAS)
def test_example_formulas_only_send_prose_to_segmenter(formula):
    spy = Mock(side_effect=fake_segmenter)
    text = f"Học sinh tính {formula} bằng bao nhiêu"
    assert segment_vietnamese_for_phobert(text, segmenter=spy) == fake_segmenter(text)
    assert spy.call_args_list == [call("Học sinh tính"), call("bằng bao nhiêu")]


def test_example_decimals_and_escaped_dollar_only_send_prose():
    spy = Mock(side_effect=fake_segmenter)
    text = FIXTURES[-1][1]
    assert segment_vietnamese_for_phobert(text, segmenter=spy) == fake_segmenter(text)
    assert spy.call_args_list == [call("Học sinh tính"), call("và"), call("bằng tiền")]


def test_example_parity_order_independent_heads_and_canonical_hash():
    result = run_example()
    assert [len(batch) for batch in result["batch_inputs"]] == [2, 2, 2, 1]
    rows = result["rows"]
    assert [row["id"] for row in rows] == [row[0] for row in FIXTURES]
    assert [text for batch in result["batch_inputs"] for text in batch] == [
        row["segmented"] for row in rows
    ]
    scores = np.asarray([row["probabilities"] for row in rows])
    logits = np.asarray([row["logits"] for row in rows])
    np.testing.assert_allclose(scores, 1 / (1 + np.exp(-logits)), rtol=1e-15)
    np.testing.assert_array_equal(scores, [row["single_probabilities"] for row in rows])
    assert not np.any(np.isclose(scores.sum(axis=1), 1))
    assert result["single_batch_parity"] is True
    assert result["max_length"] == 256 and result["device"] == "cpu"
    assert result["tokenization_exercised"] is False
    assert result["checkpoint_cpu_latency_ms"] is None
    canonical = json.dumps(FIXTURES, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    assert fixture_sha256() == hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    assert fixture_sha256() == "f540b939858a85334ac4808bf504e5ef8aa43a94c87954e89bfaa73000527111"
    assert run_example() == result


def test_fresh_import_and_cli_are_offline_and_import_has_no_execution():
    script = r'''
import contextlib
import importlib
import io
import json
import runpy
import sys

class RejectOptionalImports:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch', 'transformers', 'pyvi', 'onnxruntime', 'huggingface_hub'}:
            raise AssertionError(fullname)

def reject_network(event, args):
    if event in {'socket.connect', 'socket.connect_ex', 'socket.getaddrinfo', 'socket.sendto', 'socket.bind'}:
        raise AssertionError(event)

sys.meta_path.insert(0, RejectOptionalImports())
sys.addaudithook(reject_network)
from src.routers.phobert import PhoBERTRouter
original = PhoBERTRouter.__init__
def reject_execution(*args, **kwargs):
    raise AssertionError('import constructed a router')
PhoBERTRouter.__init__ = reject_execution
output = io.StringIO()
with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
    module = importlib.import_module('examples.phobert_preprocessing_offline')
assert output.getvalue() == ''
PhoBERTRouter.__init__ = original
expected = module.run_example()
del sys.modules[module.__name__]
with contextlib.redirect_stdout(output):
    runpy.run_module('examples.phobert_preprocessing_offline', run_name='__main__')
assert json.loads(output.getvalue()) == expected
'''
    subprocess.run([sys.executable, "-B", "-c", script],
                   cwd=Path(__file__).resolve().parents[1], check=True, timeout=30)
