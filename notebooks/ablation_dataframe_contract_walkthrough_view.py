"""Synthetic structural-contract evidence from the three real fitting APIs.

No production validator is duplicated here. Expectations describe interventions;
all rejection decisions and error messages come from eval.ablation.
"""
from __future__ import annotations

from collections import Counter
import copy
import hashlib
import pickle

import numpy as np
import pandas as pd

from eval.ablation import run_feature_ablation, run_loso_ablation, run_train_size_ablation

SEED = 42
APIS = ("train_size", "feature", "loso")
SIDES = (("train_size", "train"), ("train_size", "evaluation"),
         ("feature", "train"), ("feature", "evaluation"), ("loso", "input"))


class FrameSubclass(pd.DataFrame):
    @property
    def _constructor(self):
        return FrameSubclass


def frames():
    return tuple(pd.DataFrame({
        "id": [f"{prefix}{i}" for i in range(n)],
        "group_id": [f"{prefix}g{i // 2}" for i in range(n)],
        "question": [f"synthetic {prefix} question {i}" for i in range(n)],
        "source": sources, "unused": list(range(n)),
    }, index=list(range(n, 0, -1))) for prefix, n, sources in (
        ("t", 4, ["A", "A", "B", "B"]), ("e", 2, ["C", "C"])))


def fingerprint(value):
    """Snapshot includes duplicate columns, dtype, index and container type."""
    return hashlib.sha256(pickle.dumps(value, protocol=4)).hexdigest()


def assert_unchanged(actual, before):
    assert type(actual) is type(before)
    if isinstance(actual, pd.DataFrame):
        pd.testing.assert_frame_equal(actual, before)
    elif isinstance(actual, pd.Series):
        pd.testing.assert_series_equal(actual, before)
    elif isinstance(actual, np.ndarray):
        np.testing.assert_array_equal(actual, before)
    else:
        assert actual == before


class Spy:
    def __init__(self, run_id, api, original, evaluation, group_col, source_col):
        self.run_id, self.api = run_id, api
        self.original, self.evaluation = original, evaluation
        self.group_col, self.source_col = group_col, source_col
        self.events = []

    def record(self, event, frame=None):
        self.events.append({"run_id": self.run_id, "ordinal": len(self.events),
                            "event": event,
                            "row_indexes": [] if frame is None else frame.index.tolist(),
                            "groups": [] if frame is None else frame[self.group_col].tolist(),
                            "membership_checked": event == "evaluate"})

    def factory(self):
        self.record("factory")
        parent = self

        class Router:
            def fit(self, frame):
                self.sample = frame.copy(deep=True)
                parent.record("fit", frame)
                # Production promises callback copies, not caller mutation.
                frame["callback_mutation"] = True
                return self

        return Router()

    def evaluate(self, router, held):
        group = self.group_col
        sample = router.sample
        expected = self.original.loc[self.original[group].isin(sample[group])]
        pd.testing.assert_frame_equal(sample, expected)
        assert not set(sample[group]) & set(held[group])
        if self.api == "loso":
            source = self.source_col
            assert held[source].nunique() == 1
            expected_held = self.original.loc[self.original[source].eq(held[source].iloc[0])]
            pd.testing.assert_frame_equal(held, expected_held)
            expected_train = self.original.loc[~self.original[source].eq(held[source].iloc[0])]
            pd.testing.assert_frame_equal(sample, expected_train)
        else:
            pd.testing.assert_frame_equal(held, self.evaluation)
        self.record("evaluate", held)
        held["callback_mutation"] = True
        return {"synthetic_callback_only": True}


def invoke(api, train, evaluation, spy, group_col, source_col):
    kwargs = {"evaluator": spy.evaluate, "group_col": group_col}
    if api == "train_size":
        return run_train_size_ablation(train, evaluation, spy.factory,
                                       fractions=[0.5, 1.0], seed=SEED, **kwargs)
    if api == "feature":
        return run_feature_ablation(train, evaluation, {"spy": spy.factory}, **kwargs)
    return run_loso_ablation(train, spy.factory, source_col=source_col, **kwargs)


def build_evidence():
    """65 cases: 31 duplicate, 25 wrong-container, 9 valid controls."""
    schedule = []
    for api, side in SIDES:
        schedule.extend((api, side, "duplicate", col) for col in
                        ("id", "group_id", "question", "source", "unused"))
        schedule.append((api, side, "duplicate_custom_group", "family"))
        schedule.extend((api, side, "wrong_container", kind) for kind in
                        ("none", "list", "dict", "ndarray", "series"))
    schedule.append(("loso", "input", "duplicate_custom_source", "origin"))
    schedule.extend((api, "input" if api == "loso" else "both", "valid", kind)
                    for api in APIS for kind in ("default", "custom_legacy", "subclass"))
    records, ledger = [], []
    for api, side, intervention, detail in schedule:
        train, evaluation = frames()
        group_col, source_col = "group_id", "source"
        if intervention == "duplicate_custom_group" or detail == "custom_legacy":
            group_col = "family"
        if intervention == "duplicate_custom_source" or detail == "custom_legacy":
            source_col = "origin"
        train, evaluation = (f.rename(columns={"group_id": group_col, "source": source_col})
                             for f in (train, evaluation))
        if detail == "custom_legacy":
            train, evaluation = (f.drop(columns=["id", "question"]) for f in (train, evaluation))
        if detail == "subclass":
            train, evaluation = FrameSubclass(train), FrameSubclass(evaluation)
        if intervention.startswith("duplicate"):
            if side == "evaluation":
                evaluation = pd.concat([evaluation, evaluation[[detail]]], axis=1)
            else:
                train = pd.concat([train, train[[detail]]], axis=1)
        if intervention == "wrong_container":
            invalid = {"none": lambda: None, "list": lambda: [{"group_id": "x"}],
                       "dict": lambda: {"group_id": ["x"]},
                       "ndarray": lambda: np.array([[1]]),
                       "series": lambda: pd.Series(["x"])}[detail]()
            if side == "evaluation":
                evaluation = invalid
            else:
                train = invalid
        inputs = (train,) if api == "loso" else (train, evaluation)
        before = copy.deepcopy(inputs)
        hashes_before = [fingerprint(f) for f in inputs]
        run_id = f"{api}/{side}/{intervention}/{detail}"
        spy = Spy(run_id, api, train, evaluation, group_col, source_col)
        error_type, error_message, result_rows = "", "", 0
        try:
            result_rows = len(invoke(api, train, evaluation, spy, group_col, source_col))
            observed = "accepted"
        except (TypeError, ValueError) as exc:
            observed, error_type = "rejected", type(exc).__name__
            error_message = " ".join(str(exc).split())
        for actual, original in zip(inputs, before):
            assert_unchanged(actual, original)
        hashes_after = [fingerprint(f) for f in inputs]
        counts = Counter(e["event"] for e in spy.events)
        ledger.extend(spy.events)
        records.append({
            "run_id": run_id, "api": api, "side": side, "intervention": intervention,
            "detail": detail, "contract_layer": "schema (not content/ID leakage)",
            "expected": "accepted" if intervention == "valid" else "rejected",
            "observed": observed, "error_type": error_type, "error_message": error_message,
            **{event: counts[event] for event in ("factory", "fit", "evaluate")},
            "result_rows": result_rows, "input_unchanged": hashes_before == hashes_after,
            "before_sha256": hashes_before, "after_sha256": hashes_after,
            "review_status": "not_reviewed",
        })
    return pd.DataFrame(records), pd.DataFrame(ledger)


def presentation(matrix):
    return matrix[["run_id", "expected", "observed", "error_type", "factory", "fit",
                   "evaluate", "input_unchanged"]]
