"""AP704 synthetic fixture runner; chain semantics remain in src.chains.chain."""
import hashlib
import json
import socket
from unittest.mock import patch

import pandas as pd

from src.chains import chain

SEED = 704  # deterministic enumeration, no sampling
STEPS = ("analyze", "solve", "verify", "tutor")
TEXTS = (
    '{"dang_bai":"cộng","kien_thuc":["cộng"],"ke_hoach":["tính"]}',
    "Đáp án: 2",
    '{"hop_le":true,"loi":""}',
    "Gợi ý: hãy cộng hai số 1.",
)
MODES = ("sensitive_string", "sensitive_object", "blank", "wrong_type", "transport")
# Constructed only in memory; never written to notebook output or result JSON.
SENTINEL = "AP704-private-" + "payload: do-not-export"
CASES = [dict(case_id=f"{c}:baseline", config=c, fault_step=None, mode="baseline")
         for c in ("C0", "C1", "C3")]
CASES += [dict(case_id=f"C3:{s}:{m}", config="C3", fault_step=s, mode=m)
          for s in STEPS for m in MODES]
CASES += [dict(case_id=f"C3:{s}:{m}", config="C3", fault_step=s, mode=m)
          for s in ("analyze", "verify") for m in ("malformed_json", "invalid_schema")]
CASES += [dict(case_id=f"{c}:{m}", config=c, fault_step=s, mode=m)
          for c, s in (("C0", "solve_zero_shot"), ("C1", "solve_cot"))
          for m in MODES[:-1]]
FIXTURE_HASH = hashlib.sha256(json.dumps(
    dict(seed=SEED, cases=CASES, texts=TEXTS), sort_keys=True,
    ensure_ascii=False).encode()).hexdigest()


def deny(*args, **kwargs):
    raise AssertionError("AP704: network/default client forbidden")


class LedgerClient:
    def __init__(self, case):
        self.case = case
        self.steps = STEPS if case["config"] == "C3" else (case["fault_step"] or (
            "solve_zero_shot" if case["config"] == "C0" else "solve_cot"),)
        self.ledger = []
        self.pending_tier = None

    def factory(self, tier):
        self.pending_tier = tier
        return self

    def generate(self, prompt):
        index = len(self.ledger)
        # Detect unexpected downstream attempts even if the engine catches it.
        step = self.steps[index] if index < len(self.steps) else "unexpected"
        self.ledger.append(dict(step=step, tier=self.pending_tier, call=index + 1))
        if step == "unexpected":
            raise AssertionError("Unexpected downstream call")
        text = TEXTS[index] if self.case["config"] == "C3" else TEXTS[1]
        reply = dict(text=text, input_tokens=7, output_tokens=3,
                     thinking_tokens=1, cost_usd=0.02, latency_s=0.5)
        if step == self.case["fault_step"]:
            mode = self.case["mode"]
            if mode == "sensitive_string":
                reply["error"] = SENTINEL
            elif mode == "sensitive_object":
                reply["error"] = {"message": SENTINEL}
            elif mode == "transport":
                raise RuntimeError(SENTINEL)
            elif mode == "blank":
                reply["text"] = " \t"
            elif mode == "wrong_type":
                reply["text"] = {"answer": 2}
            elif mode == "malformed_json":
                reply["text"] = "{broken"
            elif mode == "invalid_schema":
                reply["text"] = '{"unexpected":true}'
        return reply


def run_matrix():
    results, ledgers, rows = {}, {}, []
    with patch.object(chain, "_default_client_factory", deny), \
         patch.object(socket.socket, "connect", deny), \
         patch.object(socket, "create_connection", deny), \
         patch.object(socket, "getaddrinfo", deny):
        for case in CASES:
            client = LedgerClient(case)
            result = chain.run_chain("1+1", config=case["config"], tutor_mode="hint",
                                     max_verify_retries=2, client_factory=client.factory)
            encoded = json.dumps(result.to_dict(), ensure_ascii=False, allow_nan=False)
            assert SENTINEL not in encoded
            key = case["case_id"]
            results[key] = result.to_dict()
            ledgers[key] = client.ledger
            called = [entry["step"] for entry in client.ledger]
            assert called == [trace.step for trace in result.traces]
            assert len(called) == result.total_calls
            expected = list(client.steps)
            if case["fault_step"] is not None:
                expected = expected[:expected.index(case["fault_step"]) + 1]
            assert called == expected
            rows.append(dict(**case, called_steps=" → ".join(called),
                             total_calls=result.total_calls, solved_text=result.solved_text,
                             final_text=result.final_text, verify_passed=result.verify_passed,
                             safe_error=result.traces[-1].error,
                             review_status="not_reviewed"))
    return pd.DataFrame(rows), results, ledgers
