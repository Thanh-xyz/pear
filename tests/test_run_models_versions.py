from copy import deepcopy
import json
from pathlib import Path

import pytest

from scripts.run_models import bound_done_ids, select_pilot
from src.data_adapters import content_hash


def items():
    return [{"id": f"{s}-{i}", "source": s, "question": f"{i}+1", "gold": str(i+1)}
            for s in ["math_vi", "vimathqa", "vigsm8k", "vnhsge"] for i in range(20)]


def test_pilot_selection_is_fixed_across_tiers_restarts_and_row_order():
    selected = select_pilot(items(), 30, 42)
    assert selected == select_pilot(list(reversed(items())), 30, 42)
    assert set(r["source"] for r in selected) == {"math_vi", "vimathqa", "vigsm8k", "vnhsge"}
    assert sorted(sum(r["source"] == s for r in selected) for s in {r["source"] for r in selected}) == [7, 7, 8, 8]
    completed = {r["id"] for r in selected[:12]}
    assert len([r for r in select_pilot(items(), 30, 42) if r["id"] not in completed]) == 18


@pytest.mark.parametrize("case", ["version", "dataset_hash", "question_hash", "legacy", "malformed", "unknown"])
def test_resume_rejects_wrong_version_or_unbound_content(case, tmp_path):
    source = items()[0]
    identity = {"dataset_version": "v1", "dataset_sha256": "a" * 64, "dataset_manifest_sha256": "b" * 64}
    row = {**identity, "id": source["id"], "question_content_sha256": content_hash(source), "error": None}
    if case == "version": row["dataset_version"] = "v0"
    elif case == "dataset_hash": row["dataset_sha256"] = "c" * 64
    elif case == "question_hash": row["question_content_sha256"] = "c" * 64
    elif case == "legacy": row.pop("dataset_sha256")
    elif case == "unknown": row["id"] = "absent"
    target = tmp_path / "responses.jsonl"
    target.write_text('{"bad":' if case == "malformed" else json.dumps(row) + "\n")
    with pytest.raises(ValueError): bound_done_ids(target, identity, {source["id"]: source})


def test_error_is_not_a_completed_id(tmp_path):
    source = items()[0]; identity = {"dataset_version": "v1"}
    row = {**identity, "id": source["id"], "question_content_sha256": content_hash(source), "error": "quota", "correct": None}
    target = tmp_path / "responses.jsonl"; target.write_text(json.dumps(row) + "\n")
    assert bound_done_ids(target, identity, {source["id"]: source}) == set()
