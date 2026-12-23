"""AP542: audit source discovery inside unchanged nested group sampling, offline."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score

from eval.ablation import run_train_size_ablation
from examples.learning_curve_label_budget_offline import (
    BudgetRouter, FRACTIONS, SEED, build_fixture as budget_fixture,
    content_hash, features,
)

SOURCES = ("synthetic-A", "synthetic-B", "synthetic-C")


def build_fixture():
    """Engineer a source-discovery witness, never search seeds for better scores.

    Assign source metadata along the default sampler's canonical seeded order;
    do not change membership, rows, labels, questions, or the sampler itself.
    Sources are synthetic provenance tags, not evidence of real domain shift.
    """
    train, evaluation = budget_fixture()
    groups = sorted(train.group_id.unique())
    order = [groups[i] for i in np.random.default_rng(SEED).permutation(len(groups))]
    mapping = {group: SOURCES[0 if i < 3 else 1 if i < 6 else 2]
               for i, group in enumerate(order)}
    train["source"] = train.group_id.map(mapping)
    # Every evaluation source contains all three target classes.
    evaluation["source"] = evaluation.group_id.map(
        dict(zip(sorted(evaluation.group_id.unique()), SOURCES, strict=True)))
    return train, evaluation


class CoverageRouter(BudgetRouter):
    def fit(self, rows):
        super().fit(rows)
        self.capture["members"] = rows[["id", "group_id", "source"]].to_dict("records")
        return self


def run_example(output_dir=None, *, seed=SEED):
    train, evaluation = build_fixture()
    evaluation_records = evaluation.to_dict("records")
    panel_hash = content_hash(evaluation_records)
    branches = {}
    coverage = []
    # Deliberately unmatched budgets: this is a complementary witness, not a
    # causal estimate or a substitute for a matched-budget multi-run design.
    pools = {"source_discovery": train,
             "same_source_growth": train.loc[train.source.eq(SOURCES[0])].copy()}
    for branch, pool in pools.items():
        captures = []

        def evaluate(router, rows):
            prediction = router.model.predict(features(rows.question)).tolist()
            router.capture.update(
                evaluation_ids=rows.id.tolist(), evaluation_input_sha256=content_hash(
                    rows.to_dict("records")), predictions=prediction)
            return {"accuracy": float(accuracy_score(rows.label, prediction))}

        table = run_train_size_ablation(
            pool, evaluation, lambda: CoverageRouter(captures),
            fractions=FRACTIONS, seed=seed, evaluator=evaluate)
        previous_groups, previous_sources = set(), set()
        for capture, result in zip(captures, table.to_dict("records"), strict=True):
            capture.update(result)
            fitted = pd.DataFrame(capture["members"])
            groups, sources = set(fitted.group_id), set(fitted.source)
            assert previous_groups <= groups
            capture.update(new_sources=sorted(sources - previous_sources),
                           sources=sorted(sources),
                           added_groups=len(groups - previous_groups))
            assert capture["evaluation_input_sha256"] == panel_hash
            for source in SOURCES:
                selected = fitted.loc[fitted.source.eq(source)]
                mask = evaluation.source.eq(source).to_numpy()
                predictions = np.asarray(capture["predictions"])[mask]
                coverage.append({
                    "branch": branch, "fraction": result["fraction"], "source": source,
                    "n_train_rows": len(selected),
                    "n_train_groups": int(selected.group_id.nunique()),
                    "source_seen": source in sources,
                    "n_eval_rows": int(mask.sum()),
                    "n_eval_groups": int(evaluation.loc[mask].group_id.nunique()),
                    "n_eval_correct": int((predictions == evaluation.loc[mask, "label"]).sum()),
                    "eval_accuracy": float(accuracy_score(evaluation.loc[mask, "label"], predictions)),
                })
            previous_groups, previous_sources = groups, sources
        branches[branch] = {"available_train_rows": len(pool),
                            "available_train_groups": int(pool.group_id.nunique()),
                            "manifests": captures, "results": table.to_dict("records")}
    report = {
        "task_id": "AP542", "seed": seed, "fractions": list(FRACTIONS),
        "synthetic_only": True, "review_status": "not_reviewed",
        "fixture": {"train": train.to_dict("records"), "evaluation": evaluation_records},
        "fixture_sha256": content_hash({"train": train.to_dict("records"),
                                        "evaluation": evaluation_records}),
        "evaluation_input_sha256": panel_hash,
        "branches": branches, "source_coverage": coverage,
        "api_usage_tokens": None, "billed_cost_usd": None,
        "interpretation": "Synthetic provenance tags only; source is not a model feature. "
        "One row is one distinct label; nested fit exposures are not additive label budgets. "
        "One run cannot causally separate label count from source composition. "
        "Same-source control has a smaller pool, not matched budgets. "
        "Diagnostic accuracy evaluator; no sampler, thresholds or real splits changed. "
        "Complements week07:24 and :28, does not replace LOSO or real-data validation.",
    }
    if output_dir is not None:
        output = Path(output_dir)
        output.mkdir(parents=True, exist_ok=True)
        (output / "replay.json").write_text(json.dumps(
            report, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
        pd.DataFrame(coverage).to_csv(output / "source_coverage.csv", index=False)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    report = run_example(args.output_dir, seed=args.seed)
    print(pd.DataFrame(report["source_coverage"]).to_string(index=False))


if __name__ == "__main__":
    main()
