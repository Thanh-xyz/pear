"""AP411: locked synthetic fixtures and views; accounting stays in run_chain.

The declared ledger includes hidden provider retries, while StepTrace describes
chain calls. These are deliberately different granularities, not additive costs.
"""
from __future__ import annotations

from contextlib import ExitStack
from copy import deepcopy
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd

from src.chains.chain import run_chain

SEED = 411  # No random sampling: fixed schedules, seed recorded for provenance.
QUESTION = "Tính 1 + 1."
TOKENS = ("input_tokens", "output_tokens", "thinking_tokens")
ANALYSIS = '{"dang_bai":"cộng","kien_thuc":["cộng"],"ke_hoach":["tính"]}'


@dataclass
class Scenario:
    case: str
    config: str
    schedule: list[tuple[str, int]]
    responses: list[dict]
    ledger: list[dict]
    expected_traces: list[dict]


def _fixture(config, mode="full", step=None, retry=False):
    if config in ("C0", "C1"):
        schedule = [("solve_zero_shot" if config == "C0" else "solve_cot", 1)]
        texts = ["Đáp án: 2"]
    else:
        schedule = [("analyze", 1), ("solve", 1), ("verify", 1)]
        texts = [ANALYSIS, "Đáp án: 2", '{"hop_le":true}']
        if retry:
            texts[1:3] = ["Đáp án: 3", '{"hop_le":false,"loi":"sửa tổng"}']
            schedule += [("solve", 2), ("verify", 2)]
            texts += ["Đáp án: 2", '{"hop_le":true}']
    case = f"{config}/{mode}" + (f"/{step}" if step else "")
    responses, ledger, expected = [], [], []
    for i, ((name, attempt), text) in enumerate(zip(schedule, texts)):
        cents = 0 if mode == "zero" else i + 1
        reply = dict(text=text, input_tokens=7, output_tokens=3,
                     thinking_tokens=0, cost_usd=cents / 100, latency_s=0.5)
        expected_row = dict(step=name, attempt=attempt, cost_usd=cents / 100,
                            input_tokens=7, output_tokens=3, thinking_tokens=0)
        row = dict(case=case, config=config, step=name, attempt=attempt,
                   provider_attempt="current", declared_cost_cents=cents)
        affected = (mode not in ("full", "zero", "retry_full")
                    and name == (step or schedule[0][0]) and attempt == 1)
        if affected:
            if mode in ("cost_missing", "retry_first_cost_missing"):
                reply.pop("cost_usd")
                row["declared_cost_cents"] = None
                expected_row["cost_usd"] = None
            elif mode in ("usage_missing", "retry_first_usage_missing"):
                # Deliberate zero placeholders MUST NOT imply free generation.
                reply.update(input_tokens=0, output_tokens=0, thinking_tokens=0,
                             cost_usd=0, extra={"usage_missing": True})
                row["declared_cost_cents"] = None
                expected_row.update({k: None for k in (*TOKENS, "cost_usd")})
            elif mode == "prior_provider_unknown":
                reply["extra"] = {"prior_attempt_usage_unknown": True}
                expected_row["cost_usd"] = None
                ledger.append(dict(row, provider_attempt="prior_hidden",
                                   declared_cost_cents=None))
            else:
                raise ValueError(mode)
        ledger.append(row)
        responses.append(reply)
        expected.append(expected_row)
    return Scenario(case, config, schedule, responses, ledger, expected)


def fixtures():
    """22 locked cases: no downloaded examples, prices or model inference."""
    cases = [_fixture(c, mode) for c in ("C0", "C1", "C2")
             for mode in ("full", "zero")]
    cases += [_fixture(c, mode) for c in ("C0", "C1")
              for mode in ("cost_missing", "usage_missing", "prior_provider_unknown")]
    cases += [_fixture("C2", mode, step) for step in ("analyze", "solve", "verify")
              for mode in ("cost_missing", "usage_missing")]
    cases += [_fixture("C2", mode, "solve", retry=True) for mode in
              ("retry_full", "retry_first_cost_missing", "retry_first_usage_missing",
               "prior_provider_unknown")]
    return cases


def fixture_sha256(cases):
    payload = json.dumps([asdict(c) for c in cases], sort_keys=True,
                         ensure_ascii=False, allow_nan=False).encode()
    return hashlib.sha256(payload).hexdigest()


def execute_cases(cases):
    """Execute the real runner with injected clients and fail-closed network guards."""
    results = {}
    forbidden = Mock(side_effect=AssertionError("AP411: network/default client forbidden"))
    with ExitStack() as stack:
        for target in ("src.chains.chain._default_client_factory",
                       "socket.socket.connect", "socket.socket.connect_ex",
                       "socket.getaddrinfo", "socket.create_connection"):
            stack.enter_context(patch(target, forbidden))
        for case in cases:
            client = Mock()
            client.generate.side_effect = deepcopy(case.responses)
            factory = Mock(return_value=client)
            result = run_chain(QUESTION, config=case.config, client_factory=factory,
                               max_verify_retries=1)
            assert client.generate.call_count == len(case.schedule)
            assert factory.call_count == len(case.schedule)
            assert [(t.step, t.attempt) for t in result.traces] == case.schedule
            assert result.final_text == "Đáp án: 2"
            results[case.case] = result
        forbidden.assert_not_called()
    return results


def tables(cases, results):
    """Presentation only: subtotal is explicitly NOT the production total."""
    rows, summaries = [], []
    for case in cases:
        result = results[case.case]
        for trace in result.traces:
            row = asdict(trace)
            rows.append(dict(case=case.case, config=case.config, step=trace.step,
                             attempt=trace.attempt, tier=trace.tier,
                             **{k: row[k] for k in (*TOKENS, "cost_usd")},
                             cost_state="unknown" if trace.cost_usd is None else "known",
                             usage_state="unknown" if any(row[k] is None for k in TOKENS) else "known",
                             basis="synthetic/declared", review_status="not_reviewed"))
        known = [t.cost_usd for t in result.traces if t.cost_usd is not None]
        summaries.append(dict(case=case.case, config=case.config, calls=result.total_calls,
                              verify_loops=result.verify_loops,
                              known_cost_calls=len(known), unknown_cost_calls=result.total_calls-len(known),
                              trace_known_subtotal_usd=sum(known) if known else None,
                              total_usd=result.cost_usd,
                              total_state="unknown" if result.cost_usd is None else "known",
                              **{k: getattr(result, k) for k in TOKENS},
                              basis="synthetic/declared", review_status="not_reviewed"))
    trace_df, summary_df = pd.DataFrame(rows), pd.DataFrame(summaries)
    for frame in (trace_df, summary_df):
        for key in TOKENS:
            frame[key] = pd.array(frame[key], dtype="Int64")
    trace_df["cost_usd"] = pd.array(trace_df.cost_usd, dtype="Float64")
    for key in ("trace_known_subtotal_usd", "total_usd"):
        summary_df[key] = pd.array(summary_df[key], dtype="Float64")
    ledger_df = pd.DataFrame([row for case in cases for row in case.ledger])
    ledger_df["declared_cost_cents"] = pd.array(ledger_df.declared_cost_cents, dtype="Int64")
    return trace_df, summary_df, ledger_df


def plot_accounting(summary):
    """Unknown totals have no numerical mark; zero totals are valid diamonds."""
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    fig, (money, count) = plt.subplots(1, 2, figsize=(17, 11), sharey=True,
                                     gridspec_kw={"width_ratios": [1.5, 1]})
    for i, row in enumerate(summary.itertuples()):
        if pd.notna(row.trace_known_subtotal_usd):
            money.barh(i, row.trace_known_subtotal_usd, color="#80b1d3")
        if pd.notna(row.total_usd):
            money.plot(row.total_usd, i, "D", color="#174b2c", markersize=6)
        else:
            money.text(0.164, i, "total unknown", va="center", fontsize=8)
        count.barh(i, row.known_cost_calls, color="#80b1d3")
        count.barh(i, row.unknown_cost_calls, left=row.known_cost_calls, color="#fb8072")
        count.text(row.calls + .08, i, f"{row.known_cost_calls}/{row.calls}", va="center", fontsize=8)
    money.set_yticks(range(len(summary)), summary.case)
    money.invert_yaxis()
    money.set_xlim(0, .23)
    count.set_xlim(0, 6.4)
    count.set_xticks(range(7))
    money.set_xlabel("USD per fixture (synthetic/declared; NOT provider prices)")
    count.set_xlabel("Chain calls per fixture; label = known/all calls")
    money.set_ylabel("Locked fixture / configuration (n=22 fixtures)")
    money.set_title("Trace known subtotal is not a total")
    count.set_title("Cost completeness; hidden retries are not extra chain calls")
    money.legend(handles=[Patch(color="#80b1d3", label="Trace known subtotal (if any)"),
                          Line2D([], [], color="#174b2c", marker="D", linestyle="None", label="Complete total only")],
                 loc="lower right", fontsize=8)
    count.legend(handles=[Patch(color="#80b1d3", label="Known cost"),
                          Patch(color="#fb8072", label="Unknown cost")], loc="lower right", fontsize=8)
    fig.suptitle("AP411 · Offline accounting · Unknown is not free", fontsize=14)
    fig.tight_layout()
    return fig


def source_hashes(root):
    paths = ["src/chains/chain.py", "notebooks/chain_unknown_usage_accounting_view.py",
             "tests/test_chain_unknown_usage_cost.py"]
    return {path: hashlib.sha256((Path(root) / path).read_bytes()).hexdigest() for path in paths}
