"""Offline AP10103 packet/sidecar adapter tests; no encoder or network."""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json

import pytest

from eval.cache_pair_review import build_pair_packet
from scripts.bootstrap_reviewed_cache_pairs import run


def _write(path, value):
    path.write_bytes((json.dumps(value, ensure_ascii=False, sort_keys=True) + "\n").encode())


def _fixture(root):
    rows = [
        dict(pair_id="g1:para", base_id="base-1", base_question="Tính 12 + 3",
             query_question="Hãy tính 12 cộng 3", proposed_label="paraphrase",
             source="fixture", split="train", provenance={"group_id": "g1", "evidence": "base-1"}),
        dict(pair_id="g1:number", base_id="base-1", base_question="Tính 12 + 3",
             query_question="Tính 13 + 3", proposed_label="number_changed",
             source="fixture", split="train", provenance={"group_id": "g1", "evidence": "base-1"}),
        dict(pair_id="g1:miss", base_id="base-1", base_question="Tính 12 + 3",
             query_question="Tính 12 cộng 3 bằng mấy", proposed_label="paraphrase",
             source="fixture", split="train", provenance={"group_id": "g1", "evidence": "base-1"}),
        dict(pair_id="g2:para", base_id="base-2", base_question="Tính 8 + 4",
             query_question="Hãy cộng 8 với 4", proposed_label="paraphrase",
             source="fixture", split="train", provenance={"group_id": "g2", "evidence": "base-2"}),
        dict(pair_id="g2:number", base_id="base-2", base_question="Tính 8 + 4",
             query_question="Tính 8 + 5", proposed_label="number_changed",
             source="fixture", split="train", provenance={"group_id": "g2", "evidence": "base-2"}),
    ]
    reference = build_pair_packet(rows)
    reviewed = deepcopy(reference)
    for case in reviewed["cases"]:
        case.update(review_status="confirmed", confirmed_label=case["proposed_label"],
                    reviewer="fixture", comment="offline synthetic decision")
    paths = {name: root / name for name in ("reference.json", "reviewed.json", "embeddings.json")}
    _write(paths["reference.json"], reference)
    _write(paths["reviewed.json"], reviewed)
    vectors = {
        "g1:para": [1, 0, 0], "g1:number": [0.95, 0.3122499, 0],
        "g1:miss": [0, 0, 1], "g2:para": [0, 1, 0], "g2:number": [0.95, 0.3122499, 0],
    }
    sidecar = {}
    for case in reference["cases"]:
        sidecar[case["pair_id"]] = {
            "content_hash": case["content_hash"],
            "base_embedding": [1, 0, 0] if case["base_id"] == "base-1" else [0, 1, 0],
            "query_embedding": vectors[case["pair_id"]],
        }
    _write(paths["embeddings.json"], sidecar)
    manifest = {
        "schema_version": 1, "split": "train", "encoder_id": "fixture-encoder",
        "encoder_revision": "offline-001", "pair_count": len(rows),
        "reference_sha256": sha256(paths["reference.json"].read_bytes()).hexdigest(),
        "reviewed_sha256": sha256(paths["reviewed.json"].read_bytes()).hexdigest(),
        "embeddings_sha256": sha256(paths["embeddings.json"].read_bytes()).hexdigest(),
    }
    _write(root / "manifest.json", manifest)
    return paths


def _run(root, output):
    paths = _fixture(root)
    return run(paths["reference.json"], paths["reviewed.json"], paths["embeddings.json"],
               theta=.8, n_bootstrap=37, seed=7, output_dir=output)


def test_bootstrap_adapter_crosschecks_evaluator_and_preserves_groups(tmp_path):
    first = tmp_path / "first"
    manifest = _run(tmp_path, first)
    assert manifest["n_groups"] == 2 and manifest["n_pairs"] == 5
    outcomes = json.loads((first / "outcomes.json").read_bytes())
    assert {row["group_id"] for row in outcomes} == {"g1", "g2"}
    assert sum(row["hit"] for row in outcomes) == 2
    assert sum(row["entry_correct"] is True for row in outcomes) == 2
    assert sum(row["rejected_number_mismatch"] for row in outcomes) == 2
    result = json.loads((first / "bootstrap.json").read_bytes())
    assert result["evaluation_crosscheck"]["matched"] is True
    assert result["evaluation_crosscheck"]["counts"]["correct_entry_hits"] == 2
    for metric in result["metrics"].values():
        assert metric["n_valid_replicates"] + metric["n_undefined_replicates"] == 37
    assert manifest["outcomes_sha256"] == sha256((first / "outcomes.json").read_bytes()).hexdigest()
    assert manifest["bootstrap_sha256"] == sha256((first / "bootstrap.json").read_bytes()).hexdigest()


def test_same_seed_is_byte_stable_and_theta_is_not_swept(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    _run(tmp_path, first)
    _run(tmp_path, second)
    assert (first / "bootstrap.json").read_bytes() == (second / "bootstrap.json").read_bytes()
    assert json.loads((first / "manifest.json").read_bytes())["theta"] == .8
    assert len(json.loads((first / "bootstrap.json").read_bytes())["metrics"]) == 4


def test_plain_ap10103_sidecar_keeps_encoder_unknown(tmp_path):
    paths = _fixture(tmp_path)
    (tmp_path / "manifest.json").unlink()
    manifest = run(paths["reference.json"], paths["reviewed.json"], paths["embeddings.json"],
                   theta=.8, n_bootstrap=5, seed=3, output_dir=tmp_path / "plain")
    assert manifest["encoder_id"] == "unknown"
    assert manifest["encoder_revision"] == "unknown"
    assert manifest["embedding_manifest_sha256"] is None


def test_missing_group_evidence_is_rejected(tmp_path):
    paths = _fixture(tmp_path)
    reviewed = json.loads(paths["reviewed.json"].read_bytes())
    reviewed["cases"][1]["provenance"]["group_id"] = ""
    # The adapter must reject before changing or repairing provenance. The
    # stale packet hash is acceptable here because validation fails closed too.
    _write(paths["reviewed.json"], reviewed)
    with pytest.raises(ValueError):
        run(paths["reference.json"], paths["reviewed.json"], paths["embeddings.json"],
            theta=.8, output_dir=tmp_path / "bad")


def test_same_base_with_conflicting_groups_is_rejected(tmp_path):
    paths = _fixture(tmp_path)
    reference = json.loads(paths["reference.json"].read_bytes())
    reviewed = json.loads(paths["reviewed.json"].read_bytes())
    for packet in (reference, reviewed):
        packet["cases"][1]["provenance"]["group_id"] = "other"
    # Rebuild both packets through the public packet builder so the test
    # reaches the group provenance check rather than a stale content hash.
    immutable = [{key: case[key] for key in (
        "pair_id", "base_id", "base_question", "query_question", "proposed_label",
        "source", "split", "provenance")} for case in reference["cases"]]
    reference = build_pair_packet(immutable)
    reviewed = deepcopy(reference)
    for case in reviewed["cases"]:
        case.update(review_status="confirmed", confirmed_label=case["proposed_label"],
                    reviewer="fixture", comment="offline synthetic decision")
    _write(paths["reference.json"], reference)
    _write(paths["reviewed.json"], reviewed)
    sidecar = json.loads(paths["embeddings.json"].read_bytes())
    for case in reference["cases"]:
        sidecar[case["pair_id"]]["content_hash"] = case["content_hash"]
    _write(paths["embeddings.json"], sidecar)
    manifest = json.loads((tmp_path / "manifest.json").read_bytes())
    manifest.update(
        reference_sha256=sha256(paths["reference.json"].read_bytes()).hexdigest(),
        reviewed_sha256=sha256(paths["reviewed.json"].read_bytes()).hexdigest(),
        embeddings_sha256=sha256(paths["embeddings.json"].read_bytes()).hexdigest(),
    )
    _write(tmp_path / "manifest.json", manifest)
    with pytest.raises(ValueError, match="ambiguous group_id"):
        run(paths["reference.json"], paths["reviewed.json"], paths["embeddings.json"],
            theta=.8, output_dir=tmp_path / "bad")

