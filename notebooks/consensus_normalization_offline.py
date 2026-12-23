"""Presentation-only views of AP235's cached pair/cluster membership.

No extraction, equivalence decision, majority vote or threshold lives here.
"""
from itertools import combinations

import pandas as pd


PAIR_KINDS = ("false_merge", "false_split", "excluded_pairs", "no_finding")


def build_views(cached):
    """Flatten harness output without re-deriving its diagnostic decisions."""
    vote_rows, cluster_rows, pair_rows, scenario_rows = [], [], [], []
    for scenario in cached["scenarios"]:
        sid = scenario["scenario_id"]
        membership = {}
        for index, cluster in enumerate(scenario["clusters"], 1):
            cluster_id = f"{sid}:c{index}"
            for member in cluster["members"]:
                membership[member] = cluster_id
            cluster_rows.append(dict(
                scenario_id=sid, cluster=cluster_id, **cluster,
                consensus=scenario["consensus"], review_status="not_reviewed"))
        for vote in scenario["votes"]:
            vote_rows.append(dict(
                scenario_id=sid, **vote, raw_response_literal=repr(vote["raw_response"]),
                cluster=membership.get(vote["vote_id"]),
                consensus=scenario["consensus"], review_status="not_reviewed"))
        # Use the harness's membership as authority, not answer/oracle comparisons.
        kinds = {}
        for key, kind in (("false_merge_pairs", "false_merge"),
                          ("false_split_pairs", "false_split"),
                          ("excluded_pairs", "excluded_pairs")):
            for pair in scenario[key]:
                kinds[tuple(sorted(pair))] = kind
        votes = {v["vote_id"]: v for v in scenario["votes"]}
        all_pairs = list(combinations(sorted(votes), 2))
        for left, right in all_pairs:
            row = dict(scenario_id=sid, left_vote_id=left, right_vote_id=right,
                       finding_kind=kinds.get((left, right), "no_finding"),
                       consensus=scenario["consensus"], review_status="not_reviewed")
            for side, vid in (("left", left), ("right", right)):
                for field in ("raw_response", "normalized_answer", "oracle_equivalence_class"):
                    row[f"{side}_{field}"] = votes[vid][field]
                row[f"{side}_cluster"] = membership.get(vid)
            pair_rows.append(row)
        scenario_rows.append(dict(
            scenario_id=sid, vote_count=len(votes), cluster_count=len(scenario["clusters"]),
            consensus=scenario["consensus"], total_pairs=len(all_pairs),
            eligible_pairs=len(all_pairs) - len(scenario["excluded_pairs"]),
            false_merge=scenario["false_merge_count"],
            false_split=scenario["false_split_count"],
            excluded_pairs=len(scenario["excluded_pairs"]),
            no_finding=len(all_pairs) - len(kinds), review_status="not_reviewed"))
    return {"votes": pd.DataFrame(vote_rows), "clusters": pd.DataFrame(cluster_rows),
            "pairs": pd.DataFrame(pair_rows), "scenarios": pd.DataFrame(scenario_rows)}


def filter_pairs(frame, *, scenario_id=None, finding_kind=None):
    """None means all; unknown/empty-string selectors yield an empty copy."""
    mask = pd.Series(True, index=frame.index)
    if scenario_id is not None:
        mask &= frame["scenario_id"].eq(scenario_id)
    if finding_kind is not None:
        mask &= frame["finding_kind"].eq(finding_kind)
    return frame.loc[mask].copy(deep=True)


def plot_pair_counts(scenarios):
    """Stack all candidate pairs, explicitly retaining excluded denominators."""
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator

    fig, ax = plt.subplots(figsize=(11, 6.8))
    x = list(range(len(scenarios)))
    bottom = [0] * len(scenarios)
    colors = ("#cc6677", "#ddaa33", "#999999", "#4477aa")
    for kind, color in zip(PAIR_KINDS, colors):
        counts = scenarios[kind].tolist()
        ax.bar(x, counts, bottom=bottom, label=kind, color=color)
        bottom = [a + b for a, b in zip(bottom, counts)]
    for position, row in enumerate(scenarios.itertuples()):
        ax.text(position, row.total_pairs + .06,
                f"N={row.total_pairs}\nE={row.eligible_pairs}", ha="center", fontsize=9)
    ax.set_xticks(x, scenarios["scenario_id"], rotation=25, ha="right")
    ax.set_xlabel("Fixture scenario (scenario-local equivalence)")
    ax.set_ylabel("Number of unordered vote pairs (pairs)")
    ax.set_title("Normalization diagnostics — all candidate pairs per scenario\n"
                 "N = all pairs; E = eligible pairs (both answers non-null)")
    ax.set_ylim(0, max(scenarios["total_pairs"], default=0) + 1)
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    ax.legend(title="Harness pair membership", loc="upper center",
              bbox_to_anchor=(.5, -.34), ncol=4)
    ax.grid(axis="y", alpha=.2)
    ax.set_axisbelow(True)
    fig.tight_layout()
    return fig, ax
