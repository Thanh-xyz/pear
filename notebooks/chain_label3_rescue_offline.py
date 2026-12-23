"""Synthetic fixture and presentation adapter; evaluation belongs to eval helpers."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd

from eval.chain_comparison import compare_chain_logs
from eval.chain_strata import summarize_chain_strata
from src.reporting import new_report_run

SEED = 139
DEFAULT_SPLIT = "synthetic-val"
DEFAULT_MODE = "full"
LEFT, RIGHT = "C0", "C2-mix"


def strict_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2,
                      allow_nan=False) + "\n"


def make_fixture():
    """Two synthetic splits × two modes; no real held-out IDs or grades."""
    records = []
    for split in (DEFAULT_SPLIT, "synthetic-test"):
        for mode in ("full", "hint"):
            for identity, label, a, b in [
                ("both", 3, True, True), ("lost", 3, True, False),
                ("rescued", 3, False, True), ("wrong", 3, False, False),
                ("error", 3, None, True), ("unknown", 3, None, False),
                ("label2", 2, False, True), ("missing-label", None, False, True),
                ("partial-label", 3, False, True),
                ("left-only", 3, True, None), ("right-only", 3, None, True),
            ]:
                for config, correct in ((LEFT, a), (RIGHT, b)):
                    if (identity == "left-only" and config == RIGHT or
                            identity == "right-only" and config == LEFT):
                        continue
                    row = dict(split=split, mode=mode, id=identity, config=config,
                               correct=correct, final_text="synthetic response",
                               review_status="not_reviewed")
                    if label is not None and not (identity == "partial-label" and config == LEFT):
                        row["label"] = label
                    if identity == "error" and config == LEFT:
                        row.update(error="synthetic failure", final_text=None)
                    records.append(row)
    return records


def analyze(records, *, split=DEFAULT_SPLIT, mode=DEFAULT_MODE):
    # Validate all records first. Select ONE exact scope before paired comparison.
    strata = summarize_chain_strata(records)
    scoped = [r for r in records if r["split"] == split and
              r.get("tutor_mode", r.get("mode")) == mode]
    comparison = compare_chain_logs(scoped, left_config=LEFT, right_config=RIGHT)
    pairs = pd.DataFrame(comparison["pairs"])
    columns = ["split", "id", "mode", "left_label", "right_label",
               "left_correct", "right_correct", "status", "outcome"]
    pairs = pairs.reindex(columns=columns)
    label3 = pairs.loc[pairs.left_label.eq(3) & pairs.right_label.eq(3)].copy()
    rescues = label3.loc[label3.outcome.isin(["right_only_correct", "left_only_correct"])].copy()
    rescues["review_status"] = "not_reviewed"
    unmatched = pd.DataFrame([
        dict(**identity, side=side, review_status="not_reviewed")
        for side in ("left_only", "right_only") for identity in comparison[side]
    ], columns=["split", "id", "mode", "side", "review_status"])
    coverage_keys = ["n_matched", "n_pair_graded", "n_error", "n_unknown"]
    coverage = pd.DataFrame([
        dict(group="all matched labels", **{k: comparison[k] for k in coverage_keys}),
        dict(group="both explicit label=3", **{k: comparison["label3"][k] for k in coverage_keys}),
    ])
    return dict(split=split, mode=mode, strata=strata, comparison=comparison,
                pairs=pairs, label3=label3, rescues=rescues, unmatched=unmatched,
                coverage=coverage)


def save_analysis(records, result, art: Path, root: Path):
    art.mkdir(parents=True, exist_ok=True)
    fixture_text = strict_json(dict(synthetic=True, seed=SEED, records=records))
    (art / "fixture.json").write_text(fixture_text)
    provenance = dict(seed=SEED, synthetic=True, review_status="not_reviewed",
                      fixture_sha256=hashlib.sha256(fixture_text.encode()).hexdigest(),
                      helper_sha256={p: hashlib.sha256((root / p).read_bytes()).hexdigest()
                                     for p in ("eval/chain_comparison.py", "eval/chain_strata.py",
                                               "eval/chain_eval.py")})
    (art / "provenance.json").write_text(strict_json(provenance))
    (art / "comparison.json").write_text(strict_json(result["comparison"]))
    (art / "strata.json").write_text(strict_json(result["strata"]))
    for name in ("pairs", "label3", "rescues", "unmatched", "coverage"):
        result[name].to_csv(art / f"{name}.csv", index=False, na_rep="NA")
    return provenance


def plot_transitions(result, art):
    import matplotlib.pyplot as plt

    stats = result["comparison"]["label3"]
    keys = ["both_correct", "left_only_correct", "right_only_correct", "both_wrong"]
    fig, ax = plt.subplots(figsize=(10, 5))
    bars = ax.bar(["correct → correct", "correct → wrong\n(lost)",
                   "wrong → correct\n(rescued)", "wrong → wrong"],
                  [stats[k] for k in keys], label=f"{LEFT} → {RIGHT}: graded label-3 pairs")
    ax.bar_label(bars, padding=3)
    ax.set_ylim(0, max(1, max(stats[k] for k in keys)) + 0.7)
    ax.set_ylabel("Number of paired IDs (count)")
    ax.set_xlabel(f"Correctness transition · {result['split']} / {result['mode']}")
    ax.set_title(f"Synthetic only · graded n={stats['n_pair_graded']} / explicit label-3 matched N={stats['n_matched']}\n"
                 f"Excluded from transitions: error={stats['n_error']}, unknown={stats['n_unknown']}")
    ax.legend(loc="upper center", fontsize=8)
    fig.tight_layout()
    path = art / "label3_transitions.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def write_report(result, provenance, art):
    run = new_report_run("ap139-label3-rescue", root=art)
    stats = result["comparison"]["label3"]
    path = art / f"{run.run_id}-report.md"
    path.write_text(f"""# AP139 — label-3 paired rescues (synthetic only)

Run {run.run_id}; seed {SEED}. Scope: {result['split']} / {result['mode']}, {LEFT} → {RIGHT}.
Fixture SHA-256: `{provenance['fixture_sha256']}`. Helper hashes: provenance.json.
Fixture: 80 rows, two synthetic splits and two modes, all not_reviewed.
Per scope: 9 matched, 7 graded, 1 error, 1 unknown; one unmatched per side.
Both-explicit-label-3 matched N={stats['n_matched']}; graded n={stats['n_pair_graded']};
incremental_right_rescues={stats['incremental_right_rescues']}; lost_left_rescues={stats['lost_left_rescues']}.
Each of four transitions has one ID. Two missing-label matched pairs excluded,
including one with label 3 on only the right. One explicit label-2 pair excluded.
Rates in comparison.json use n_pair_graded=4: left/right rescue rate 2/4;
incremental and lost counts each 1 (1/4 graded, or descriptive 1/6 whole matched group).
Whole group N=6 includes error and unknown but excludes unmatched and label-missing pairs.
It is NOT the union of IDs with label 3 on either side; unmatched cannot establish both labels.
Missing correctness is unknown, not wrong; error takes precedence. Missing labels are never inferred.
Strata rescue_rate uses per-config label3_total, not the paired denominator: do not conflate them.

Artifacts: fixture/provenance/comparison/strata JSON, five CSV tables, transition PNG.
Notebook imports existing compare_chain_logs and summarize_chain_strata; no evaluator changes,
no CI or Verify/retry duplication, no live API, chain execution, or real test use.
Only synthetic offline analysis is completed; real val execution/grading and week-6 test remain open.
This is not evidence of real improvement. See verification.txt for executed checks.
""")
    return path
