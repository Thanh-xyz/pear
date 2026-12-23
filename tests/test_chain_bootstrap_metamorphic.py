"""Synthetic metamorphic contracts; no client, live runner, or held-out data."""
from copy import deepcopy

import numpy as np
import pytest

from eval.chain_paired_bootstrap import compare_chain_paired_bootstrap


SEED = 29
N_BOOTSTRAP = 97
STRATA = (("synthetic-a", "hint"), ("synthetic-a", "full"),
          ("synthetic-b", "hint"))


def fixture():
    records, groups = [], {}
    # Unequal clusters; correctness and cost have different complete-case sets.
    specs = [("a", "shared", False, True, 10, 12),
             ("b", "shared", False, True, 10, 12),
             ("c", "shared", False, True, 10, 12),
             ("d", "singleton", False, False, 10, 8),
             ("e", "unknown-grade", None, True, 10, 14),
             ("f", "unknown-cost", True, False, None, 10)]
    for split, mode in STRATA:
        for identity, group, left, right, lc, rc in specs:
            for config, correct, cost in (("C0", left, lc), ("C2-mix", right, rc)):
                records.append(dict(split=split, mode=mode, id=identity, config=config,
                                    correct=correct, cost_usd=cost, final_text="synthetic"))
            groups[split, identity] = group
        for identity, config in (("left-only", "C0"), ("right-only", "C2-mix")):
            records.append(dict(split=split, mode=mode, id=identity, config=config,
                                correct=True, cost_usd=999, final_text="synthetic"))
            groups[split, identity] = "unmatched"
    manifest = [dict(split=s, id=i, group=g) for (s, i), g in groups.items()]
    return records, manifest


def run(records, manifest):
    return compare_chain_paired_bootstrap(
        records, group_manifest=manifest, left_config="C0", right_config="C2-mix",
        seed=SEED, n_bootstrap=N_BOOTSTRAP)


def indexed(result):
    return {(r["split"], r["mode"]): r for r in result["rows"]}


def assert_reference_ci(result, records, manifest):
    """Rebuild whole-group draws from input identities, not output metric counts."""
    membership = {(r["split"], r["id"]): r["group"] for r in manifest}
    for (split, mode), output in indexed(result).items():
        sides = {config: {r["id"]: r for r in records
                          if (r["split"], r.get("mode")) == (split, mode)
                          and r["config"] == config} for config in ("C0", "C2-mix")}
        left, right = sides["C0"], sides["C2-mix"]
        for metric, field in (("accuracy", "correct"), ("cost", "cost_usd")):
            eligible = [i for i in sorted(left.keys() & right.keys())
                        if left[i].get(field) is not None and right[i].get(field) is not None
                        and (metric != "accuracy" or
                             not (left[i].get("error") or right[i].get("error")))]
            actual = output["bootstrap"][metric]
            assert actual["eligible_ids"] == eligible
            clusters = sorted({membership[split, i] for i in eligible})
            assert actual["n_eligible_groups"] == len(clusters)
            if not eligible:
                assert actual["delta"] is actual["ci95_low"] is actual["ci95_high"] is None
                continue
            delta = {i: float(right[i][field]) - float(left[i][field]) for i in eligible}
            rng = np.random.default_rng(SEED)
            draws = []
            for _ in range(N_BOOTSTRAP):
                sampled_groups = rng.choice(clusters, size=len(clusters), replace=True)
                expanded = [delta[i] for g in sampled_groups for i in eligible
                            if membership[split, i] == g]
                draws.append(np.mean(expanded))
            assert actual["delta"] == pytest.approx(np.mean(list(delta.values())))
            assert [actual["ci95_low"], actual["ci95_high"]] == pytest.approx(
                np.quantile(draws, [.025, .975]))


@pytest.mark.parametrize("permutation_seed", [3, 19, 71])
def test_row_and_manifest_permutation_preserves_entire_result(permutation_seed):
    records, manifest = fixture()
    baseline = run(records, manifest)
    rng = np.random.default_rng(permutation_seed)
    shuffled = [records[i] for i in rng.permutation(len(records))]
    shuffled_manifest = [manifest[i] for i in rng.permutation(len(manifest))]
    transformed = run(shuffled, shuffled_manifest)
    # Current implementation canonicalizes IDs AND groups: same seed => same CI.
    assert transformed == baseline
    assert_reference_ci(transformed, shuffled, shuffled_manifest)


def canonical_semantics(value, inverse_ids=None, inverse_groups=None):
    """Compare identity sets after inversion, excluding order-sensitive CI draws."""
    inverse_ids, inverse_groups = inverse_ids or {}, inverse_groups or {}
    if isinstance(value, dict):
        return {key: (inverse_ids.get(item, item) if key == "id" else
                      inverse_groups.get(item, item) if key == "group" else
                      sorted(inverse_ids.get(i, i) for i in item) if key.endswith("_ids") else
                      canonical_semantics(item, inverse_ids, inverse_groups))
                for key, item in value.items() if key not in ("ci95_low", "ci95_high")}
    if isinstance(value, list):
        return sorted((canonical_semantics(v, inverse_ids, inverse_groups) for v in value),
                      key=repr)
    return value


@pytest.mark.parametrize("rename_ids,rename_groups", [(True, False), (False, True), (True, True)])
def test_bijections_preserve_semantics_and_cluster_membership(rename_ids, rename_groups):
    records, manifest = fixture()
    ids = sorted({r["id"] for r in records})
    groups = sorted({r["group"] for r in manifest})
    id_map = {i: f" renamed-id-{len(ids) - n:02} " for n, i in enumerate(ids)} if rename_ids else {}
    group_map = {g: f"renamed-group-{len(groups) - n:02}" for n, g in enumerate(groups)} if rename_groups else {}
    renamed_records = [dict(r, id=id_map.get(r["id"], r["id"])) for r in records]
    renamed_manifest = [dict(r, id=id_map.get(r["id"], r["id"]),
                             group=group_map.get(r["group"], r["group"])) for r in manifest]
    transformed = run(renamed_records, renamed_manifest)
    assert canonical_semantics(transformed, {v: k for k, v in id_map.items()},
                               {v: k for k, v in group_map.items()}) == canonical_semantics(run(records, manifest))
    # Group names change canonical cluster order; do not require identical draws.
    assert_reference_ci(transformed, renamed_records, renamed_manifest)
    for output in transformed["rows"]:
        metric = output["bootstrap"]["accuracy"]
        assert (metric["n_eligible_pairs"], metric["n_eligible_groups"]) == (5, 3)
        assert metric["delta"] == pytest.approx(.4)  # Not equal-weight group means (0).


def test_other_split_or_mode_cannot_change_target_stratum():
    records, manifest = fixture()
    baseline = indexed(run(records, manifest))
    changed = deepcopy(records)
    for r in changed:
        if (r["split"], r["mode"]) != STRATA[0]:
            r.update(correct=r["config"] == "C0", cost_usd=100 if r["config"] == "C0" else 1)
    after = indexed(run(changed, manifest))
    assert after[STRATA[0]] == baseline[STRATA[0]]
    for key in STRATA[1:]:
        assert after[key]["bootstrap"]["accuracy"]["delta"] == -1
        assert after[key]["bootstrap"]["cost"]["delta"] == -99


def test_adding_unknowns_changes_coverage_not_metric_denominators():
    records, manifest = fixture()
    baseline = run(records, manifest)
    added = deepcopy(records)
    for split, mode in STRATA:
        for config in ("C0", "C2-mix"):
            added.append(dict(split=split, mode=mode, id="all-unknown", config=config,
                              correct=None, cost_usd=None, latency_s=None, final_text="ungraded synthetic"))
        if not any(r["split"] == split and r["id"] == "all-unknown" for r in manifest):
            manifest.append(dict(split=split, id="all-unknown", group="new-unknown-group"))
    after = run(added, manifest)
    for key, output in indexed(after).items():
        old = indexed(baseline)[key]
        b, c = output["bootstrap"], output["comparison"]
        assert (b["n_paired"], b["n_left_only"], b["n_right_only"]) == (7, 1, 1)
        assert (c["n_pair_graded"], c["n_unknown"], c["n_error"]) == (5, 2, 0)
        assert (c["both_wrong"], c["left_accuracy"], c["right_accuracy"]) == (1, .2, .6)
        for metric, eligible, expected_delta in (("accuracy", {"a", "b", "c", "d", "f"}, .4),
                                                  ("cost", {"a", "b", "c", "d", "e"}, 1.6)):
            actual = b[metric]
            assert set(actual["eligible_ids"]) == eligible
            assert actual["n_eligible_pairs"] == 5
            assert actual["delta"] == pytest.approx(expected_delta)
            assert actual["coverage_of_paired"] == 5 / 7
            assert actual["coverage_of_union"] == 5 / 9
            for field in ("delta", "ci95_low", "ci95_high", "n_left_known", "n_right_known"):
                assert actual[field] == old["bootstrap"][metric][field]
        cost = c["telemetry"]["cost_usd"]
        assert (cost["n_pair_measured"], cost["n_missing"], cost["coverage"]) == (5, 2, 5 / 7)
        assert (cost["left_mean"], cost["right_mean"], cost["mean_delta"]) == (10, 11.6, 1.6)
        latency = c["telemetry"]["latency_s"]
        assert latency["n_pair_measured"] == 0
        assert latency["left_mean"] is latency["right_mean"] is latency["mean_delta"] is None
    assert_reference_ci(after, added, manifest)


def test_one_group_is_not_resampled_as_independent_ids():
    records, manifest = fixture()
    records = [r for r in records if (r["split"], r["mode"]) == STRATA[0] and r["id"] in "abc"]
    for r in records:
        r["correct"] = r["config"] == "C2-mix" and r["id"] == "a"
    output = run(records, manifest)
    metric = output["rows"][0]["bootstrap"]["accuracy"]
    assert (metric["n_eligible_pairs"], metric["n_eligible_groups"]) == (3, 1)
    assert metric["delta"] == metric["ci95_low"] == metric["ci95_high"] == 1 / 3
    assert_reference_ci(output, records, manifest)
    rng = np.random.default_rng(SEED)
    iid_draws = [np.mean(rng.choice([1, 0, 0], size=3)) for _ in range(N_BOOTSTRAP)]
    assert np.quantile(iid_draws, .025) < metric["ci95_low"]
