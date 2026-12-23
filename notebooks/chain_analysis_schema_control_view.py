"""AP491 synthetic gate controls; production run_chain is the only gate engine."""
from copy import deepcopy
from contextlib import contextmanager
import hashlib
import json
import socket
from unittest.mock import patch

import pandas as pd

from src.chains.chain import run_chain

SEED = 491
QUESTION = r"Giải $\frac{x}{2}=1$."
PLAN = {"dang_bai": r"phương trình $\frac{x}{2}=1$",
        "kien_thuc": [r"$\frac{a}{b}$"], "ke_hoach": [r"Nhân hai vế với $2$: $x=2$."]}
SOLUTION = "Nhân hai vế với 2. Đáp án: 2"
LIMITATION = ("Designed synthetic controls, not model evaluation or human review. "
              "Schema validity does not certify semantic correctness; verify_passed is not correctness. "
              "All real-model quality/usage/cost/latency metrics are unknown.")


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def fixture():
    """Labels are authored control design, never inferred from a verdict."""
    wrong = {**deepcopy(PLAN), "ke_hoach": ["Trừ 2 ở hai vế rồi kết luận x=0."]}
    missing = {k: deepcopy(v) for k, v in PLAN.items() if k != "ke_hoach"}
    accept = '{"hop_le":true,"loi":""}'
    reject = '{"hop_le":false,"loi":"Kiểm tra lại phép nhân."}'
    cases = []
    for name, analysis in [("missing_field", missing),
                           ("wrong_type", {**PLAN, "kien_thuc": "phép nhân"}),
                           ("whitespace", {**PLAN, "ke_hoach": ["   "]})]:
        cases.append(dict(id=name, plan_design="not_applicable", schema_expected=False,
                          tape=[encode(analysis)], retries=0))
    for name, analysis, design, verdicts, retries in [
        ("valid_accept", PLAN, "correct_by_fixture_design", [accept], 0),
        ("wrong_plan_accept", wrong, "wrong_by_fixture_design", [accept], 0),
        ("same_solution_reject", PLAN, "correct_by_fixture_design", [reject], 0),
        ("same_solution_bad_json", PLAN, "correct_by_fixture_design", ['{"hop_le":'], 1),
        ("reject_then_accept", PLAN, "correct_by_fixture_design", [reject, accept], 1),
    ]:
        tape = [encode(analysis)]
        for verdict in verdicts:
            tape.extend([SOLUTION, verdict])
        cases.append(dict(id=name, plan_design=design, schema_expected=True,
                          tape=tape, retries=retries))
    return dict(version="AP491-v1", seed=SEED, question=QUESTION,
                configs=["C2", "C2-mix"], cases=cases,
                review_status="not_reviewed", model_quality="unknown")


def fixture_hash(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


@contextmanager
def offline_guard():
    def deny(*args, **kwargs):
        raise AssertionError("AP491 forbids network and default client")
    with patch("src.chains.chain._default_client_factory", deny), \
            patch.object(socket.socket, "connect", deny), \
            patch.object(socket.socket, "connect_ex", deny), \
            patch.object(socket, "create_connection", deny), \
            patch.object(socket, "getaddrinfo", deny):
        yield


class TapeClient:
    """Explicit response tape; no model, arithmetic solver or correctness oracle."""
    def __init__(self, tape):
        self.tape = list(tape)
        self.calls = []
        self.tier = None

    def __call__(self, tier):
        self.tier = tier
        return self

    def generate(self, prompt):
        index = len(self.calls)
        if index >= len(self.tape):
            raise AssertionError("response tape exhausted")
        text = self.tape[index]
        self.calls.append(dict(tier=self.tier, prompt=prompt, text=text))
        return {"text": text}  # real telemetry deliberately unknown


def run_controls():
    spec = fixture()
    rows, traces, records = [], [], []
    with offline_guard():
        for config in spec["configs"]:
            for case in spec["cases"]:
                client = TapeClient(case["tape"])
                result = run_chain(spec["question"], config=config,
                                   max_verify_retries=case["retries"], client_factory=client)
                assert result.total_calls == len(client.calls) == len(case["tape"])
                assert result.total_calls == len(result.traces)
                assert result.verify_loops == sum(t.step == "verify" for t in result.traces)
                for call, trace in zip(client.calls, result.traces):
                    assert (call["text"], call["tier"]) == (trace.text, trace.tier)
                    assert trace.tier == ("flash" if config.endswith("mix") and trace.step != "solve" else "pro")
                    if trace.step == "solve":
                        assert case["tape"][0] in call["prompt"]
                    if trace.step == "verify":
                        assert SOLUTION in call["prompt"]
                if case["id"] == "reject_then_accept":
                    assert "Kiểm tra lại phép nhân." in client.calls[3]["prompt"]
                schema_valid = result.traces[0].parsed_json is not None
                assert schema_valid == case["schema_expected"]
                if not schema_valid:
                    assert result.traces[0].error == "analyze_invalid_schema"
                    assert result.solved_text is None
                stop = ("analyze_invalid_schema" if not schema_valid else
                        "verify_accepted" if result.verify_passed is True else
                        "verify_rejected_budget" if result.verify_passed is False else "verify_unknown")
                key = dict(case_id=case["id"], config=config)
                rows.append(dict(**key, schema_valid=schema_valid,
                                 plan_design=case["plan_design"], verify_passed=result.verify_passed,
                                 stop=stop, calls=result.total_calls, verify_loops=result.verify_loops,
                                 solved_text=result.solved_text, review_status="not_reviewed",
                                 model_quality="unknown"))
                for call, trace in zip(client.calls, result.traces):
                    traces.append(dict(**key, **vars(trace), prompt=call["prompt"]))
                records.append(dict(**key, result=result.to_dict(), calls=client.calls))
    return dict(spec=spec, fixture_sha256=fixture_hash(spec), rows=pd.DataFrame(rows),
                traces=pd.DataFrame(traces), records=records)


def select(table, *, case_id=None, config=None, step=None, stop=None):
    selected = table.copy()
    for column, value in dict(case_id=case_id, config=config, step=step, stop=stop).items():
        if value is not None:
            selected = selected.loc[selected[column] == value]
    return selected


def plot_stops(rows):
    import matplotlib.pyplot as plt
    counts = pd.crosstab(rows["stop"], rows["config"]).reindex(
        ["analyze_invalid_schema", "verify_accepted", "verify_rejected_budget", "verify_unknown"], fill_value=0)
    ax = counts.plot.bar(figsize=(10, 5), rot=15)
    ax.set_ylim(bottom=0)
    ax.set_xlabel("Observed stopping gate (production trace)")
    ax.set_ylabel("Synthetic runs (count)")
    ax.set_title(f"AP491 stopping gates; denominator = {len(rows)} runs, 8 per config")
    ax.legend(title="Chain configuration")
    ax.figure.tight_layout()
    return ax.figure
