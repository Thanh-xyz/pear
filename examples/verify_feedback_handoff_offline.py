"""AP323: inspect real run_chain prompts; scripted replies are not model scores."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json

from src.chains.chain import PROMPTS_DIR, run_chain


CONFIG_PAIRS = (("C2", "C2"), ("C2", "C2-mix"),
                ("C2-mix", "C2"), ("C2-mix", "C2-mix"))
STEPS = ("analyze", "solve", "verify", "solve", "verify", "solve", "verify")


def make_case(tag):
    return dict(tag=tag, question=f"{tag}_QUESTION: Tính tổng 2 và 3.",
                analysis=dict(dang_bai=f"{tag}_TYPE", kien_thuc=[f"{tag}_KNOWLEDGE"],
                              ke_hoach=[f"{tag}_PLAN"]),
                solutions=[f"{tag}_SOLUTION_{i}: Đáp án: {i}" for i in (1, 2, 3)],
                feedback=[f'{tag}_ERROR_{i}: Sửa bước {i}; giữ {{question}} và '
                          f'{{"kiểm": {{"bước": {i}}}}}; tiếng Việt: dấu, đẳng thức.'
                          for i in (1, 2)])


def responses(case):
    texts = [json.dumps(case["analysis"], ensure_ascii=False)]
    for i, solution in enumerate(case["solutions"]):
        texts += [solution, json.dumps(dict(hop_le=i == 2,
                    loi=case["feedback"][i] if i < 2 else ""), ensure_ascii=False)]
    return [dict(text=text) for text in texts]  # Usage/pricing intentionally unknown.


class RecordingFactory:
    """Reuse one transport across A/B; record inputs before consuming fixed replies."""

    def __init__(self):
        self.ledger = []
        self.pending = []

    def start(self, case):
        assert not self.pending, "Previous invocation did not consume its replies"
        self.tag = case["tag"]
        self.pending = responses(case)

    def __call__(self, tier):
        owner = self

        class Client:
            def generate(self, prompt):
                call = dict(tag=owner.tag, tier=tier, prompt=prompt)
                owner.ledger.append(call)
                assert owner.pending, "Unexpected extra generate"
                response = owner.pending.pop(0)
                call["response"] = deepcopy(response)
                return response

        return Client()


def expected_prompt(name, values):
    """Independent oracle: slots in these templates occupy complete lines.

    Do not use chain._render_prompt or rescan inserted feedback as a template.
    """
    lines = (PROMPTS_DIR / name).read_text(encoding="utf-8").splitlines(keepends=True)
    return "".join(values.get(line.rstrip("\n"), line.rstrip("\n"))
                   + ("\n" if line.endswith("\n") else "") for line in lines)


def reconcile(case, config, calls, result, other_tag):
    """Assert latest-feedback-only handoff, exact prompts, traces and tier ownership."""
    assert len(calls) == result.total_calls == len(result.traces) == 7
    assert result.verify_passed is True and result.verify_loops == 3
    assert result.final_text == result.solved_text == case["solutions"][2]
    assert [t.step for t in result.traces] == list(STEPS)
    assert [t.attempt for t in result.traces] == [1, 1, 1, 2, 2, 3, 3]
    analysis = json.dumps(case["analysis"], ensure_ascii=False)
    expected = [expected_prompt("analyze.txt", {"{question}": case["question"]})]
    for i, solution in enumerate(case["solutions"]):
        feedback = "" if i == 0 else (
            "\nLưu ý sửa lỗi từ lần kiểm tra trước:\n" + case["feedback"][i - 1] + "\n")
        expected += [expected_prompt("solve.txt", {"{question}": case["question"],
                     "{analysis}": analysis, "{feedback_block}": feedback}),
                     expected_prompt("verify.txt", {"{question}": case["question"],
                                                       "{solution}": solution})]
    for call, trace, prompt, step in zip(calls, result.traces, expected, STEPS):
        tier = "flash" if config == "C2-mix" and step != "solve" else "pro"
        assert call["tag"] == case["tag"]
        assert call["tier"] == trace.tier == tier
        assert call["prompt"] == prompt
        assert other_tag not in call["prompt"]
        assert trace.text == call["response"]["text"] and trace.error is None
    for i, index in enumerate((1, 3, 5)):
        for j, feedback in enumerate(case["feedback"]):
            assert calls[index]["prompt"].count(feedback) == int(i == j + 1)
    for i, index in enumerate((2, 4, 6)):
        assert result.traces[index].parsed_json == dict(
            hop_le=i == 2, loi=case["feedback"][i] if i < 2 else "")


def run_example():
    runs = []
    for pair in CONFIG_PAIRS:
        factory = RecordingFactory()
        snapshots = []
        for tag, other, config in zip(("AP323_A", "AP323_B"),
                                      ("AP323_B", "AP323_A"), pair):
            case = make_case(tag)
            factory.start(case)
            offset = len(factory.ledger)
            result = run_chain(case["question"], config=config, max_verify_retries=2,
                               solve_tier="pro", aux_tier="flash",
                               client_factory=factory)
            calls = deepcopy(factory.ledger[offset:])
            assert not factory.pending
            reconcile(case, config, calls, result, other)
            runs.append(dict(pair=list(pair), case=case, config=config,
                             calls=calls, result=result.to_dict()))
            snapshots.append((result, deepcopy(result.to_dict())))
        assert all(result.to_dict() == snapshot for result, snapshot in snapshots)
        assert factory.ledger[:7] == runs[-2]["calls"]
    fixture = [make_case(tag) for tag in ("AP323_A", "AP323_B")]
    digest = hashlib.sha256(json.dumps(fixture, sort_keys=True,
                           ensure_ascii=False).encode()).hexdigest()
    return dict(fixture_sha256=digest, runs=runs, invocations=len(runs),
                calls=sum(len(run["calls"]) for run in runs),
                limitation="Scripted transport only; no model correction/correctness evidence; prices unknown.")


if __name__ == "__main__":
    payload = run_example()
    print(json.dumps(payload, ensure_ascii=False, indent=2))
