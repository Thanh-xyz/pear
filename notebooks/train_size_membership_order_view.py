"""AP717: observe actual ablation fit callbacks; never train a classifier."""
import hashlib
import json

import pandas as pd

from eval.ablation import run_train_size_ablation

FRACTIONS = (0.1, 0.25, 0.5, 1.0)
SEEDS = (7, 42)


def typed(value):
    """JSON-safe, type-preserving identity for this integer/string fixture."""
    if type(value) not in (int, str):
        raise TypeError("fixture identity must be a Python int or str")
    return [type(value).__name__, value]


def membership(values):
    return sorted({json.dumps(typed(value)) for value in values})


def digest(values):
    return hashlib.sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()


def fixture():
    groups = [value for i in range(10) for value in (i, str(i))]
    records = [dict(id=f"t{i}-{j}", group_id=group, question=f"synthetic train {i} {j}")
               for i, group in enumerate(groups) for j in range(1 + i % 4)]
    train = pd.DataFrame(records, index=[100 + i // 2 for i in range(len(records))])
    held = pd.DataFrame([dict(id="eval", group_id="held", question="synthetic eval")])
    return train, held


def orders(train):
    return {"original": train, "reverse": train.iloc[::-1],
            "permuted": train.sample(frac=1, random_state=19)}


def reconcile(ledger, train=None):
    """Reconcile callback observations, not an alternative subset selector."""
    if train is None:
        train, _ = fixture()
    inputs = orders(train)
    checks = []
    for row in ledger.to_dict("records"):
        members = row["members"]
        incoming = inputs[row["order"]]
        expected = incoming.loc[incoming.group_id.map(lambda v: json.dumps(typed(v))).isin(members)]
        baseline = ledger.loc[(ledger.seed == row["seed"]) &
                              (ledger.fraction == row["fraction"]) &
                              ledger.order.eq("original")].iloc[0]
        smaller = ledger.loc[(ledger.seed == row["seed"]) &
                             ledger.order.eq(row["order"]) &
                             (ledger.fraction < row["fraction"])]
        checks.append(dict(seed=row["seed"], order=row["order"], fraction=row["fraction"],
                           membership_invariant=members == baseline.members,
                           nested=all(set(m).issubset(members) for m in smaller.members),
                           whole_groups_and_order=(row["fit_ids"] == expected.id.tolist() and
                                                   row["fit_index"] == expected.index.tolist()),
                           counts=(len(members) == row["n_train_groups"] ==
                                   dict(zip(FRACTIONS, (2, 5, 10, 20)))[row["fraction"]] and
                                   row["n_train_rows"] == len(expected)),
                           hash_matches=row["membership_sha256"] == digest(members)))
    return pd.DataFrame(checks)


CHECKS = ["membership_invariant", "nested", "whole_groups_and_order", "counts", "hash_matches"]


def build_evidence():
    train, held = fixture()
    ledger = []
    for seed in SEEDS:
        for name, incoming in orders(train).items():
            fitted = []
            evaluated = []

            class RecordingRouter:
                def fit(self, subset):
                    self.rows = subset.copy(deep=True)
                    fitted.append(self.rows)

            def evaluate(router, evaluation):
                # No labels or predictions are accessed, even on the held-out stub.
                assert not hasattr(router, "predict")
                pd.testing.assert_frame_equal(evaluation, held)
                evaluated.append(len(router.rows))
                return {"auc": None, "apgr": None}

            before = incoming.copy(deep=True)
            result = run_train_size_ablation(incoming, held, RecordingRouter,
                                             seed=seed, evaluator=evaluate)
            pd.testing.assert_frame_equal(incoming, before)
            assert len(fitted) == len(evaluated) == 4
            for record, rows in zip(result.to_dict("records"), fitted):
                members = membership(rows.group_id.tolist())
                ledger.append(dict(seed=seed, order=name, **record, members=members,
                                   membership_sha256=digest(members), fit_ids=rows.id.tolist(),
                                   fit_index=rows.index.tolist(), review_status="not_reviewed"))
    ledger = pd.DataFrame(ledger)
    checks = reconcile(ledger, train)
    assert checks[CHECKS].all().all()
    return ledger, checks


def negative_control(ledger):
    changed = ledger.copy(deep=True)
    members = list(changed.at[4, "members"])
    members[0] = json.dumps(typed("injected-not-in-train"))
    changed.at[4, "members"] = sorted(members)
    checks = reconcile(changed)
    return {"changed_row": 4, "changed_groups": 1,
            "detected": not bool(checks[CHECKS].all().all()),
            "failed_checks": [key for key in CHECKS if not bool(checks.loc[4, key])]}


def presentation(ledger):
    view = ledger[["seed", "order", "fraction", "n_train_groups", "n_train_rows",
                   "members", "membership_sha256", "fit_ids", "fit_index", "review_status"]].copy()
    view = view.rename(columns={"fraction": "fraction_of_20_groups",
                               "n_train_groups": "fit_groups_of_20", "n_train_rows": "fit_rows_of_50"})
    for col in ("members", "fit_ids", "fit_index"):
        view[col] = view[col].map(lambda values: json.dumps(values, ensure_ascii=False))
    return view


def payload(ledger, checks):
    return json.loads(json.dumps({"ledger": ledger.to_dict("records"),
                                 "checks": checks.to_dict("records"),
                                 "negative_control": negative_control(ledger)}))
