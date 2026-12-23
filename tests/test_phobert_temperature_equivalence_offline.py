"""Analytic regression with locked fixtures, not a calibration experiment."""
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

from examples.phobert_temperature_equivalence_offline import (
    FIXTURES, TAUS, TEMPERATURES, fixture_hash, fixture_spec, router_at, run_equivalence,
)


@pytest.mark.parametrize("temperature", TEMPERATURES)
@pytest.mark.parametrize("tau", TAUS)
def test_independent_sigmoid_and_analytic_eligibility(temperature, tau):
    logits = np.asarray([row for _, row in FIXTURES])
    router = router_at(temperature)
    names = [name for name, _ in FIXTURES]
    probabilities = router.predict_proba(names)
    expected = np.array([[1 / (1 + math.exp(-z / temperature)) for z in row]
                         for row in logits])
    np.testing.assert_allclose(probabilities, expected, rtol=1e-14, atol=1e-15)
    cutoff = temperature * math.log(tau / (1 - tau))
    # Only the explicit zero fixture at tau=.5 may lie on the cutoff.
    distances = np.abs(logits - cutoff)
    assert np.all((distances > 1e-4) | ((logits == 0) & (tau == 0.5)))
    eligible = logits >= cutoff
    np.testing.assert_array_equal(probabilities >= tau, eligible)
    assert router.route(names, tau) == [next((i for i, ok in enumerate(row) if ok), 2)
                                       for row in eligible]
    assert probabilities[0].sum() > 1  # not normalized class probabilities


@pytest.mark.parametrize("temperature", TEMPERATURES)
def test_half_threshold_sign_cheapest_and_fallback(temperature):
    router = router_at(temperature)
    names = [name for name, _ in FIXTURES]
    assert router.route(names, 0.5) == [0, 1, 2, 2, 0, 0]
    probabilities = router.predict_proba(names)
    assert (probabilities[0] >= 0.5).all()
    assert probabilities[0].argmax() == 2  # cheapest is not highest score
    assert (probabilities[3] < 0.5).all()  # fallback, not eligible Pro
    assert probabilities[4, 0] == 0.5  # intentional inclusive boundary


def test_transported_threshold_recovers_reference_and_fixed_tau_can_change_route():
    table = run_equivalence()["table"]
    assert table.analytic_eligibility_matches.all()
    assert (table.route == table.analytic_route).all()
    assert table[table.threshold_mode == "equivalent"].matches_reference.all()
    selected = table[(table.fixture_id == "temperature_route_shift")
                     & (table.tau == 0.7) & (table.threshold_mode == "fixed")]
    assert selected.set_index("temperature").route.to_dict() == {0.5: 0, 1.0: 1, 2.0: 1, 4.0: 2}
    # Also check the reverse transport: current (T,tau) mapped to reference T=1.
    for temperature in TEMPERATURES:
        for tau in TAUS:
            reference_tau = 1 / (1 + math.exp(-temperature * math.log(tau / (1 - tau))))
            names = [name for name, _ in FIXTURES]
            assert router_at(temperature).route(names, tau) == router_at(1).route(names, reference_tau)


def test_table_and_canonical_config_are_reproducible():
    first, second = run_equivalence(), run_equivalence()
    pd.testing.assert_frame_equal(first["table"], second["table"])
    assert len(first["table"]) == 192
    assert first["table"].synthetic.all()
    assert not first["model_inference_measured"]
    assert "does not demonstrate improved calibration" in first["warning"]
    payload = json.dumps(fixture_spec(), sort_keys=True, separators=(",", ":"), allow_nan=False)
    assert first["config_sha256"] == fixture_hash() == hashlib.sha256(payload.encode()).hexdigest()
    assert {"temperature", "tau", "p_local", "p_flash", "p_pro", "route"} <= set(first["table"])


def test_fresh_process_blocks_optional_loads_and_network():
    script = """
import sys
class RejectOptional:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch', 'transformers', 'onnxruntime', 'pyvi'}:
            raise AssertionError(fullname)
def reject_network(event, args):
    if event in {'socket.connect', 'socket.getaddrinfo'}:
        raise AssertionError(event)
sys.meta_path.insert(0, RejectOptional())
sys.addaudithook(reject_network)
from examples.phobert_temperature_equivalence_offline import run_equivalence
result = run_equivalence()
assert len(result['table']) == 192
assert result['table'].analytic_eligibility_matches.all()
assert not ({'torch', 'transformers', 'onnxruntime', 'pyvi'} & set(sys.modules))
"""
    subprocess.run([sys.executable, "-B", "-c", script], check=True,
                   cwd=Path(__file__).resolve().parents[1])
