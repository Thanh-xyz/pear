"""Offline tests for the Week 5 chain runner and checkpoint summaries."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import Mock, call

import pytest

from scripts.run_chains import (
    DEFAULT_CONFIGS,
    HARD_LABELS,
    VALID_SPLITS,
    main,
    run_chains_batch,
    select_hard_questions,
    summarize_chain_records,
)


ANALYSIS = '{"dang_bai":"cộng","kien_thuc":["phép cộng"],"ke_hoach":["tính tổng"]}'


def _row(question_id="001", label=3, split="val"):
    return {"id": question_id, "question": "Tính 40 + 2", "answer": "42", "split": split, "label": label}


def _factory(*responses):
    client = Mock()
    client.generate.side_effect = responses
    return Mock(return_value=client)


def _records(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_import_and_cli_are_offline_in_fresh_interpreter():
    probe = """
import sys
def block_network(event, args):
    if event in ('socket.connect', 'socket.getaddrinfo', 'socket.sendto'):
        raise SystemExit('unexpected network access')
sys.addaudithook(block_network)
from scripts.run_chains import main
assert main(['--dry-run']) == 0
assert 'src.llm_client' not in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", probe], cwd=Path(__file__).resolve().parents[1],
        check=True, capture_output=True, text=True, timeout=20,
    )
    assert json.loads(result.stdout)["dry_run"] is True


def test_filter_only_integer_hard_labels_in_requested_split():
    assert VALID_SPLITS == ("train", "val", "test")
    assert HARD_LABELS == (2, 3)
    labels = (None, 0, 1, 2, 3, 4, "2", 3.0, True, "unknown")
    rows = [_row(str(index), label) for index, label in enumerate(labels)] + [_row("other", 3, "train")]
    assert select_hard_questions(rows) == [rows[3], rows[4]]
    assert select_hard_questions(rows, labels=[1]) == [rows[2]]
    assert select_hard_questions(rows, split_name="train") == [rows[-1]]
    with pytest.raises(ValueError, match="split_name"):
        select_hard_questions([], split_name="TEST")


@pytest.mark.parametrize("confirmation", [False, 1, "true"])
def test_test_guard_checks_even_unselected_rows_before_dispatch(tmp_path, confirmation):
    path = tmp_path / "log.jsonl"
    factory = _factory()
    with pytest.raises(PermissionError, match="confirm_live_test"):
        select_hard_questions([], split_name="test", confirm_live_test=confirmation)
    with pytest.raises(PermissionError, match="confirm_live_test"):
        run_chains_batch(
            [_row(), _row(label=None, split="test")], output_jsonl=path, client_factory=factory,
            max_questions=1, confirm_live_test=confirmation,
        )
    factory.assert_not_called()
    assert not path.exists()


@pytest.mark.parametrize("options", [
    {"configs": ["C0", "unknown"]}, {"configs": []}, {"split_name": "dev"},
    {"max_questions": -1}, {"max_questions": True}, {"max_verify_retries": -1}, {"tutor_mode": "bad"},
])
def test_invalid_options_fail_before_dispatch(tmp_path, options):
    factory = _factory()
    with pytest.raises(ValueError):
        run_chains_batch([_row()], output_jsonl=tmp_path / "log.jsonl", client_factory=factory, **options)
    factory.assert_not_called()


def test_all_default_chains_resume_without_gold_in_prompts_or_duplicates(tmp_path):
    assert DEFAULT_CONFIGS == ("C0", "C1", "C2", "C2-mix")
    path = tmp_path / "nested" / "log.jsonl"
    row = {**_row(), "answer": "gold-only", "gold": "gold-only", "solution": "gold-only"}
    rows = [_row("easy", 1), _row("train", 3, "train"), row, row]
    replies = [
        "Đáp án: 42", "Đáp án: 42", ANALYSIS, "Đáp án: 42", '{"hop_le":true}',
        ANALYSIS, "Đáp án: 7", '{"hop_le":false}', "Đáp án: 42", '{"hop_le":true}',
    ]
    factory = _factory(*[
        dict(text=text, input_tokens=4, output_tokens=3, thinking_tokens=1, cost_usd=0.01, latency_s=0.25)
        for text in replies
    ])
    grader = Mock(return_value=True)
    options = dict(output_jsonl=path, client_factory=factory, grader=grader, solve_tier="pro", aux_tier="flash")
    first = run_chains_batch(rows, **options)
    assert [record["config"] for record in first] == list(DEFAULT_CONFIGS)
    assert [record["total_calls"] for record in first] == [1, 1, 3, 5]
    assert first[-1] == {
        "manifest_sha256": first[-1]["manifest_sha256"],
        "id": "001", "split": "val", "label": 3, "config": "C2-mix", "final_text": "Đáp án: 42",
        "solved_text": "Đáp án: 42", "correct": True, "error": None, "verify_passed": True,
        "verify_loops": 2, "total_calls": 5, "input_tokens": 20, "output_tokens": 15,
        "thinking_tokens": 5, "cost_usd": pytest.approx(0.05), "latency_s": 1.25,
    }
    assert run_chains_batch(rows, **options) == first == _records(path)
    assert grader.call_args_list == [call("Đáp án: 42", "gold-only")] * 4
    assert factory.call_args_list == [call("pro")] * 5 + [call("flash"), call("pro")] * 2 + [call("flash")]
    for request in factory.return_value.generate.call_args_list:
        assert row["question"] in request.args[0]
        assert "gold-only" not in request.args[0]
    assert "gold-only" not in path.read_text(encoding="utf-8")


def test_partial_resume_limits_distinct_pending_ids_and_flushes_each_pair(tmp_path):
    path = tmp_path / "log.jsonl"
    rows = [_row(), _row(), _row("002", 2), _row("003")]
    observed = []

    def respond(prompt):
        observed.append(len(_records(path)))
        return {"text": "Đáp án: 42"}

    factory = _factory()
    factory.return_value.generate.side_effect = respond
    options = dict(output_jsonl=path, client_factory=factory)
    assert run_chains_batch(rows, ["C0", "C1"], max_questions=0, **options) == []
    # Simulate interruption after the first fully flushed pair under the SAME plan.
    def interrupt(prompt):
        if observed:
            raise KeyboardInterrupt()
        return respond(prompt)
    factory.return_value.generate.side_effect = interrupt
    with pytest.raises(KeyboardInterrupt):
        run_chains_batch(rows, ["C0", "C1"], max_questions=1, **options)
    factory.return_value.generate.side_effect = respond
    partial = run_chains_batch(rows, ["C0", "C1", "C1"], max_questions=1, **options)
    assert [(record["id"], record["config"]) for record in partial] == [("001", "C0"), ("001", "C1")]
    resumed = run_chains_batch(rows, ["C0", "C1"], max_questions=1, **options)
    assert [record["id"] for record in resumed] == ["001", "001", "002", "002"]
    assert all(record["correct"] is True for record in resumed)
    assert observed == [0, 1, 2, 3]


def test_resume_without_trailing_newline_and_reject_changed_split(tmp_path):
    path = tmp_path / "mixed.jsonl"
    factory = _factory({"text": "42"})
    options = dict(configs=["C0"], output_jsonl=path, client_factory=factory)
    val = run_chains_batch([_row()], **options)
    assert len(val) == 1 and val[0]["split"] == "val" and val[0]["correct"] is True
    path.write_text(path.read_text(encoding="utf-8").rstrip("\n"), encoding="utf-8")
    assert _records(path) == val
    assert run_chains_batch([_row()], **options) == val
    with pytest.raises(ValueError, match="manifest"):
        run_chains_batch([_row(split="test")], split_name="test", confirm_live_test=True, **options)
    factory.assert_called_once_with("pro")


@pytest.mark.parametrize("bad_line, reason", [
    ('{"id":', "JSON"), ("[]", "JSON object"), ('{"cost_usd":NaN}', "JSON"),
    ('{"id":"001","config":"C0","correct":true}', "missing split"),
    ('{"id":"001","config":"C0","split":"val"}', "missing outcome"),
    ('{"id":"001","config":"C0","split":"val","correct":true}', "Duplicate"),
])
def test_corrupt_or_duplicate_checkpoint_stops_before_dispatch(tmp_path, bad_line, reason):
    path = tmp_path / "bad.jsonl"
    original = '{"id":"001","config":"C0","split":"val","correct":true}\n' + bad_line
    path.write_text(original, encoding="utf-8")
    factory = _factory()
    with pytest.raises(ValueError, match=reason):
        run_chains_batch([_row("002")], output_jsonl=path, client_factory=factory)
    factory.assert_not_called()
    assert path.read_text(encoding="utf-8") == original


def test_errors_missing_responses_and_grader_failures_are_terminal_and_nullable(tmp_path):
    path = tmp_path / "errors.jsonl"
    rows = [_row(str(index)) for index in range(6)]
    factory = _factory(
        RuntimeError("private detail"), {"text": "  "}, {"text": "42", "error": "private detail"},
        {"text": "42", "cost_usd": 0.3}, {"text": "42", "latency_s": float("nan")}, {"text": "43"},
    )
    grader = Mock(side_effect=[ValueError("private detail"), True, False])
    options = dict(configs=["C0"], output_jsonl=path, client_factory=factory, grader=grader)
    records = run_chains_batch(rows, **options)
    assert run_chains_batch(rows, **options) == records == _records(path)
    assert factory.call_count == len(rows) and grader.call_count == 3
    assert [row["error"] for row in records] == [
        "RuntimeError", "step_error", "step_error", "grader_ValueError", None, None,
    ]
    # AP113 normalizes nonfinite telemetry at the response boundary. Missing
    # latency is not a content failure and must not erase a valid grade.
    # Actual serialization failures remain covered by the surrogate test below.
    assert [row["correct"] for row in records] == [None] * 4 + [True, False]
    assert records[4]["latency_s"] is None
    assert records[4]["final_text"] == records[4]["solved_text"] == "42"
    assert '"latency_s": null' in path.read_text(encoding="utf-8")
    assert "NaN" not in path.read_text(encoding="utf-8")
    assert records[3]["cost_usd"] == 0.3
    assert "private detail" not in path.read_text(encoding="utf-8")
    for field in ("input_tokens", "output_tokens", "thinking_tokens", "latency_s", "cost_usd"):
        assert records[0][field] is None and records[-1][field] is None
    summary, = summarize_chain_records(records)
    assert (summary["n_total"], summary["n_error"], summary["n_graded"]) == (6, 4, 2)


def test_empty_intermediate_response_never_grades_even_with_valid_solution(tmp_path):
    factory = _factory({"text": ""}, {"text": "Đáp án: 42"}, {"text": '{"hop_le":true}'})
    grader = Mock(return_value=True)
    record, = run_chains_batch(
        [_row()], ["C2"], output_jsonl=tmp_path / "log.jsonl", client_factory=factory, grader=grader,
    )
    assert record["error"] and record["correct"] is None
    grader.assert_not_called()


@pytest.mark.parametrize("config", ["C3", "C3-mix"])
@pytest.mark.parametrize("tutor_mode", ["hint", "full"])
def test_verified_tutor_grades_solver_text_and_respects_zero_verify_retries(tmp_path, config, tutor_mode):
    factory = _factory({"text": ANALYSIS}, {"text": "Đáp án: 42"}, {"text": '{"hop_le":true}'}, {"text": "Gợi ý"})
    grader = Mock(return_value=True)
    record, = run_chains_batch(
        [{**_row(), "answer_type": "number"}], [config], output_jsonl=tmp_path / "hint.jsonl",
        client_factory=factory, grader=grader, tutor_mode=tutor_mode, max_verify_retries=0,
    )
    assert record["verify_loops"] == 1 and record["verify_passed"] is True
    assert record["error"] is None
    assert record["final_text"] == "Gợi ý" and record["correct"] is True
    assert factory.return_value.generate.call_count == record["total_calls"] == 4
    assert tutor_mode in factory.return_value.generate.call_args.args[0]
    grader.assert_called_once()
    assert grader.call_args.args[0] == "Đáp án: 42"


@pytest.mark.parametrize("config", ["C3", "C3-mix"])
@pytest.mark.parametrize("tutor_mode", ["hint", "full"])
@pytest.mark.parametrize("verdict,verify_passed", [
    ('{"hop_le":false}', False),
    ('{}', None),
    ('not JSON', None),
    ('{"hop_le":"true"}', None),
])
def test_unverified_tutor_is_terminal_error_and_never_graded(
    tmp_path, config, tutor_mode, verdict, verify_passed,
):
    # The attempted solver answer matches gold; even an always-True grader
    # must not turn a failed/unknown Verify into a successful tutoring record.
    factory = _factory({"text": ANALYSIS}, {"text": "Đáp án: 42"}, {"text": verdict})
    grader = Mock(return_value=True)
    path = tmp_path / "unverified.jsonl"
    options = dict(
        configs=[config], output_jsonl=path, client_factory=factory, grader=grader,
        tutor_mode=tutor_mode, max_verify_retries=0,
    )
    record, = run_chains_batch([_row()], **options)
    assert record["verify_loops"] == 1 and record["verify_passed"] is verify_passed
    # The runner maps Verify trace errors to its existing generic error schema.
    assert record["error"] == "step_error"
    assert record["final_text"] is None and record["correct"] is None
    assert factory.return_value.generate.call_count == record["total_calls"] == 3
    grader.assert_not_called()
    assert run_chains_batch([_row()], **options) == [record] == _records(path)
    assert factory.return_value.generate.call_count == 3
    grader.assert_not_called()
    summary, = summarize_chain_records([record])
    assert (summary["n_total"], summary["n_error"], summary["n_graded"]) == (1, 1, 0)


def test_summary_rescues_known_grades_partial_spend_and_verify_metrics():
    records = [
        dict(config="C2", label=3, correct=True, cost_usd=0.01, latency_s=1, verify_loops=1, verify_passed=True),
        dict(config="C2", label=3, correct=False, cost_usd=0.02, latency_s=3, verify_loops=3, verify_passed=False),
        dict(config="C2", label=3, correct=None, cost_usd=None, latency_s=None, error="timeout"),
        dict(config="C2", label=2, correct=True, cost_usd=0.0, latency_s=2, verify_loops=2, verify_passed=None),
        dict(config="C0", label=2, correct=None, cost_usd=None, verify_loops=0),
    ]
    mixed, unknown = summarize_chain_records(records)
    assert mixed == {
        "config": "C2", "n_total": 4, "n_graded": 3, "n_error": 1, "accuracy": 2 / 3,
        "label3_total": 3, "label3_graded": 2, "label3_rescued": 1,
        "label3_rescue_rate": 1 / 3, "label3_rescue_rate_graded": 0.5,
        "total_cost_usd": None, "known_cost_usd": pytest.approx(0.03), "unknown_cost_count": 1,
        "mean_cost_usd": None, "latency_s_p50": 2, "latency_s_p95": pytest.approx(2.9),
        "mean_verify_loops": 2, "verify_pass_rate": 0.5,
    }
    assert unknown["n_graded"] == unknown["n_error"] == unknown["mean_verify_loops"] == 0
    for field in ("accuracy", "label3_rescue_rate", "known_cost_usd", "total_cost_usd", "mean_cost_usd",
                  "latency_s_p50", "latency_s_p95", "verify_pass_rate"):
        assert unknown[field] is None
    assert summarize_chain_records([]) == []


def test_cli_dry_run_and_test_guard(capsys):
    assert main(["--dry-run", "--configs", "C0,C2-mix"]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "split": "val", "configs": ["C0", "C2-mix"], "dry_run": True, "labels": [2, 3],
    }
    with pytest.raises(SystemExit) as failure:
        main(["--split", "test", "--dry-run"])
    assert failure.value.code == 2 and "--confirm-live-test" in capsys.readouterr().err
    assert main(["--split", "test", "--confirm-live-test"]) == 0
    assert json.loads(capsys.readouterr().out)["dry_run"] is True


def test_cli_summary_uses_selected_configs_and_split_without_writing(tmp_path, capsys):
    path = tmp_path / "mixed.jsonl"
    records = [
        dict(id="001", split="val", config="C1", label=2, correct=True, cost_usd=0.0),
        dict(id="002", split="val", config="C1", label=3, correct=False, cost_usd=0.2),
        dict(id="001", split="test", config="C1", label=3, correct=True, cost_usd=2),
        dict(id="001", split="val", config="C0", label=3, correct=True, cost_usd=0.5),
    ]
    original = "\n".join(json.dumps(record) for record in records)
    path.write_text(original, encoding="utf-8")
    assert main(["--records-jsonl", str(path), "--configs", "C1", "C2"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["split"] == "val"
    summary, = output["summary"]
    assert summary["config"] == "C1" and summary["accuracy"] == 0.5
    assert summary["total_cost_usd"] == 0.2 and summary["mean_cost_usd"] == 0.1
    assert path.read_text(encoding="utf-8") == original


def test_qa_regressions_checkpoint_surrogate_usage_flags_verify_and_dup_inputs(tmp_path):
    # C-F01: reject hollow checkpoint (error=None, no final_text/correct) and contradictory error+correct
    for bad_obj in (
        {"id": "A", "split": "val", "config": "C0", "error": None},
        {"id": "A", "split": "val", "config": "C0", "error": "timeout", "correct": False},
    ):
        p = tmp_path / f"bad_{len(bad_obj)}.jsonl"
        p.write_text(json.dumps(bad_obj) + "\n", encoding="utf-8")
        with pytest.raises(ValueError):
            run_chains_batch([_row("B")], ["C0"], output_jsonl=p, client_factory=_factory())

    # C-F02: lone surrogate '\ud800' must checkpoint once as serialization_error without UnicodeEncodeError
    surr_path = tmp_path / "surrogate.jsonl"
    surr_factory = _factory({"text": "bad \ud800 text"})
    first = run_chains_batch([_row("S1")], ["C0"], output_jsonl=surr_path, client_factory=surr_factory)
    second = run_chains_batch([_row("S1")], ["C0"], output_jsonl=surr_path, client_factory=surr_factory)
    assert surr_factory.call_count == 1
    assert first[0]["error"] == "serialization_error" and first == second

    # C-F03: usage_missing and prior_attempt_usage_unknown normalize tokens & cost to None
    usage_path = tmp_path / "usage.jsonl"
    usage_factory = _factory(
        {"text": "Đáp án: 42", "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "extra": {"usage_missing": True}},
        {"text": "Đáp án: 42", "input_tokens": 11, "output_tokens": 5, "cost_usd": 0.01, "extra": {"prior_attempt_usage_unknown": True}},
    )
    recs = run_chains_batch([_row("U1"), _row("U2")], ["C0"], output_jsonl=usage_path, client_factory=usage_factory)
    for rec in recs:
        assert rec["input_tokens"] is None and rec["output_tokens"] is None and rec["cost_usd"] is None

    # C-F04: verify_pass_rate must exclude errored rows (e.g. step_error with verify_passed=True)
    err_summary, = summarize_chain_records([
        {"config": "C2", "label": 3, "error": "step_error", "correct": None, "verify_passed": True, "verify_loops": 1},
    ])
    assert err_summary["verify_pass_rate"] is None
    assert err_summary["label3_graded"] == 0 and err_summary["label3_rescue_rate_graded"] is None

    # C-F05: duplicate conflicting input IDs raise ValueError before dispatch
    dup_factory = _factory({"text": "Đáp án: 42"})
    with pytest.raises(ValueError, match="Duplicate id"):
        run_chains_batch(
            [_row("D1", label=2), _row("D1", label=3)],
            ["C0"],
            output_jsonl=tmp_path / "dup_in.jsonl",
            client_factory=dup_factory,
        )
    dup_factory.assert_not_called()


@pytest.mark.parametrize("change", [
    "question", "answer", "gold", "gold_answer", "answer_type", "label", "scope",
    "configs", "solve_tier", "aux_tier", "tutor_mode", "max_verify_retries",
    "execution_identity", "prompt", "inline_prompt", "code", "grader",
])
def test_manifest_rejects_drift_before_any_generation(tmp_path, monkeypatch, change):
    import scripts.run_chains as runner
    path = tmp_path / "run.jsonl"
    factory = _factory({"text": "42"})
    options = dict(configs=["C0"], output_jsonl=path, client_factory=factory)
    rows = [_row()]
    run_chains_batch(rows, **options)
    manifest_path = path.with_name(path.name + ".manifest.json")
    original = (path.read_bytes(), manifest_path.read_bytes())
    factory.reset_mock()
    if change in ("question", "answer", "gold", "gold_answer", "answer_type", "label"):
        rows = [{**_row(), change: 2 if change == "label" else "changed"}]
    elif change == "scope":
        rows.append(_row("002"))
    elif change == "configs":
        options[change] = ["C0", "C1"]
    elif change == "max_verify_retries":
        options[change] = 0
    elif change == "tutor_mode":
        options[change] = "hint"
    elif change == "execution_identity":
        options[change] = {"model": "other", "transport_retries": 9}
    elif change == "prompt":
        prompts = tmp_path / "prompts"
        prompts.mkdir()
        for src in runner.chain_engine.PROMPTS_DIR.glob("*.txt"):
            (prompts / src.name).write_bytes(src.read_bytes() + b"\nchanged")
        monkeypatch.setattr(runner.chain_engine, "PROMPTS_DIR", prompts)
    elif change == "inline_prompt":
        monkeypatch.setattr(runner.chain_engine, "_ZERO_SHOT_PROMPT", "changed {question}")
    elif change == "code":
        original_read = Path.read_bytes
        def changed_read(p):
            raw = original_read(p)
            return raw + b"\n# changed" if str(p).endswith("src/chains/chain.py") else raw
        monkeypatch.setattr(Path, "read_bytes", changed_read)
    elif change == "grader":
        options[change] = lambda text, gold: True
    else:
        options[change] = "other-tier"
    with pytest.raises(ValueError, match="manifest"):
        run_chains_batch(rows, **options)
    factory.assert_not_called()
    factory.return_value.generate.assert_not_called()
    assert (path.read_bytes(), manifest_path.read_bytes()) == original


@pytest.mark.parametrize("corruption", ["missing", "truncated", "list", "fingerprint", "payload", "duplicate", "nan"])
def test_manifest_missing_or_corrupt_preserves_checkpoint(tmp_path, corruption):
    path = tmp_path / "run.jsonl"
    factory = _factory({"text": "42"})
    options = dict(configs=["C0"], output_jsonl=path, client_factory=factory)
    run_chains_batch([_row()], **options)
    sidecar = path.with_name(path.name + ".manifest.json")
    manifest = json.loads(sidecar.read_text())
    if corruption == "missing":
        sidecar.unlink()
    elif corruption == "fingerprint":
        manifest["fingerprint"] = "0" * 64
        sidecar.write_text(json.dumps(manifest))
    elif corruption == "payload":
        manifest["payload"]["solve_tier"] = "changed"
        sidecar.write_text(json.dumps(manifest))
    else:
        sidecar.write_text({"truncated": "{", "list": "[]", "duplicate": '{"x":1,"x":2}',
                            "nan": '{"x":NaN}'}[corruption])
    before = (path.read_bytes(), sidecar.read_bytes() if sidecar.exists() else None)
    factory.reset_mock()
    with pytest.raises(ValueError, match="NEW output_jsonl"):
        run_chains_batch([_row()], **options)
    factory.assert_not_called()
    assert before == (path.read_bytes(), sidecar.read_bytes() if sidecar.exists() else None)


def test_record_binding_rejects_foreign_record_before_generation(tmp_path):
    path = tmp_path / "run.jsonl"
    factory = _factory({"text": "42"})
    options = dict(configs=["C0"], output_jsonl=path, client_factory=factory)
    run_chains_batch([_row()], **options)
    record, = _records(path)
    record["manifest_sha256"] = "foreign"
    path.write_text(json.dumps(record) + "\n")
    factory.reset_mock()
    with pytest.raises(ValueError, match="record does not match manifest"):
        run_chains_batch([_row()], **options)
    factory.assert_not_called()
