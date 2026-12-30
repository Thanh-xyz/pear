"""AP9403: synthetic transport and grades test resume, not real model accuracy."""

import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

import pytest

from scripts import run_chains as runner
from scripts import summarize_chain_val_panel as adapter


PACKET = Path(__file__).resolve().parents[1] / "data/processed/audits/2026-12-26/chain-hard-val"
MANIFEST_SHA = "bc4751979bfb9fbe25a39783fcbee0d896d863555fcbc2da2cd6ff0f7891598d"
CONFIGS = ("C0", "C1", "C2", "C2-mix")
IDENTITY = {"fixture": "synthetic-v1", "packet_manifest": MANIFEST_SHA}


@pytest.fixture
def packet():
    # The audit directory is git-ignored and may not exist in a source-only checkout.
    if not PACKET.exists():
        pytest.skip("AP9403 local audit packet not installed")
    manifest = (PACKET / "manifest.json").read_bytes()
    assert sha256(manifest).hexdigest() == MANIFEST_SHA
    metadata = json.loads(manifest)
    raw = (PACKET / "questions.jsonl").read_bytes()
    assert sha256(raw).hexdigest() == metadata["output_sha256"]["questions.jsonl"]
    rows = [json.loads(line) for line in raw.splitlines()]
    assert len(rows) == len({r["id"] for r in rows}) == metadata["ids"] == 22
    assert {r["split"] for r in rows} == {metadata["split"]} == {"val"}
    assert Counter(str(r["label"]) for r in rows) == metadata["by_label"] == {"2": 12, "3": 10}
    return rows


class SyntheticClient:
    """Responses depend on the question and step, never the resume position."""

    def __init__(self, rows):
        hard = [r for r in rows if r["label"] == 3]
        self.error_id, self.wrong_id = hard[0]["id"], hard[1]["id"]
        self.rows = rows
        self.calls = []
        self.tiers = []
        self.grades = []
        self.analysis = runner.chain_engine._load_prompt("analyze.txt")

    def generate(self, prompt):
        self.calls.append(prompt)
        row, = [r for r in self.rows if r["question"] in prompt]
        if prompt == self.analysis.replace("{question}", row["question"]):
            return {"text": '{"dang_bai":"mock","kien_thuc":["mock"],"ke_hoach":["mock"]}'}
        if "synthetic-answer:" in prompt:
            return {"text": '{"hop_le":true}'}
        text = "synthetic-answer:" + row["id"]
        if row["id"] == self.error_id:
            # Even a plausible answer that would pass the grader must stay unknown.
            return {"text": text, "error": "synthetic_failure"}
        return {"text": text}

    def run(self, path, *, execution_identity=IDENTITY, **options):
        # Named functions have a stable code identity across fresh client instances.
        def factory(tier):
            self.tiers.append(tier)
            return self

        def grade(text, gold):
            self.grades.append((text, gold))
            return text != "synthetic-answer:" + self.wrong_id

        return runner.run_chains_batch(
            self.rows, output_jsonl=path, client_factory=factory, grader=grade,
            execution_identity=execution_identity, **options,
        )


def _assert_coverage(records, rows, fingerprint):
    expected = {("val", r["id"], config): r["label"] for r in rows for config in CONFIGS}
    assert len(records) == len(expected)
    assert {(r["split"], r["id"], r["config"]): r["label"] for r in records} == expected
    assert {r["manifest_sha256"] for r in records} == {fingerprint}


def _assert_synthetic_summary(path, records, client):
    from eval.chain_eval import summarize_chain_jsonl

    for row in records:
        if row["id"] == client.error_id:
            assert row["error"] == "step_error" and row["correct"] is None
        else:
            assert row["error"] is None and row["correct"] is (row["id"] != client.wrong_id)
    assert len(client.grades) == 84
    assert all(text != "synthetic-answer:" + client.error_id for text, _ in client.grades)
    evaluated = summarize_chain_jsonl(path, split_name="val")["configs"]
    summaries = {r["config"]: r for r in runner.summarize_chain_records(records)}
    assert set(summaries) == set(evaluated) == set(CONFIGS)
    expected = {
        "n_total": 22, "n_error": 1, "n_graded": 21, "accuracy": 20 / 21,
        "label3_total": 10, "label3_graded": 9, "label3_rescued": 8,
        "label3_rescue_rate": 8 / 10, "label3_rescue_rate_graded": 8 / 9,
        "unknown_cost_count": 22, "total_cost_usd": None,
    }
    for config in CONFIGS:
        for key, value in expected.items():
            assert summaries[config][key] == evaluated[config][key] == value


def test_ap9403_partial_resume_matches_uninterrupted_run(packet, tmp_path, monkeypatch):
    def forbidden(tier):
        pytest.fail("default client must never be constructed")

    monkeypatch.setattr(runner, "_default_client_factory", forbidden)
    monkeypatch.setattr(runner.chain_engine, "_default_client_factory", forbidden)
    monkeypatch.setenv("MPLCONFIGDIR", str(tmp_path / "mpl"))
    path = tmp_path / "resumed.jsonl"
    sidecar = tmp_path / "resumed.jsonl.manifest.json"
    first = SyntheticClient(packet)
    partial = first.run(path, max_questions=7)
    prefix, binding = path.read_bytes(), sidecar.read_bytes()
    manifest = json.loads(binding)
    payload = manifest["payload"]
    assert payload["scope_count"] == 22 and payload["split"] == "val"
    assert payload["configs"] == list(CONFIGS) and payload["model_profile_sha256"] is None
    assert partial == [json.loads(line) for line in prefix.splitlines()]
    _assert_coverage(partial, packet[:7], manifest["fingerprint"])
    assert any(r["error"] == "step_error" for r in partial)
    snapshot = adapter.summarize([path], simulated=True)
    assert snapshot["checkpoints"][0]["sidecar_sha256"] == sha256(binding).hexdigest()
    for row in snapshot["rows"]:
        assert (row["expected"], row["observed"], row["missing"]) == (22, 7, 15)
        assert row["tutor_mode"] == "full" and row["label3_expected"] == 10
        assert row["label3_rescue_rate"] == row["label3_rescue_count"] / 10

    resumed = SyntheticClient(packet)
    for drift in ({"solve_tier": "flash"}, {"execution_identity": {**IDENTITY, "fixture": "v2"}}):
        with pytest.raises(ValueError, match="manifest"):
            resumed.run(path, **drift)
        assert not resumed.tiers and not resumed.calls and not resumed.grades
        assert (path.read_bytes(), sidecar.read_bytes()) == (prefix, binding)

    records = resumed.run(path)
    complete = path.read_bytes()
    assert complete.startswith(prefix)
    assert records == [json.loads(line) for line in complete.splitlines()]
    _assert_coverage(records, packet, manifest["fingerprint"])
    again = SyntheticClient(packet)
    assert again.run(path) == records
    assert not again.tiers and not again.calls and not again.grades
    assert (path.read_bytes(), sidecar.read_bytes()) == (complete, binding)

    baseline = SyntheticClient(packet)
    assert baseline.run(tmp_path / "full.jsonl") == records
    assert (tmp_path / "full.jsonl").read_bytes() == complete
    assert (tmp_path / "full.jsonl.manifest.json").read_bytes() == binding
    assert first.tiers + resumed.tiers == baseline.tiers
    assert first.calls + resumed.calls == baseline.calls
    assert first.grades + resumed.grades == baseline.grades
    _assert_synthetic_summary(path, records, baseline)
    report = adapter.summarize([path], simulated=True)
    assert [row["config"] for row in report["rows"]] == list(CONFIGS)
    for row in report["rows"]:
        assert row["graded"] == 21 and row["errors"] == row["incorrect"] == 1
        assert row["accuracy"] == 20 / 21 and row["confirmed_correct_rate"] == 20 / 22
        assert row["label3_rescue_rate"] == 8 / 10 and row["label3_rescue_rate_graded"] == 8 / 9
        assert row["panel_mean_cost_usd"] is None
    assert (path.read_bytes(), sidecar.read_bytes()) == (complete, binding)
