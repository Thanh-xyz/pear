"""AP469 synthetic factorial teaching harness; no production audit rules."""
from hashlib import sha256
import json

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score

from eval.feature_ablation import run_embedding_feature_ablation

SEED = 469


def classifier_factory():
    """Identical locked head and hyperparameters for all four cells."""
    return LogisticRegression(C=1.0, solver="lbfgs", max_iter=2000,
                              random_state=SEED)


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                             separators=(",", ":")).encode()).hexdigest()


def make_fixture(scenario):
    if scenario not in {"redundant_signal", "embedding_sufficient"}:
        raise ValueError("Unknown synthetic scenario")
    frames, embeddings = [], {}
    for split, n in (("train", 120), ("eval", 80)):
        records = []
        for i in range(n):
            label = i % 2
            # Fixed-width letters ensure identities do not leak count features.
            token = chr(97 + i // 26) + chr(97 + i % 26)
            identity = f"{split}-{token}"
            phrase = "chứng minh" if label else "bài tập dễ"
            question = f"{split:5s} {token}: {phrase}"
            records.append(dict(id=identity, group_id=f"group-{identity}",
                                question=question, source=f"synthetic-{label}",
                                target=str(label), review_status="not_reviewed"))
            embeddings[identity] = np.array([
                2.0 * label - 1.0 if scenario == "embedding_sufficient" else 0.0
            ])
        frames.append(pd.DataFrame(records))
    return *frames, embeddings


def interaction_contrasts(metrics):
    """Accuracy scale [0,1]; differences are absolute accuracy, not causal."""
    m00, m10, m01, m11 = (float(metrics[k]) for k in ("M00", "M10", "M01", "M11"))
    return dict(manual_without_source=m10-m00, manual_with_source=m11-m01,
                source_without_manual=m01-m00, source_with_manual=m11-m10,
                interaction=m11-m10-m01+m00,
                naive_sum_of_gains=(m10-m00)+(m01-m00), joint_gain=m11-m00)


def run_scenario(scenario, train=None, evaluation=None, embeddings=None):
    if train is None:
        train, evaluation, embeddings = make_fixture(scenario)
    # Canonical ID order makes fitted results invariant to caller row permutations.
    train = train.sort_values("id").reset_index(drop=True)
    evaluation = evaluation.sort_values("id").reset_index(drop=True)

    def evaluate(head, x, frame):
        return {"accuracy": float(accuracy_score(frame.target, head.predict(x)))}

    base = run_embedding_feature_ablation(
        train, evaluation, embeddings, target_col="target", evaluator=evaluate,
        head=classifier_factory(), seed=SEED)
    variants = base.variants
    full = variants["embedding_manual_source"]
    # Production API lacks E+S. Slice its validated, train-fitted blocks only;
    # do not duplicate extraction, normalization, vocabulary or leakage rules.
    indices = [i for i, name in enumerate(full.feature_names)
               if name.startswith(("embedding_", "source:"))]
    x_train, x_eval = full.train_features[:, indices], full.eval_features[:, indices]
    source_head = clone(classifier_factory()).fit(x_train, train.target)
    mapping = {"M00": "embedding_only", "M10": "embedding_manual",
               "M11": "embedding_manual_source"}
    matrices = {key: (variants[name].train_features, variants[name].eval_features,
                      variants[name].head) for key, name in mapping.items()}
    matrices["M01"] = x_train, x_eval, source_head
    membership = {split: digest(sorted(frame.id.tolist()))
                  for split, frame in (("train", train), ("eval", evaluation))}
    embedding_hash = digest({key: np.asarray(embeddings[key]).tolist()
                             for key in sorted(train.id.tolist()+evaluation.id.tolist())})
    fixture_hash = digest({"train": train.to_dict("records"),
                           "eval": evaluation.to_dict("records"),
                           "embeddings": embedding_hash})
    rows, predictions, heads = [], {}, {}
    for key in ("M00", "M10", "M01", "M11"):
        xt, xe, head = matrices[key]
        predictions[key] = dict(zip(evaluation.id, head.predict(xe).tolist()))
        heads[key] = head.get_params()
        rows.append(dict(scenario=scenario, cell=key, manual=int(key[1]),
                         source=int(key[2]), accuracy=evaluate(head, xe, evaluation)["accuracy"],
                         n_features=xt.shape[1], n_embedding=1,
                         n_manual=xt.shape[1]-1-(len(base.source_vocabulary) if key[2]=="1" else 0),
                         n_source=len(base.source_vocabulary) if key[2]=="1" else 0,
                         n_train=len(train), n_eval=len(evaluation), seed=SEED,
                         train_membership_sha256=membership["train"],
                         eval_membership_sha256=membership["eval"],
                         embedding_sha256=embedding_hash))
    table = pd.DataFrame(rows)
    return dict(metrics=table, contrasts=interaction_contrasts(table.set_index("cell").accuracy),
                predictions=predictions, heads=heads, membership=membership,
                embedding_sha256=embedding_hash, fixture_sha256=fixture_hash)


def run_experiment():
    return {name: run_scenario(name) for name in
            ("redundant_signal", "embedding_sufficient")}
