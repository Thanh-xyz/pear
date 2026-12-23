"""AP715 presentation harness: reuse AP119 fixtures, execute the real run_chain.

No chain rules are reimplemented here. The existing AP119 test module supplies
only synthetic fixtures and its recording fake; pytest is an offline dependency.
"""
from copy import deepcopy
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import runpy
from unittest.mock import patch

import pandas as pd

from src.chains.chain import run_chain

ROOT = Path(__file__).resolve().parents[1]
CASES = ("retry_success", "verify_error", "exhausted", "hint_to_full")
FIELDS = ("input_tokens", "output_tokens", "thinking_tokens", "cost_usd", "latency_s")
SENTINEL = "AP119_A_"


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def forbidden(*args, **kwargs):
    raise AssertionError("AP715: default client/network forbidden")


def reconcile(after, fresh):
    """Compare complete per-invocation results and exact call ledger, not A+B."""
    return dict(result_equal=after["result"] == fresh["result"],
                ledger_equal=after["calls"] == fresh["calls"],
                sentinel_absent=SENTINEL not in json.dumps(after, ensure_ascii=False))


def run_example():
    fixture_path = ROOT / "tests/test_chain_invocation_isolation.py"
    fx = runpy.run_path(str(fixture_path))
    runs, checks, negatives, fixtures = [], [], [], []
    # Patches are scoped and restored even after a failing assertion.
    with patch("src.chains.chain._default_client_factory", forbidden), \
         patch("socket.socket.connect", forbidden), \
         patch("socket.socket.connect_ex", forbidden), \
         patch("socket.getaddrinfo", forbidden):
        for case in CASES:
            for meter in fx["METERS"]:
                pair = case + "/" + meter
                client = fx["RecordingClient"]()
                options, a_rows, passed, loops, error = fx["first_invocation"](case)
                b_options = dict(config="C3", tutor_mode="full", max_verify_retries=2,
                                 solve_tier="local", aux_tier="pro")
                b_rows = fx["verified"]("AP119_B", retry=True, meter=meter)
                fixtures.append(dict(pair=pair, A=a_rows, A_options=options,
                                     B=b_rows, B_options=b_options))

                def invoke(owner, invocation, rows, question, opts):
                    owner.start(invocation, rows)
                    result = run_chain(question, client_factory=owner.factory, **opts)
                    assert not owner.pending, "Unused fixture responses"
                    calls = [dict(tier=tier, prompt=prompt)
                             for tier, prompt in owner.calls[invocation]]
                    assert result.total_calls == len(calls) == len(result.traces)
                    return dict(pair=pair, invocation=invocation, result=result.to_dict(), calls=calls)

                a = invoke(client, "A", a_rows, "AP119_A_QUESTION: 1+1?", options)
                assert a["result"]["verify_passed"] is passed
                assert a["result"]["verify_loops"] == loops
                assert a["result"]["traces"][-1]["error"] == error
                a_snapshot, a_calls = deepcopy(a), deepcopy(client.calls["A"])
                b = invoke(client, "B_after_A", b_rows, "AP119_B_QUESTION: 3+4?", b_options)
                fresh = invoke(fx["RecordingClient"](), "B_fresh", b_rows,
                               "AP119_B_QUESTION: 3+4?", b_options)
                assert a == a_snapshot and client.calls["A"] == a_calls
                check = reconcile(b, fresh)
                checks.append(dict(pair=pair, **check, A_unchanged=True))
                assert all(check.values()), (pair, check)
                # Mutate only a deep copy of the B ledger; never production results.
                poisoned = deepcopy(b)
                poisoned["calls"][0]["prompt"] += "\n" + SENTINEL + "INJECTED"
                negative = reconcile(poisoned, fresh)
                assert negative["result_equal"] and not negative["ledger_equal"]
                assert not negative["sentinel_absent"]
                negatives.append(dict(pair=pair, **negative, detected=True))
                assert reconcile(b, fresh) == check
                runs.extend((a, b, fresh))
    return dict(runs=runs, checks=checks, negatives=negatives,
                fixture_sha256=digest(fixtures), seed=715,
                fixture_source_sha256=sha256(fixture_path.read_bytes()).hexdigest(),
                chain_sha256=sha256((ROOT / "src/chains/chain.py").read_bytes()).hexdigest(),
                synthetic=True, review_status="not_reviewed")


def visible(value):
    return "unknown" if value is None else value


def build_view(payload=None):
    payload = run_example() if payload is None else payload
    ledger, summary, prompts = [], [], []
    for run in payload["runs"]:
        result = run["result"]
        base = dict(pair=run["pair"], invocation=run["invocation"],
                    synthetic=True, review_status="not_reviewed")
        summary.append(dict(**base, config=result["config"], tutor_mode=visible(result["tutor_mode"]),
                            calls=result["total_calls"], verify_passed=visible(result["verify_passed"]),
                            verify_loops=result["verify_loops"],
                            **{key: visible(result[key]) for key in FIELDS}))
        assert len(run["calls"]) == len(result["traces"])
        for n, (call, trace) in enumerate(zip(run["calls"], result["traces"]), 1):
            assert call["tier"] == trace["tier"]
            prompt = call["prompt"]
            ledger.append(dict(**base, call=n, step=trace["step"], attempt=trace["attempt"],
                               tier=call["tier"], prompt_sha256=sha256(prompt.encode()).hexdigest(),
                               A_sentinel_count=prompt.count(SENTINEL),
                               verify_passed=visible(result["verify_passed"]),
                               error=visible(trace["error"]),
                               **{key: visible(trace[key]) for key in FIELDS}))
            label = f'{run["pair"]} / {run["invocation"]} / {trace["step"]} {trace["attempt"]}'
            prompts.append("<details><summary>" + escape(label) + "</summary><pre>"
                           + escape(prompt) + "</pre></details>")
    return dict(payload=payload, ledger=pd.DataFrame(ledger, dtype=object),
                summary=pd.DataFrame(summary, dtype=object),
                checks=pd.DataFrame(payload["checks"]), negatives=pd.DataFrame(payload["negatives"]),
                prompts_html="\n".join(prompts))
