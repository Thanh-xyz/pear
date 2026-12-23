"""AP328: real L2 fits on a locked, information-preserving negative control."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import warnings

import numpy as np
import pandas as pd
import scipy
import sklearn
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression


SEED = 328
COPIES = 4
BASE_C = 0.01
SOLVER_TOL = 1e-12
MAX_ITER = 10000
# Locked absolute tolerances, not selected by evaluation accuracy.
PROB_ATOL = 2e-6
COEF_ATOL = 2e-5
MIN_FIXED_PROB_CHANGE = 1e-3


def digest(value):
    payload = json.dumps(value, sort_keys=True, ensure_ascii=False,
                         allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def make_fixture():
    """Independent draws; no source dataset, encoder, network or routing labels."""
    rng = np.random.default_rng(SEED)
    frames = []
    for split, n in (("train", 120), ("evaluation", 80)):
        X = rng.normal(size=(n, 3))
        latent = X @ np.array([1.4, -0.9, 0.6]) + rng.normal(size=n)
        frames.append(pd.DataFrame({
            "id": [f"{split}-{i:03d}" for i in range(n)],
            "group_id": [f"{split}-group-{i // 2:03d}" for i in range(n)],
            "question": [f"Synthetic {split} content {i:03d}" for i in range(n)],
            "x0": X[:, 0], "x1": X[:, 1], "x2": X[:, 2],
            "target": np.where(latent > 0, "positive", "negative"),
        }))
    return tuple(frames)


def run_experiment(train=None, evaluation=None):
    """Fit uses only train targets. Evaluation targets are never even accessed."""
    if train is None and evaluation is None:
        train, evaluation = make_fixture()
    elif train is None or evaluation is None:
        raise ValueError("Supply both train and evaluation")
    train, evaluation = train.copy(deep=True), evaluation.copy(deep=True)
    identity_cols = ["id", "group_id", "question"]
    for col in identity_cols:
        if set(train[col]) & set(evaluation[col]):
            raise ValueError(f"Train/evaluation overlap: {col}")
    columns = ["x0", "x1", "x2"]
    X = train[columns].to_numpy(dtype=float, copy=True)
    Z = evaluation[columns].to_numpy(dtype=float, copy=True)
    y = train.target.to_numpy(copy=True)
    if not np.isfinite(X).all() or not np.isfinite(Z).all():
        raise ValueError("Nonfinite features")
    fixture = {"train": train[identity_cols + columns + ["target"]].to_dict("records"),
               "evaluation": evaluation[identity_cols + columns].to_dict("records")}
    configurations = (("baseline", 1, BASE_C),
                      ("duplicated_fixed_C", COPIES, BASE_C),
                      ("duplicated_adjusted_C", COPIES, BASE_C / COPIES))
    fits, rows = {}, []
    for name, copies, c_value in configurations:
        fit_X, eval_X = np.tile(X, (1, copies)), np.tile(Z, (1, copies))
        head = LogisticRegression(C=c_value, penalty="l2", solver="lbfgs",
                                  fit_intercept=False, tol=SOLVER_TOL,
                                  max_iter=MAX_ITER, random_state=SEED)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", ConvergenceWarning)
            head.fit(fit_X.copy(), y.copy())
        convergence_warnings = [str(w.message) for w in caught
                                if issubclass(w.category, ConvergenceWarning)]
        # Concatenated identical blocks: original-coordinate coefficient = sum.
        effective = head.coef_.reshape(1, copies, X.shape[1]).sum(axis=1)
        probabilities = head.predict_proba(eval_X)[:, 1]
        fit_inputs = {"X": fit_X.tolist(), "y": y.tolist(),
                      "ids": train.id.tolist()}
        fits[name] = {"parameters": head.get_params(), "copies": copies,
                      "coef": head.coef_.tolist(), "effective_coef": effective.tolist(),
                      "probabilities": probabilities.tolist(),
                      "classes": head.classes_.tolist(),
                      "fit_inputs": fit_inputs, "fit_sha256": digest(fit_inputs),
                      "n_iter": head.n_iter_.tolist(),
                      "convergence_warnings": convergence_warnings}
        rows.append({"variant": name, "n_train": len(X), "n_eval": len(Z),
                     "n_features": fit_X.shape[1], "C": c_value,
                     "effective_coef_norm": float(np.linalg.norm(effective)),
                     "raw_coef_norm": float(np.linalg.norm(head.coef_)),
                     "converged": not convergence_warnings and
                     int(head.n_iter_.max()) < MAX_ITER})
    baseline = fits["baseline"]
    for row in rows:
        fit = fits[row["variant"]]
        row["max_probability_delta"] = float(np.max(np.abs(
            np.array(fit["probabilities"]) - baseline["probabilities"])))
        row["effective_coef_max_delta"] = float(np.max(np.abs(
            np.array(fit["effective_coef"]) - baseline["effective_coef"])))
        row["effective_norm_delta"] = abs(row["effective_coef_norm"] - rows[0]["effective_coef_norm"])
    checks = {
        "all_converged": all(row["converged"] for row in rows),
        "fixed_C_changes_probabilities": rows[1]["max_probability_delta"] > MIN_FIXED_PROB_CHANGE,
        "fixed_C_changes_effective_norm": rows[1]["effective_norm_delta"] > COEF_ATOL,
        "adjusted_C_recovers_probabilities": rows[2]["max_probability_delta"] <= PROB_ATOL,
        "adjusted_C_recovers_effective_coef": rows[2]["effective_coef_max_delta"] <= COEF_ATOL,
        "adjusted_C_recovers_effective_norm": rows[2]["effective_norm_delta"] <= COEF_ATOL,
    }
    return {"task_id": "AP328", "fixture_version": "ap328-synthetic-v1",
            "fixture": fixture, "fixture_sha256": digest(fixture),
            "provenance": "Locally generated NumPy default_rng; no external data",
            "seed": SEED, "criteria": {"prob_atol": PROB_ATOL,
            "coef_atol": COEF_ATOL, "min_fixed_prob_change": MIN_FIXED_PROB_CHANGE},
            "versions": {"numpy": np.__version__, "pandas": pd.__version__,
                         "sklearn": sklearn.__version__, "scipy": scipy.__version__},
            "metrics": pd.DataFrame(rows).to_dict("records"), "fits": fits,
            "checks": checks, "passed": all(checks.values()),
            "evaluation_labels_used": False, "C_selection": "locked analytic BASE_C / COPIES"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run_experiment()
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "result.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8")
    pd.DataFrame(result["metrics"]).to_csv(args.output / "metrics.csv", index=False)
    print(json.dumps({"passed": result["passed"], "checks": result["checks"],
                      "fixture_sha256": result["fixture_sha256"],
                      "metrics": result["metrics"]}, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
