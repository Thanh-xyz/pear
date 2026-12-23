"""Only synthetic log fixtures; never executes a model or held-out runner."""
import json

import numpy as np
import pytest

from eval.chain_paired_bootstrap import compare_chain_paired_bootstrap as compare


def row(identity="a", config="C0", correct=False, **kwargs):
    return {"split": "synthetic-a", "id": identity, "config": config,
            "correct": correct, "final_text": "synthetic", **kwargs}


def fixture():
    records, manifest = [], []
    for i, group in enumerate(["g", "g", "g", "h"]):
        records += [row(str(i), cost_usd=10 + i),
                    row(str(i), "C2-mix", group == "g",
                        cost_usd=10 + i + (2 if group == "g" else -2))]
        manifest.append({"split": "synthetic-a", "id": str(i), "group": group})
    return records, manifest


def run(records, manifest, **kwargs):
    return compare(records, group_manifest=manifest,
                   left_config="C0", right_config="C2-mix", n_bootstrap=73, seed=17, **kwargs)


def test_reference_whole_groups_seed_order_and_direction():
    records, manifest = fixture()
    result = run(records, manifest)
    assert result == run(records[::-1], manifest[::-1]) == run(records, manifest)
    b = result["rows"][0]["bootstrap"]
    assert b["accuracy"]["delta"] == .75
    assert b["cost"]["delta"] == 1
    rng = np.random.default_rng(17)
    acc, cost = [], []
    for _ in range(73):
        chosen = rng.choice(["g", "h"], size=2, replace=True)
        values = [v for g in chosen for v in ([1, 1, 1] if g == "g" else [0])]
        costs = [v for g in chosen for v in ([2, 2, 2] if g == "g" else [-2])]
        acc.append(np.mean(values))
        cost.append(np.mean(costs))
    swapped = compare(records, group_manifest=manifest, left_config="C2-mix", right_config="C0",
                      n_bootstrap=73, seed=17)["rows"][0]["bootstrap"]
    for metric, draws in (("accuracy", acc), ("cost", cost)):
        assert [b[metric]["ci95_low"], b[metric]["ci95_high"]] == pytest.approx(np.quantile(draws, [.025, .975]))
        assert swapped[metric]["delta"] == -b[metric]["delta"]
        assert swapped[metric]["ci95_low"] == pytest.approx(-b[metric]["ci95_high"])
        assert swapped[metric]["ci95_high"] == pytest.approx(-b[metric]["ci95_low"])


def test_identical_outcomes_across_distinct_configs():
    records, manifest = fixture()
    for i in range(0, len(records), 2):
        records[i + 1].update(correct=records[i]["correct"], cost_usd=records[i]["cost_usd"])
    for metric in ("accuracy", "cost"):
        b = run(records, manifest)["rows"][0]["bootstrap"][metric]
        assert b["delta"] == b["ci95_low"] == b["ci95_high"] == 0


def test_missing_error_cost_and_unmatched_coverage():
    records, manifest = fixture()
    records[0].update(correct=None, error="synthetic failure", final_text=None)
    records[2]["correct"] = None
    records[4]["cost_usd"] = None
    records.append(row("extra"))
    manifest.append({"split": "synthetic-a", "id": "extra", "group": "h"})
    result = run(records, manifest)["rows"][0]
    c, b = result["comparison"], result["bootstrap"]
    assert (c["n_error"], c["n_unknown"], c["n_pair_graded"]) == (1, 1, 2)
    assert c["left_match_coverage"] == 4 / 5
    assert b["accuracy"]["n_eligible_pairs"] == 2
    assert b["accuracy"]["coverage_of_paired"] == .5
    assert b["accuracy"]["coverage_of_union"] == 2 / 5
    assert b["cost"]["n_eligible_pairs"] == 3
    assert b["cost"]["coverage_of_paired"] == .75
    assert b["cost"]["delta"] == pytest.approx(c["telemetry"]["cost_usd"]["mean_delta"])
    assert b["accuracy"]["delta"] == c["delta_accuracy"]


def test_split_mode_and_verbatim_identity_isolation():
    records = [row(mode="hint"), row(config="C2-mix", tutor_mode="hint", correct=True),
               row(mode="full"), row(config="C2-mix", split="synthetic-b", mode="full"),
               row(identity=" a "), row(config="C2-mix", mode=None)]
    manifest = [{"split": s, "id": i, "group": "explicit"}
                for s, i in sorted({(r["split"], r["id"]) for r in records})]
    result = run(records, manifest)
    assert result["n_strata"] == 4
    for r in result["rows"]:
        b = r["bootstrap"]
        assert b["n_paired"] == (1 if r["mode"] == "hint" else 0)
        assert b["accuracy"]["delta"] == (1 if r["mode"] == "hint" else None)
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("kind", ["empty", "unknown", "disjoint"])
def test_no_valid_pairs_null(kind):
    records = [] if kind == "empty" else [row(correct=None), row(config="C2-mix", correct=None)]
    if kind == "disjoint":
        records[1]["mode"] = "full"
    manifest = [] if not records else [{"split": "synthetic-a", "id": "a", "group": "g"}]
    result = run(records, manifest)
    for r in result["rows"]:
        for metric in ("accuracy", "cost"):
            b = r["bootstrap"][metric]
            assert b["delta"] is b["ci95_low"] is b["ci95_high"] is None
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("manifest", [None, [], {},
    [{"split": "synthetic-a", "id": "a", "group": ""}],
    [{"split": "synthetic-a", "id": "a", "group": "g"}] * 2,
    [{"split": "synthetic-a", "id": "a", "group": g} for g in ("g", "h")],
    [{"split": "synthetic-a", "id": 1, "group": "g"}]])
def test_invalid_manifest(manifest):
    with pytest.raises(ValueError, match="manifest"):
        run([row()], manifest)


@pytest.mark.parametrize("kwargs", [{"correct": 1}, {"cost_usd": -1}, {"mode": "bad"}])
def test_public_validation_includes_unselected_config(kwargs):
    with pytest.raises(ValueError):
        run([row(config="C1", **kwargs)], [])


def test_duplicates_labels_and_empty_options():
    m = [{"split": "synthetic-a", "id": "a", "group": "g"}]
    with pytest.raises(ValueError, match="duplicate"):
        run([row(), row()], m)
    with pytest.raises(ValueError, match="conflicting label"):
        run([row(label=1), row(config="C2-mix", label=2)], m)
    for options in ({"seed": -1}, {"n_bootstrap": 0}, {"seed": True}):
        with pytest.raises(ValueError):
            compare([], group_manifest=[], left_config="C0", right_config="C1", **options)
