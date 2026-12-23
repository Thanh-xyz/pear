"""Portable synthetic-only artifact rehearsal; all bundles live in tmp_path."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys

import pytest

from examples.portable_presentation_bundle_offline import (
    SYNTHETIC_ROWS, create_bundle, read_bundle,
)
from scripts.check_document_links import check_document_links
from scripts.check_offline_artifact_bundle import validate_bundle


SCRIPT = (Path(__file__).resolve().parents[1]
          / "examples/portable_presentation_bundle_offline.py")
DECLARED = {"README.md", "docs/guide.md", "data/examples.json"}


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes()
            for p in root.rglob("*") if p.is_file()}


@pytest.fixture
def moved(tmp_path, monkeypatch):
    source = create_bundle(tmp_path / "original")
    before = validate_bundle(source, source / "manifest.json")
    copied = tmp_path / "bản sao có dấu cách" / "gói trình bày"
    shutil.copytree(source, copied)
    unrelated = tmp_path / "unrelated cwd"
    unrelated.mkdir()
    monkeypatch.chdir(unrelated)
    return source, copied, before


def test_declared_synthetic_only_and_relative_manifest(tmp_path):
    root = create_bundle(tmp_path / "bundle")
    files = snapshot(root)
    assert set(files) == DECLARED | {"manifest.json"}
    mapping = json.loads(files["manifest.json"])
    assert set(mapping) == DECLARED
    for name, digest in mapping.items():
        assert not PurePosixPath(name).is_absolute()
        assert ".." not in PurePosixPath(name).parts
        assert hashlib.sha256(files[name]).hexdigest() == digest
    assert read_bundle(root) == {
        "synthetic": True, "usage": None, "cost_usd": None,
        "records": list(SYNTHETIC_ROWS),
    }


def test_copy_preserves_content_hashes_and_validation(moved):
    source, copied, before = moved
    original = snapshot(source)
    after = validate_bundle(copied, copied / "manifest.json")
    assert before == after
    assert after["status"] == "OK"
    assert after["counts"] == dict(checked=3, missing=0, mismatch=0, invalid=0)
    assert after["unverified"] == []
    assert after["errors"] == []
    assert snapshot(copied) == original == snapshot(source)
    assert read_bundle(copied) == read_bundle(source)


def test_internal_document_links_before_and_after_copy(moved):
    source, copied, _ = moved
    documents = ("README.md", "docs/guide.md")
    before = check_document_links(source, documents)
    after = check_document_links(copied, documents)
    assert before == after
    assert after["status"] == "PASS"
    assert after["counts"]["checked"] == 5
    assert after["findings"] == []


@pytest.mark.parametrize("mode,status,checked,missing,mismatch", [
    ("tamper", "MISMATCH", 3, 0, 1),
    ("remove", "MISSING", 2, 1, 0),
])
def test_negative_controls_only_in_separate_copies(
        moved, tmp_path, mode, status, checked, missing, mismatch):
    source, copied, before = moved
    untouched = snapshot(copied)
    negative = tmp_path / f"bản lỗi {mode}"
    shutil.copytree(copied, negative)
    target = negative / "data/examples.json"
    if mode == "tamper":
        target.write_text('{"synthetic": false}', encoding="utf-8")
    else:
        target.unlink()
    result = validate_bundle(negative, negative / "manifest.json")
    assert result["status"] == status
    assert result["counts"] == dict(
        checked=checked, missing=missing, mismatch=mismatch, invalid=0)
    assert len(result["entries"]) == checked + missing == 3
    assert {e["path"]: e["status"] for e in result["entries"]} == {
        "README.md": "match", "docs/guide.md": "match",
        "data/examples.json": "mismatch" if mode == "tamper" else "missing",
    }
    assert result["unverified"] == []
    assert snapshot(copied) == untouched == snapshot(source)
    assert validate_bundle(source, source / "manifest.json") == before


def test_reader_cli_without_repo_cwd_or_import_path(moved):
    _, copied, _ = moved
    result = subprocess.run(
        [sys.executable, "-I", str(SCRIPT), "read", "--bundle-root", str(copied)],
        check=True, capture_output=True, text=True, timeout=15)
    assert json.loads(result.stdout) == read_bundle(copied)
    assert result.stderr == ""


def test_refuses_existing_destination_without_changing_files(tmp_path):
    root = create_bundle(tmp_path / "bundle")
    before = snapshot(root)
    with pytest.raises(FileExistsError):
        create_bundle(root)
    assert snapshot(root) == before
