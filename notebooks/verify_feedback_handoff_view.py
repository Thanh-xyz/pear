"""Presentation only: AP323 owns execution and the exact-prompt oracle."""
from hashlib import sha256
from html import escape

import pandas as pd

from examples.verify_feedback_handoff_offline import make_case, run_example


def build_view(payload=None):
    payload = run_example() if payload is None else payload
    feedbacks = {
        f"{letter}{i + 1}": feedback
        for letter in ("A", "B")
        for i, feedback in enumerate(make_case(f"AP323_{letter}")["feedback"])
    }
    rows, prompts = [], []
    for invocation, run in enumerate(payload["runs"], 1):
        pair_id = (invocation + 1) // 2
        other = "AP323_B" if run["case"]["tag"] == "AP323_A" else "AP323_A"
        for position, (call, trace) in enumerate(zip(run["calls"], run["result"]["traces"]), 1):
            prompt = call["prompt"]
            row = dict(pair_id=pair_id, pair=" → ".join(run["pair"]),
                       invocation=invocation, tag=call["tag"], config=run["config"],
                       transport_call=(invocation - 1) % 2 * 7 + position,
                       step=trace["step"], attempt=trace["attempt"], tier=call["tier"],
                       prompt_sha256=sha256(prompt.encode("utf-8")).hexdigest(),
                       foreign_marker_count=prompt.count(other),
                       literal_question_slot_count=prompt.count("{question}"),
                       review_status="not_reviewed")
            row.update({key: prompt.count(value) for key, value in feedbacks.items()})
            rows.append(row)
            # Escape both body and label. Never interpolate model text as raw HTML.
            label = f"pair {pair_id} / invocation {invocation} / {trace['step']} {trace['attempt']} / {call['tier']}"
            prompts.append("<details><summary>" + escape(label) + "</summary><pre>"
                           + escape(prompt) + "</pre></details>")
    frame = pd.DataFrame(rows)
    summary = (frame.groupby(["pair_id", "pair", "invocation", "tag", "config"], sort=False)
               .agg(calls=("step", "size"), foreign_marker_count=("foreign_marker_count", "sum"))
               .reset_index())
    return dict(payload=payload, ledger=frame, summary=summary,
                prompts_html="\n".join(prompts))
