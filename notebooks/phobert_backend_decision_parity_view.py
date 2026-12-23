"""AP500: locked synthetic backend outputs, production scores and routing only."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import socket
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.routers.phobert import PhoBERTRouter

SEED = 500  # descriptive only: deterministic fixture, no random sampling
THRESHOLD = 0.5  # fixture-only; never changes a fitted/production threshold
LOGIT_ATOL = 3e-6
PROBABILITY_ATOL = 1e-6
RTOL = 0.0
TIERS = ("local", "Flash", "Pro")
# Locked before comparison: (ID, stratum, backend A logits, backend B logits).
FIXTURES = (
    ("near-local", "near", (1e-6, 2., 3.), (-1e-6, 2., 3.)),
    ("near-flash", "near", (-2., 1e-6, 3.), (-2., -1e-6, 3.)),
    ("far-local", "far", (2., 1., 3.), (2.000002, 1., 3.)),
    ("far-flash", "far", (-2., 2., 3.), (-2., 1.999998, 3.)),
    ("far-fallback", "far", (-3., -2., -1.), (-3., -2., -0.999998)),
)


def fixture_hash():
    spec = dict(fixtures=FIXTURES, seed=SEED, threshold=THRESHOLD,
                logit_atol=LOGIT_ATOL, probability_atol=PROBABILITY_ATOL,
                rtol=RTOL, temperature=1., word_segment=False, batch_size=2)
    return hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()


@contextmanager
def offline_only():
    """Fail closed on checkpoint loading and network, even outside pytest."""
    def forbidden(*args, **kwargs):
        raise AssertionError("AP500 forbids network and real backend loading")
    with patch.object(socket.socket, "connect", forbidden), \
         patch.object(socket.socket, "connect_ex", forbidden), \
         patch.object(socket.socket, "sendto", forbidden), \
         patch.object(socket, "create_connection", forbidden), \
         patch.object(socket, "getaddrinfo", forbidden), \
         patch.object(PhoBERTRouter, "_load_local_checkpoint", forbidden), \
         patch.object(PhoBERTRouter, "_load_pytorch_logits_fn", forbidden), \
         patch.object(PhoBERTRouter, "_load_onnx_logits_fn", forbidden):
        yield


def run_demo():
    ids = [row[0] for row in FIXTURES]
    outputs, logits = {}, {}
    with offline_only():
        for backend, column in (("A", 2), ("B", 3)):
            lookup = {row[0]: row[column] for row in FIXTURES}

            def logits_fn(batch, lookup=lookup):
                return np.asarray([lookup[key] for key in batch], dtype=float)

            # backend names are fixture labels, NOT actual ONNX/int8 executions.
            router = PhoBERTRouter(logits_fn=logits_fn, word_segment=False,
                                   device="cpu", batch_size=2, temperature=1.)
            outputs[backend] = (router.predict_proba(ids), router.route(ids, THRESHOLD))
            logits[backend] = logits_fn(ids)
    rows, scores = [], []
    for i, (key, stratum, _, _) in enumerate(FIXTURES):
        pa, ta = outputs["A"]
        pb, tb = outputs["B"]
        dz = float(np.abs(logits["A"][i] - logits["B"][i]).max())
        dp = float(np.abs(pa[i] - pb[i]).max())
        rows.append(dict(id=key, stratum=stratum, review_status="not_reviewed",
                         max_abs_logit_delta=dz, max_abs_probability_delta=dp,
                         numeric_parity=dz <= LOGIT_ATOL and dp <= PROBABILITY_ATOL,
                         tier_A=ta[i], tier_B=tb[i], decision_parity=ta[i] == tb[i],
                         nearest_margin_A=float(np.abs(pa[i] - THRESHOLD).min()),
                         nearest_margin_B=float(np.abs(pb[i] - THRESHOLD).min())))
        for backend, (probabilities, tiers) in outputs.items():
            for j, tier in enumerate(TIERS):
                scores.append(dict(id=key, stratum=stratum, backend=backend,
                                   score_tier=tier, logit=float(logits[backend][i, j]),
                                   probability=float(probabilities[i, j]),
                                   signed_margin=float(probabilities[i, j] - THRESHOLD),
                                   abs_margin=float(abs(probabilities[i, j] - THRESHOLD)),
                                   routed_tier=tiers[i]))
    decisions = pd.DataFrame(rows)
    root = Path(__file__).resolve().parents[1]
    metadata = dict(seed=SEED, fixture_sha256=fixture_hash(), threshold=THRESHOLD,
                    logit_atol=LOGIT_ATOL, probability_atol=PROBABILITY_ATOL,
                    rtol=RTOL, decision_denominator=len(ids),
                    probability_pair_denominator=len(ids) * 3,
                    numeric_parity_count=int(decisions.numeric_parity.sum()),
                    decision_parity_count=int(decisions.decision_parity.sum()),
                    model_inference_measured=False, checkpoint_latency_ms=None,
                    accuracy=None, quantization_measured=False,
                    source_sha256={p: hashlib.sha256((root / p).read_bytes()).hexdigest()
                                   for p in ("src/routers/phobert.py", "src/routers/base.py")})
    return dict(decisions=decisions, scores=pd.DataFrame(scores), metadata=metadata)


def select_rows(table, fixture_id=None):
    """Optional ID filter never upgrades synthetic review status."""
    return table.copy() if fixture_id is None else table.loc[table.id == fixture_id].copy()
