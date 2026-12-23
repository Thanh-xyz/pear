"""AP470: exact, offline repeated-acceptance witness using production C2 traces.

No sampling, prices, model calls, or changes to deployed retry configuration.
"""
from fractions import Fraction
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from src.chains.chain import run_chain
from eval.chain_retry_trajectories import summarize_chain_retry_trajectories

P = Fraction(1, 4)
QUESTION = "Synthetic: 1 + 1 = ?"
# Scoring is independent of the verifier tape and never uses Verify as gold.
GOLD = "2"
SOLVES = ("3", "4", "5")
ANALYSIS = {"dang_bai": "cộng", "kien_thuc": ["cộng số"], "ke_hoach": ["tính tổng"]}
INDEPENDENT = tuple((bits, P ** sum(bits) * (1-P) ** (3-sum(bits)))
                    for bits in product((False, True), repeat=3))
CORRELATED = (((False, False, False), 1-P), ((True, True, True), P))
TAPES = (("independent", INDEPENDENT), ("fully_correlated", CORRELATED))


def forbidden(*args, **kwargs):
    raise AssertionError("AP470 offline: network/default model client forbidden")


class TapeClient:
    """Finite precommitted response tape; run_chain alone controls stopping."""
    def __init__(self, verdicts):
        self.responses = [json.dumps(ANALYSIS, ensure_ascii=False)]
        for solution, verdict in zip(SOLVES, verdicts):
            self.responses += [solution, json.dumps({"hop_le": verdict, "loi": "synthetic verdict"})]
        self.calls = 0

    def generate(self, prompt):
        if self.calls >= len(self.responses):
            raise AssertionError("Response tape exhausted")
        text = self.responses[self.calls]
        self.calls += 1
        return {"text": text}  # Usage, cost and latency intentionally unknown.


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def build_view():
    runs, tape_rows, summaries, histogram = [], [], [], []
    with patch("socket.socket.connect", forbidden), patch("socket.socket.connect_ex", forbidden), \
         patch("socket.getaddrinfo", forbidden), patch("socket.create_connection", forbidden), \
         patch("src.chains.chain._default_client_factory", forbidden):
        for arm, tapes in TAPES:
            for bits, weight in tapes:
                tape_id = "".join(str(int(b)) for b in bits)
                tape_rows.append(dict(arm=arm, tape_id=tape_id, verdicts=list(bits),
                                      weight_exact=str(weight), weight=float(weight)))
                for m in (1, 2, 3):
                    client = TapeClient(bits)
                    result = run_chain(QUESTION, config="C2", max_verify_retries=m-1,
                                       client_factory=lambda tier: client).to_dict()
                    record = {**result, "id": f"{arm}-{tape_id}-m{m}", "split": "synthetic"}
                    diagnostic = summarize_chain_retry_trajectories([record])["trajectories"][0]
                    solves = [t for t in result["traces"] if t["step"] == "solve"]
                    verifies = [t for t in result["traces"] if t["step"] == "verify"]
                    correct = result["solved_text"] == GOLD
                    accepted = result["verify_passed"] is True
                    assert all(t["text"] != GOLD for t in solves)
                    assert all(t["error"] is None for t in result["traces"])
                    assert not diagnostic["findings"]
                    runs.append(dict(arm=arm, tape_id=tape_id, max_verify_checks=m,
                                     max_verify_retries=m-1, weight_exact=str(weight), weight=float(weight),
                                     n_checks=len(verifies), n_calls=client.calls,
                                     accepted=accepted, correct=correct,
                                     false_acceptance=accepted and not correct,
                                     positive_checks=sum(t["parsed_json"]["hop_le"] for t in verifies),
                                     review_status="not_reviewed", terminal=diagnostic["terminal"],
                                     result=result))
    for arm, tapes in TAPES:
        for m in (1, 2, 3):
            group = [r for r in runs if r["arm"] == arm and r["max_verify_checks"] == m]
            def weighted(key):
                return sum((Fraction(r["weight_exact"]) * r[key] for r in group), Fraction(0))
            acceptance, checks = weighted("accepted"), weighted("n_checks")
            summaries.append(dict(arm=arm, max_verify_checks=m, max_verify_retries=m-1,
                enumerated_tapes=len(group), chain_weight=float(sum(w for _, w in tapes)),
                expected_checks_per_chain=float(checks), expected_calls_per_chain=float(weighted("n_calls")),
                acceptance=float(acceptance), correctness=float(weighted("correct")),
                false_acceptance=float(weighted("false_acceptance")), acceptance_exact=str(acceptance),
                marginal_fp_per_potential_check=float(P),
                fp_per_realized_check=float(weighted("positive_checks")/checks),
                independent_formula=float(1-(1-P)**m) if arm == "independent" else None))
            for n in range(1, m+1):
                mass = sum((Fraction(r["weight_exact"]) for r in group if r["n_checks"] == n), Fraction(0))
                histogram.append(dict(arm=arm, max_verify_checks=m, n_checks=n, chain_probability=float(mass)))
    return {"runs": runs, "tapes": pd.DataFrame(tape_rows), "summary": pd.DataFrame(summaries),
            "histogram": pd.DataFrame(histogram),
            "rows": pd.DataFrame([{k:v for k,v in r.items() if k != "result"} for r in runs])}


def provenance(root):
    paths = ("src/chains/chain.py", "eval/chain_retry_trajectories.py",
             "notebooks/verify_repeated_acceptance_view.py")
    return dict(task_id="AP470", synthetic=True, seed=None,
                seed_note="Exact enumeration; no random sampling", review_status="not_reviewed",
                cost_usd=None, latency_s=None,
                tape_sha256=fingerprint([(a, [(b, str(w)) for b,w in ts]) for a,ts in TAPES]),
                oracle_sha256=fingerprint({"question": QUESTION, "gold": GOLD, "solves": SOLVES}),
                source_sha256={p:sha256((Path(root)/p).read_bytes()).hexdigest() for p in paths})


def filter_runs(view, arm=None, max_verify_checks=None, tape_id=None):
    """Filter cached rows only; never trigger additional inference."""
    rows = view["rows"].copy(deep=True)
    for key, value in (("arm", arm), ("max_verify_checks", max_verify_checks), ("tape_id", tape_id)):
        if value is not None:
            rows = rows[rows[key] == value]
    return rows


def plot_view(view):
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), constrained_layout=True)
    for arm, group in view["summary"].groupby("arm"):
        axes[0].plot(group.max_verify_checks, group.false_acceptance, "o-", label=arm)
        group = view["histogram"].query("max_verify_checks == 3 and arm == @arm")
        offset = -.16 if arm == "independent" else .16
        axes[1].bar(group.n_checks+offset, group.chain_probability, width=.32, label=arm)
    axes[0].axhline(float(P), linestyle="--", color="gray", label="Potential-check marginal FP = 0.25")
    axes[0].set(title="Synthetic: all Solve answers wrong", xlabel="Max Verify checks m (retries = m - 1)",
                ylabel="False acceptance probability / initial chain weight 1")
    axes[1].set(title="Synthetic stopping histogram: m=3", xlabel="Realized Verify checks / chain",
                ylabel="Probability mass / initial chain weight 1")
    for ax in axes:
        ax.set(xticks=[1, 2, 3], ylim=(0, 1))
        ax.legend(fontsize=8)
    return fig, axes
