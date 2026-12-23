"""Offline provenance gate tests; all mutable fixtures live under tmp_path."""

import json
from pathlib import Path

import pytest

from scripts import check_result_evidence as checker


def entry(**updates):
    value = {"result_id": "demo", "artifact_path": "result.json", "split": "synthetic",
             "evidence_kind": "synthetic", "intended_use": "illustration",
             "evidence_refs": [{"role": "source", "path": "source.md"}]}
    value.update(updates)
    return value


def run(root, entries):
    (root / "result.json").write_text('{"synthetic": true}')
    (root / "source.md").write_text("Synthetic fixture, not independent review")
    (root / "manifest.json").write_text(json.dumps({"version": 1, "results": entries}))
    return checker.validate_manifest(root, "manifest.json")


def codes(result):
    return {f["code"] for f in result["findings"]}


def test_synthetic_valid(tmp_path):
    result = run(tmp_path, [entry()])
    assert result["status"] == "PASS"
    assert result["checked"] == 1
    assert result["official_verification"] == "not_performed"


@pytest.mark.parametrize("kind,split", [("synthetic", "test"), ("diagnostic", "train"),
                                       ("official", "train"), ("diagnostic", "test")])
def test_no_promoting_to_heldout(tmp_path, kind, split):
    result = run(tmp_path, [entry(evidence_kind=kind, split=split, intended_use="official_heldout")])
    assert result["status"] == "FAIL"
    assert "ineligible_official" in codes(result)


@pytest.mark.parametrize("refs", [None, [], "source.md", [{"role": "source", "path": "absent"}]])
def test_missing_evidence(tmp_path, refs):
    assert run(tmp_path, [entry(evidence_refs=refs)])["status"] == "FAIL"


@pytest.mark.parametrize("kind", [None, "unknown", "", {}, []])
def test_kind_fails_closed(tmp_path, kind):
    assert run(tmp_path, [entry(evidence_kind=kind)])["status"] == "FAIL"


def test_omitted_kind(tmp_path):
    value = entry()
    del value["evidence_kind"]
    assert run(tmp_path, [value])["status"] == "FAIL"


@pytest.mark.parametrize("complete", [False, True])
def test_official_never_certified(tmp_path, complete):
    refs = [{"role": role, "path": "source.md"}
            for role in (["source", "review", "scope"] if complete else ["source"])]
    result = run(tmp_path, [entry(evidence_kind="official", split="test",
                                 intended_use="official_heldout", evidence_refs=refs)])
    assert result["status"] == "UNVERIFIED"
    assert "official_unverified" in codes(result)
    assert ("missing_official_references" in codes(result)) is not complete


def test_conflicting_manifest_and_ids(tmp_path):
    result = run(tmp_path, [entry(), entry(split="train", evidence_kind="diagnostic")])
    assert {"conflicting_artifact", "duplicate_result_id"} <= codes(result)
    assert len({f["id"] for f in result["findings"]}) == len(result["findings"])
    assert all(f["reason"] and f["result_id"] == "demo" for f in result["findings"])


@pytest.mark.parametrize("path", ["../outside", "/etc/passwd", "https://example.com/a",
                                  "C:/a", "a\\b", ".env", "./result.json", "folder/../result.json",
                                  "missing", "", None, [], "bad\x00name"])
def test_unsafe_or_missing_paths(tmp_path, path):
    assert "invalid_artifact" in codes(run(tmp_path, [entry(artifact_path=path)]))


def test_symlink_file_and_parent(tmp_path):
    (tmp_path / "alias").symlink_to(tmp_path, target_is_directory=True)
    (tmp_path / "link.json").symlink_to(tmp_path / "result.json")
    for path in ("alias/result.json", "link.json"):
        assert "invalid_artifact" in codes(run(tmp_path, [entry(artifact_path=path)]))


def test_directory_not_artifact(tmp_path):
    (tmp_path / "folder").mkdir()
    assert "invalid_artifact" in codes(run(tmp_path, [entry(artifact_path="folder")]))


@pytest.mark.parametrize("split", ["validation", "unknown", None, []])
def test_invalid_split(tmp_path, split):
    assert "invalid_split" in codes(run(tmp_path, [entry(split=split)]))


@pytest.mark.parametrize("raw", ['{"version":1,"version":1,"results":[]}', 'null',
                                 '{"version":true,"results":[]}', '{',
                                 '{"version":1,"results":[]}'])
def test_bad_manifest(tmp_path, raw):
    (tmp_path / "manifest.json").write_text(raw)
    assert checker.validate_manifest(tmp_path, "manifest.json")["status"] == "FAIL"


def test_malformed_entries_do_not_crash(tmp_path):
    result = run(tmp_path, [None, [], entry(result_id=[], split={}, intended_use=[])])
    assert result["status"] == "FAIL"
    assert result["checked"] == 3


def test_cli_exit_codes(tmp_path, capsys):
    for value, expected in [(entry(), 0), (entry(evidence_kind="unknown"), 1),
                            (entry(evidence_kind="official", split="test"), 2)]:
        run(tmp_path, [value])
        assert checker.main(["--root", str(tmp_path), "--manifest", "manifest.json"]) == expected
        assert json.loads(capsys.readouterr().out)["status"] in {"PASS", "FAIL", "UNVERIFIED"}


def test_shipped_example_readonly():
    root = Path(__file__).resolve().parents[1]
    assert checker.validate_manifest(root, "examples/result_evidence_manifest_offline.json")["status"] == "PASS"
