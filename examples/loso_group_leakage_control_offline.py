"""Paired synthetic purge experiment; the leaky control is invalid for reporting."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from sklearn.feature_extraction import DictVectorizer
from sklearn.tree import DecisionTreeClassifier
from sklearn.metrics import accuracy_score

from eval.ablation import run_loso_ablation
from examples.loso_manifest_offline import canonical_json, content_hash


def build_fixture():
    """Locked, balanced group-lookup task, not a sample of repository data."""
    rows = []
    for source, pair in (("A", "AB"), ("B", "AB"), ("C", "CD"), ("D", "CD")):
        groups = [(f"pair-{pair}-{i}", str(i % 3 + 1)) for i in range(6)]
        groups += [(f"unique-{source}-{i}", str(i + 1)) for i in range(3)]
        for group, target in groups:
            rows.append({"id": f"{source}/{group}", "source": f"synthetic-{source}",
                         "group_id": group, "question": f"Invented variant {source} of {group}",
                         "target": target})
    return pd.DataFrame(rows)


def _features(frame):
    # Group identity stands in for a memorisable problem-family fingerprint.
    # Neither source, ID nor evaluation target is a model feature.
    return [{f"group:{group}": 1.0} for group in frame.group_id]


class GroupClassifier:
    """Fresh, actually fitted tree on train-only one-hot group fingerprints."""

    def fit(self, train):
        train = train.sort_values("id").reset_index(drop=True)
        self.fit_rows = train.to_dict("records")
        self.vectorizer = DictVectorizer(sparse=False)
        features = self.vectorizer.fit_transform(_features(train))
        self.classifier = DecisionTreeClassifier(random_state=0)
        self.classifier.fit(features, train.target)
        tree = self.classifier.tree_
        self.model_state = {
            "feature_names": self.vectorizer.get_feature_names_out().tolist(),
            "classes": self.classifier.classes_.tolist(),
            "children_left": tree.children_left.tolist(),
            "children_right": tree.children_right.tolist(),
            "feature": tree.feature.tolist(), "threshold": tree.threshold.tolist(),
            "value": tree.value.tolist(), "random_state": 0,
        }
        return self

    def predict(self, evaluation):
        return self.classifier.predict(self.vectorizer.transform(_features(evaluation)))


def _validate(frame):
    for column in ("id", "source", "group_id", "question", "target"):
        if column not in frame or not frame[column].map(
                lambda x: isinstance(x, str) and bool(x.strip())).all():
            raise ValueError(f"Expected nonempty strings: {column}")
    if frame.id.duplicated().any() or frame.source.nunique() != 4:
        raise ValueError("Expected unique IDs and exactly four synthetic sources")
    if not frame.source.str.startswith("synthetic-").all():
        raise ValueError("Only invented synthetic sources are accepted")
    if not frame.target.isin(["1", "2", "3"]).all():
        raise ValueError("Expected toy target classes 1, 2, 3")


def run_example(output_dir=None, *, frame=None):
    frame = build_fixture() if frame is None else frame.copy(deep=True)
    _validate(frame)
    frame = frame.sort_values("id").reset_index(drop=True)
    folds = {}
    routers = []  # retain references: eight distinct fit instances

    def factory():
        router = GroupClassifier()
        routers.append(router)
        return router

    def capture(router, evaluation, policy):
        evaluation = evaluation.sort_values("id").reset_index(drop=True)
        source = evaluation.source.iloc[0]
        train = pd.DataFrame(router.fit_rows)
        if source in set(train.source):
            raise AssertionError("Held-out source entered fit")
        if set(train.id) & set(evaluation.id):
            raise AssertionError("ID leakage")
        overlap = sorted(set(train.group_id) & set(evaluation.group_id))
        leaking = train.loc[train.group_id.isin(overlap)]
        if policy == "standard" and overlap:
            raise AssertionError("Standard LOSO must purge shared groups")
        prediction = router.predict(evaluation).tolist()
        accuracy = float(accuracy_score(evaluation.target, prediction))
        observed = set(train.id) | set(evaluation.id)
        record = {
            "policy": policy, "held_out_source": source,
            "synthetic_only": True, "invalid_for_reporting": True,
            "fit_ids": train.id.tolist(), "fit_rows": router.fit_rows,
            "fit_input_sha256": content_hash(router.fit_rows),
            "model_state": router.model_state, "model_sha256": content_hash(router.model_state),
            "eval_rows": evaluation.to_dict("records"),
            "evaluation_sha256": content_hash(evaluation.to_dict("records")),
            "predictions": [{"id": row.id, "target": row.target, "prediction": pred}
                            for row, pred in zip(evaluation.itertuples(), prediction, strict=True)],
            "accuracy": accuracy, "n_train": len(train), "n_eval": len(evaluation),
            "overlap_groups": overlap, "n_overlap_groups": len(overlap),
            "leaking_fit_ids": leaking.id.tolist(), "n_leaking_fit_rows": len(leaking),
            "n_affected_eval_rows": int(evaluation.group_id.isin(overlap).sum()),
            "purged_ids": frame.loc[~frame.id.isin(observed), "id"].tolist(),
        }
        folds.setdefault(source, {})[policy] = record
        return {"accuracy": accuracy}

    helper_results = run_loso_ablation(
        frame, factory, evaluator=lambda model, evaluation: capture(model, evaluation, "standard")
    ).to_dict("records")
    for result in helper_results:
        standard = folds[result["held_out_source"]]["standard"]
        assert result["n_train"] == standard["n_train"]
        assert result["n_eval"] == standard["n_eval"]
        assert result["n_overlap_dropped"] == len(standard["purged_ids"])
    for source in sorted(frame.source.unique()):
        # Deliberately incorrect policy, confined to this synthetic example.
        train = frame.loc[frame.source.ne(source)]
        evaluation = frame.loc[frame.source.eq(source)]
        capture(factory().fit(train), evaluation, "leaky_control")

    pairs = []
    for source, policies in sorted(folds.items()):
        standard, control = policies["standard"], policies["leaky_control"]
        assert standard["evaluation_sha256"] == control["evaluation_sha256"]
        left = {row["id"]: row for row in standard["predictions"]}
        right = {row["id"]: row for row in control["predictions"]}
        assert left.keys() == right.keys()
        pairs.append({"held_out_source": source,
                      "accuracy_delta_control_minus_standard": control["accuracy"] - standard["accuracy"],
                      "by_id": [{"id": key, "target": left[key]["target"],
                                 "standard": left[key]["prediction"],
                                 "leaky_control": right[key]["prediction"]} for key in sorted(left)]})
    report = {"schema_version": 1, "synthetic_only": True, "invalid_for_reporting": True,
              "purpose": "mechanism demonstration, not repository leakage estimation",
              "fixture": frame.to_dict("records"), "fixture_sha256": content_hash(frame.to_dict("records")),
              "classifier": "train-only DictVectorizer + DecisionTreeClassifier(random_state=0)",
              "folds": folds, "pairs": pairs, "standard_helper_results": helper_results,
              "n_fits": len(routers), "api_usage_tokens": None, "billed_cost_usd": None}
    report["report_sha256"] = content_hash(report)
    if output_dir is not None:
        directory = Path(output_dir)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "report.json").write_text(canonical_json(report) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    print(canonical_json(run_example(args.output_dir)))


if __name__ == "__main__":
    main()
