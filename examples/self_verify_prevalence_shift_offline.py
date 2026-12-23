"""AP327: prior-shift transport of synthetic local self-verification rates.

Run: .venv/bin/python -m examples.self_verify_prevalence_shift_offline
No network, fitted policy, or oracle-driven routing.
"""
from __future__ import annotations

import json
import math

import pandas as pd

from examples.self_verify_confusion_offline import digest, execute, score


def finite_fixture(n_correct=10, n_incorrect=10):
    """Independent finite construction, not sampling from transported metrics.

    Every block of five correct answers has four positive verdicts; every
    block of five incorrect answers has one. Oracle stays outside the tapes.
    Multiples of five avoid rounding the conditional rates.
    """
    cases, oracle = [], {}
    for correct, count in ((True, n_correct), (False, n_incorrect)):
        if type(count) is not int or count < 0 or count % 5:
            raise ValueError("Class counts must be nonnegative integer multiples of five")
        for rank in range(count):
            identity = f"{'correct' if correct else 'incorrect'}-{rank}"
            yes = rank % 5 != 0 if correct else rank % 5 == 0
            tape = [dict(tier="local", kind="generate", response="42" if correct else "11", meta={}),
                    dict(tier="local", kind="verify", response="CÓ" if yes else "KHÔNG", meta={})]
            if not yes:
                tape += [dict(tier="flash", kind="generate", response="opaque fallback", meta={}),
                         dict(tier="flash", kind="verify", response="CÓ", meta={})]
            cases.append(dict(id=identity, prompt=f"[AP327 synthetic {identity}]", tape=tape))
            oracle[identity] = {"local": correct, "flash": None}
    return dict(version="AP327-v1", cases=cases, oracle=oracle)


def _ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def _metrics(tp, fn, fp, tn):
    total = tp + fn + fp + tn
    accepted = tp + fp
    return dict(total=total, accepted=accepted, escalated=fn + tn,
                accepted_correct=tp, accepted_wrong=fp,
                acceptance_rate=_ratio(accepted, total),
                accepted_precision=_ratio(tp, accepted),
                accepted_error_rate=_ratio(fp, accepted),
                wrong_return_rate=_ratio(fp, total),
                escalation_rate=_ratio(fn + tn, total),
                sensitivity=_ratio(tp, tp + fn),
                false_accept_rate=_ratio(fp, fp + tn))


def count_local(rows, oracle):
    """Post-hoc confusion counts only for known, binary local events.

    This controlled analysis deliberately fails closed on unknown correctness
    or unparseable verdicts; it must not silently reclassify either as wrong/no.
    """
    if not rows:
        return _metrics(0, 0, 0, 0)
    events = pd.DataFrame(score(rows, oracle)["verification_events"])
    local = events[events.tier == "local"]
    if len(local) != len(rows) or not local.correctness.isin(["correct", "incorrect"]).all() or not local.verdict.isin(["yes", "no"]).all():
        raise ValueError("Transport requires one known binary local event per case")
    cells = {(c, v): int(((local.correctness == c) & (local.verdict == v)).sum())
             for c in ("correct", "incorrect") for v in ("yes", "no")}
    return _metrics(cells["correct", "yes"], cells["correct", "no"],
                    cells["incorrect", "yes"], cells["incorrect", "no"])


def transport(prevalence, sensitivity, false_accept_rate, population_size=100):
    """Expected counts under prior shift, not a finite empirical population.

    P(accept)=p*s+(1-p)*f; precision=p*s/P(accept).
    Wrong-return risk is (1-p)*f per incoming case, NOT 1-precision.
    """
    for name, value in (("prevalence", prevalence), ("sensitivity", sensitivity),
                        ("false_accept_rate", false_accept_rate)):
        if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError(f"{name} must be a finite probability; undefined is not zero")
    if type(population_size) is not int or population_size < 0:
        raise ValueError("population_size must be a nonnegative integer")
    correct = population_size * prevalence
    wrong = population_size * (1 - prevalence)
    return _metrics(correct * sensitivity, correct * (1 - sensitivity),
                    wrong * false_accept_rate, wrong * (1 - false_accept_rate))


def run_example():
    fixture = finite_fixture()
    rows = execute(fixture["cases"])
    baseline = count_local(rows, fixture["oracle"])
    scenarios = []
    for n_correct in (20, 50, 80):
        population = finite_fixture(n_correct, 100 - n_correct)
        observed = execute(population["cases"])
        scenarios.append(dict(prevalence=n_correct / 100,
                              reweighted=transport(n_correct / 100, baseline["sensitivity"], baseline["false_accept_rate"]),
                              finite=count_local(observed, population["oracle"]),
                              fixture_sha256=digest(population), execution_sha256=digest(observed)))
    return dict(version="AP327-v1", fixture_sha256=digest(fixture),
                execution_sha256=digest(rows), oracle_sha256=digest(fixture["oracle"]),
                baseline=baseline, scenarios=scenarios, usage=None, cost_usd=None,
                limitation="Synthetic prior shift only; no evidence conditional rates are stable on real data. "
                           "Local acceptance risk only; escalated final-answer correctness is unknown.")


if __name__ == "__main__":
    print(json.dumps(run_example(), ensure_ascii=False, indent=2, allow_nan=False))
