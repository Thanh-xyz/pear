"""Locked synthetic temperature/threshold identities; no fitting or checkpoint."""
from __future__ import annotations

import hashlib
import json
import math

import numpy as np
import pandas as pd

from src.routers.phobert import PhoBERTRouter


TEMPERATURES = (0.5, 1.0, 2.0, 4.0)
TAUS = (0.2, 0.5, 0.7, 0.85)
REFERENCE_TEMPERATURE = 1.0
HEADS = ("local", "flash", "pro")
FIXTURES = (
    ("multiple_eligible", (1.0, 3.0, 4.0)),
    ("flash_first", (-2.0, 1.0, 3.0)),
    ("pro_only", (-3.0, -2.0, 2.0)),
    ("fallback_pro", (-2.0, -3.0, -4.0)),
    ("intentional_zero_boundary", (0.0, -1.0, -2.0)),
    ("temperature_route_shift", (0.8, 2.0, 3.0)),
)
WARNING = ("Synthetic contract check only: does not demonstrate improved calibration; "
           "no temperature fitting, threshold selection, val/test labels or model inference.")


def fixture_spec():
    return {"schema_version": 1, "temperatures": TEMPERATURES, "taus": TAUS,
            "reference_temperature": REFERENCE_TEMPERATURE, "fixtures": FIXTURES,
            "head_order": HEADS, "device": "cpu", "batch_size": 2,
            "word_segment": False, "synthetic": True,
            "threshold_modes": ("fixed", "equivalent"),
            "equivalent_tau": "sigmoid(reference_temperature / temperature * logit(tau))"}


def fixture_hash():
    encoded = json.dumps(fixture_spec(), sort_keys=True, separators=(",", ":"),
                         allow_nan=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def router_at(temperature):
    lookup = dict(FIXTURES)
    return PhoBERTRouter(
        temperature=temperature, device="cpu", word_segment=False, batch_size=2,
        logits_fn=lambda batch: np.asarray([lookup[name] for name in batch]),
    )


def run_equivalence():
    """Compare fixed tau and an analytically transported reference threshold.

    For T>0 and 0<tau<1, sigmoid(z/T)>=tau iff z>=T*logit(tau).
    Transporting tau from T_ref to T uses sigmoid(T_ref/T*logit(tau)).
    Only z=0, tau=0.5 is an intentional exact boundary in these fixtures.
    """
    questions = [name for name, _ in FIXTURES]
    reference = router_at(REFERENCE_TEMPERATURE)
    records = []
    for temperature in TEMPERATURES:
        router = router_at(temperature)
        probabilities = router.predict_proba(questions)
        for tau in TAUS:
            reference_routes = reference.route(questions, tau)
            log_odds = math.log(tau / (1.0 - tau))
            transported_tau = 1.0 / (1.0 + math.exp(
                -REFERENCE_TEMPERATURE / temperature * log_odds))
            for mode, applied_tau in (("fixed", tau), ("equivalent", transported_tau)):
                routes = router.route(questions, applied_tau)
                cutoff = temperature * math.log(applied_tau / (1.0 - applied_tau))
                for index, (name, logits) in enumerate(FIXTURES):
                    analytic = np.asarray(logits) >= cutoff
                    eligible = probabilities[index] >= applied_tau
                    analytic_route = next((i for i, ok in enumerate(analytic) if ok), 2)
                    records.append({
                        "fixture_id": name, "synthetic": True,
                        "temperature": temperature, "tau": tau,
                        "threshold_mode": mode, "applied_tau": applied_tau,
                        "logit_cutoff": cutoff,
                        **{f"p_{head}": float(probabilities[index, i])
                           for i, head in enumerate(HEADS)},
                        "eligible_count": int(eligible.sum()),
                        "route": routes[index], "analytic_route": analytic_route,
                        "analytic_eligibility_matches": bool(np.array_equal(eligible, analytic)),
                        "reference_route": reference_routes[index],
                        "matches_reference": routes[index] == reference_routes[index],
                    })
    return {"measurement_kind": "synthetic_temperature_threshold_equivalence",
            "model_inference_measured": False, "warning": WARNING,
            "config_sha256": fixture_hash(), "spec": fixture_spec(),
            "table": pd.DataFrame(records)}


def main():
    result = run_equivalence()
    print(json.dumps({key: value.to_dict(orient="records")
                      if isinstance(value, pd.DataFrame) else value
                      for key, value in result.items()}, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
