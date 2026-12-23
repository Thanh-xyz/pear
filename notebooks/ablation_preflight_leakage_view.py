"""Synthetic callback ledger for real ablation APIs; no audit reimplementation."""
from __future__ import annotations

from collections import Counter
import hashlib
import unicodedata

import pandas as pd

from eval.ablation import (
    run_feature_ablation, run_loso_ablation, run_train_size_ablation,
)

SEED = 42
APIS = ("train_size", "feature", "loso")
CASES = ("clean", "id_within", "id_cross", "group", "exact", "nfc",
         "whitespace", "number", "inequality", "case", "power", "accent")
POSITIVE_PAIRS = {
    "number": ("Tính 2 + 3?", "Tính 7 + 3?"),
    "inequality": ("x < 2", "x > 2"),
    "case": ("X + 1", "x + 1"),
    "power": ("x^2", "x²"),
    "accent": ("tính 1", "tinh 1"),
}


def frames():
    """Tiny synthetic inputs; repeated pandas indexes are intentional."""
    return tuple(pd.DataFrame({
        "id": [f"{side}{i}" for i in range(n)],
        "group_id": [f"{side}g{i}" for i in range(n)],
        "question": [f"{side} tính {i} + 3?" for i in range(n)],
        "source": [source] * n,
    }, index=[7] * n) for side, source, n in (("t", "A", 8), ("e", "B", 2)))


def fingerprint(frame):
    return hashlib.sha256(frame.to_json(orient="split", force_ascii=False).encode()).hexdigest()


class Spy:
    """Events are evidence, not predictions. Mutate callback copies on purpose."""

    def __init__(self):
        self.events = []

    def factory(self):
        self.events.append(("factory", ()))
        parent = self

        class Router:
            def fit(self, frame):
                parent.events.append(("fit", tuple(frame.id)))
                frame["spy_mutation"] = True
                return self

        return Router()

    def evaluate(self, router, frame):
        self.events.append(("evaluate", tuple(frame.id)))
        frame["spy_mutation"] = True
        return {"spy_only": True}


def invoke(api, train, evaluation, spy):
    if api == "train_size":
        return run_train_size_ablation(train, evaluation, spy.factory,
                                       fractions=[0.01], seed=SEED, evaluator=spy.evaluate)
    if api == "feature":
        return run_feature_ablation(train, evaluation, {"spy": spy.factory}, evaluator=spy.evaluate)
    return run_loso_ablation(pd.concat([train, evaluation]), spy.factory, evaluator=spy.evaluate)


def build_evidence():
    """Return matrix, independent raw callback ledger and real-subset witness.

    LOSO purges shared groups instead of rejecting all overlaps. A separate
    exhausted-fold case demonstrates rejection before callbacks; we do not
    mislabel valid production purging as a failure.
    """
    train, evaluation = frames()
    probe = Spy()
    invoke("train_size", train, evaluation, probe)
    selected = next(ids for event, ids in probe.events if event == "fit")
    outside = next(identity for identity in train.id if identity not in selected)
    position = train.id.tolist().index(outside)
    witness = pd.DataFrame([{
        "seed": SEED, "fraction": 0.01, "full_train_rows": len(train),
        "selected_ids": ",".join(selected), "collision_id": outside,
        "outside_subset": outside not in selected,
    }])
    records, events = [], []
    schedule = [(api, case) for api in APIS for case in CASES]
    schedule += [("loso", "later_fold"), ("loso", "group_exhaustion")]
    for api, case in schedule:
        train, evaluation = frames()
        if case == "id_within":
            train.iloc[-1, train.columns.get_loc("id")] = train.id.iloc[0]
        elif case == "id_cross":
            evaluation.iloc[0, evaluation.columns.get_loc("id")] = outside
        elif case == "group":
            evaluation.iloc[0, evaluation.columns.get_loc("group_id")] = train.group_id.iloc[position]
        elif case in ("exact", "nfc", "whitespace"):
            text = train.question.iloc[position]
            if case == "nfc":
                text = unicodedata.normalize("NFD", text)
            elif case == "whitespace":
                text = "\t" + "\n\u00a0".join(text.split()) + "\r\n"
            evaluation.iloc[0, evaluation.columns.get_loc("question")] = text
        elif case in POSITIVE_PAIRS:
            left, right = POSITIVE_PAIRS[case]
            train.iloc[position, train.columns.get_loc("question")] = left
            evaluation.iloc[0, evaluation.columns.get_loc("question")] = right
        elif case == "later_fold":
            train = train.iloc[:1].copy()
            evaluation["source"] = ["B", "C"]
            evaluation["question"] = "duplicate in later folds"
        elif case == "group_exhaustion":
            train["group_id"] = "shared"
            evaluation["group_id"] = "shared"

        before = [frame.copy(deep=True) for frame in (train, evaluation)]
        hashes = [fingerprint(frame) for frame in before]
        rejected = case in {"id_within", "id_cross", "exact", "nfc", "whitespace",
                            "later_fold", "group_exhaustion"} or (case == "group" and api != "loso")
        expected = "rejected" if rejected else "accepted"
        expected_calls = 0 if rejected else (2 if api == "loso" else 1)
        spy, message, output_rows, purged = Spy(), "", 0, 0
        try:
            output = invoke(api, train, evaluation, spy)
            observed, output_rows = "accepted", len(output)
            if api == "loso":
                purged = int(output.n_overlap_dropped.sum())
        except ValueError as exc:
            observed, message = "rejected", str(exc)
        for actual, original in zip((train, evaluation), before):
            pd.testing.assert_frame_equal(actual, original)
        counts = Counter(event for event, _ in spy.events)
        run_id = f"{api}/{case}"
        for ordinal, (event, ids) in enumerate(spy.events):
            events.append({"run_id": run_id, "ordinal": ordinal, "event": event, "ids": ids})
        records.append({
            "run_id": run_id, "api": api, "intervention": case,
            "expected": expected, "observed": observed,
            "expected_calls_each": expected_calls,
            **{event: counts[event] for event in ("factory", "fit", "evaluate")},
            "output_rows": output_rows, "purged_rows_across_folds": purged,
            "input_unchanged": True, "train_sha256": hashes[0], "eval_sha256": hashes[1],
            "error": message, "review_status": "not_reviewed",
        })
    return pd.DataFrame(records), pd.DataFrame(events), witness


def presentation(matrix):
    """Compact rendered table; hashes/errors remain in the full evidence object."""
    return matrix[["api", "intervention", "expected", "observed", "factory", "fit",
                   "evaluate", "purged_rows_across_folds", "input_unchanged"]]
