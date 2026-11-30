"""Offline snapshot tests: pinning, fidelity, atomic failure and fail-closed reuse."""
from copy import deepcopy
from hashlib import sha1, sha256
import json
from pathlib import Path

import pandas as pd
import pytest
import yaml

from src import data_sources as ds
from scripts.fetch_data import main

REV = "a" * 40


class Response:
    def __init__(self, content, status=200):
        self.content = content
        self.status_code = status
    def __enter__(self): return self
    def __exit__(self, *args): self.close()
    def close(self): pass
    def json(self): return json.loads(self.content)
    def iter_content(self, chunk_size):
        for offset in range(0, len(self.content), chunk_size):
            yield self.content[offset:offset + chunk_size]


class Session:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []
    def __enter__(self): return self
    def __exit__(self, *args): self.close()
    def close(self): pass
    def get(self, url, **kwargs):
        self.calls.append(url)
        if url not in self.responses:
            raise AssertionError("Unexpected network request: " + url)
        return self.responses[url]


def fake_repo(tmp_path, monkeypatch):
    repo = "fixture/vi_gsm8k"
    payloads = {
        "vi_train.json": json.dumps([{"index": 7, "question": "Tính x² + \\frac{1}{23}", "answer": "001.20", "explanation": "đúng"}], ensure_ascii=False).encode(),
        "vi_test.json": json.dumps([{"index": 0, "question": "ngày 2020-01-01", "answer": "0.0000001", "explanation": ""}], ensure_ascii=False).encode(),
        "README.md": b"---\nlicense: mit\n---\n",
    }
    metadata = {"id": repo, "sha": REV, "cardData": {"license": "mit"},
                "siblings": [{"rfilename": name, "size": len(data), "blobId": sha1(f"blob {len(data)}\0".encode() + data).hexdigest()} for name, data in payloads.items()]}
    responses = {f"https://huggingface.co/api/datasets/{repo}/revision/{REV}?blobs=true": Response(json.dumps(metadata).encode()),
                 f"https://huggingface.co/api/datasets/{repo}": Response(json.dumps({"sha": REV}).encode())}
    responses.update({f"https://huggingface.co/datasets/{repo}/resolve/{REV}/{name}": Response(data) for name, data in payloads.items()})
    session = Session(responses)
    monkeypatch.setattr(ds, "_session", lambda: session)
    cfg = {"hf_id": repo, "revision": REV, "splits": ["train", "test"]}
    root = tmp_path / "raw"
    return cfg, root, session, metadata, payloads


def save_snapshot(tmp_path, monkeypatch):
    cfg, root, session, metadata, payloads = fake_repo(tmp_path, monkeypatch)
    result = ds.snapshot_source("vigsm8k", cfg, raw_root=root)
    return cfg, root / "vigsm8k" / REV, session, result


def test_pinned_bytes_rows_and_string_provenance_are_preserved(tmp_path, monkeypatch):
    cfg, root, session, metadata, payloads = fake_repo(tmp_path, monkeypatch)
    result = ds.snapshot_source("vigsm8k", cfg, raw_root=root)
    snapshot = root / "vigsm8k" / REV
    assert result["status"] == "PASS" and result["num_rows"] == 2
    assert result["reused"] is False
    for name, data in payloads.items():
        assert (snapshot / name).read_bytes() == data
    frame = ds.read_snapshot_frame(snapshot, "default", "train")
    assert frame.iloc[0]["answer"] == "001.20"
    assert frame.iloc[0]["index"] == 7
    assert frame.iloc[0]["question"] == "Tính x² + \\frac{1}{23}"
    assert frame.iloc[0]["_raw_id"] == "7"
    assert str(frame["_raw_id"].dtype) == "string"
    assert frame.iloc[0]["_raw_row_index"] == 0
    assert all(REV in url for url in session.calls)
    assert ds.snapshot_inventory(root)["num_rows"].sum() == 2


def test_resolve_head_once_then_every_request_uses_commit(tmp_path, monkeypatch):
    cfg, root, session, _, _ = fake_repo(tmp_path, monkeypatch)
    del cfg["revision"]
    ds.snapshot_source("vigsm8k", cfg, raw_root=root)
    assert session.calls[0] == "https://huggingface.co/api/datasets/fixture/vi_gsm8k"
    assert all(REV in url for url in session.calls[1:])


def test_valid_existing_snapshot_is_read_only_and_reused(tmp_path, monkeypatch):
    cfg, snapshot, session, _ = save_snapshot(tmp_path, monkeypatch)
    before = {p.relative_to(snapshot): p.read_bytes() for p in snapshot.rglob("*") if p.is_file()}
    previous = len(session.calls)
    result = ds.snapshot_source("vigsm8k", cfg, raw_root=snapshot.parent.parent)
    assert result["reused"] is True
    assert len(session.calls) == previous + 1  # pinned metadata, no repeated file downloads
    assert before == {p.relative_to(snapshot): p.read_bytes() for p in snapshot.rglob("*") if p.is_file()}


def test_reuse_corruption_fails_without_overwrite(tmp_path, monkeypatch):
    cfg, snapshot, session, _ = save_snapshot(tmp_path, monkeypatch)
    (snapshot / "vi_train.json").write_bytes(b"corrupt")
    assert ds.verify_snapshot(snapshot)["status"] == "FAIL"
    with pytest.raises(ds.SnapshotError, match="refusing overwrite"):
        ds.snapshot_source("vigsm8k", cfg, raw_root=snapshot.parent.parent)
    assert (snapshot / "vi_train.json").read_bytes() == b"corrupt"


def test_existing_snapshot_wrong_requested_scope_is_rejected(tmp_path, monkeypatch):
    cfg, snapshot, _, _ = save_snapshot(tmp_path, monkeypatch)
    cfg["splits"] = ["train"]
    assert ds.verify_snapshot(snapshot, source="vigsm8k", cfg=cfg)["status"] == "FAIL"
    with pytest.raises(ds.SnapshotError):
        ds.snapshot_source("vigsm8k", cfg, raw_root=snapshot.parent.parent)


def test_byte_cap_is_checked_before_raw_download(tmp_path, monkeypatch):
    cfg, root, session, _, _ = fake_repo(tmp_path, monkeypatch)
    with pytest.raises(ds.SnapshotError, match="byte cap"):
        ds.snapshot_source("vigsm8k", cfg, raw_root=root, max_bytes=1)
    assert all("resolve" not in url for url in session.calls)
    assert not root.exists()


def test_truncated_download_does_not_publish_or_leave_lock(tmp_path, monkeypatch):
    cfg, root, session, _, _ = fake_repo(tmp_path, monkeypatch)
    session.responses[f"https://huggingface.co/datasets/{cfg['hf_id']}/resolve/{REV}/vi_train.json"] = Response(b"[]")
    with pytest.raises(ds.SnapshotError, match="size differs"):
        ds.snapshot_source("vigsm8k", cfg, raw_root=root)
    assert not (root / "vigsm8k" / REV).exists()
    assert list((root / "vigsm8k").iterdir()) == []


def test_upstream_hash_mismatch_does_not_publish(tmp_path, monkeypatch):
    cfg, root, session, meta, _ = fake_repo(tmp_path, monkeypatch)
    meta["siblings"][0]["lfs"] = {"sha256": "0" * 64}
    session.responses[f"https://huggingface.co/api/datasets/{cfg['hf_id']}/revision/{REV}?blobs=true"] = Response(json.dumps(meta).encode())
    with pytest.raises(ds.SnapshotError, match="LFS"):
        ds.snapshot_source("vigsm8k", cfg, raw_root=root)
    assert not (root / "vigsm8k" / REV).exists()


def test_unknown_license_is_not_inferred(tmp_path, monkeypatch):
    cfg, root, session, meta, _ = fake_repo(tmp_path, monkeypatch)
    meta["cardData"] = {}
    session.responses[f"https://huggingface.co/api/datasets/{cfg['hf_id']}/revision/{REV}?blobs=true"] = Response(json.dumps(meta).encode())
    ds.snapshot_source("vigsm8k", cfg, raw_root=root)
    license_info = json.loads((root / "vigsm8k" / REV / "manifest.json").read_text())["license"]
    assert license_info["declared"] is None and license_info["status"] == "unknown"


def test_parquet_raw_unicode_and_image_bytes_not_decoded(tmp_path):
    path = tmp_path / "source.parquet"
    pd.DataFrame([{"id": "001", "choice": "B", "question": "x² × 21", "image_question": {"bytes": b"raw image", "path": None}}]).to_parquet(path)
    frame = ds._read_raw(path)
    assert frame.iloc[0]["id"] == "001"
    assert frame.iloc[0]["question"] == "x² × 21"
    assert frame.iloc[0]["image_question"]["bytes"] == b"raw image"


@pytest.mark.parametrize("name", ["../outside.json", "/absolute.json", "a/../b.json", "a\\b.json", "nul\0.json"])
def test_reject_file_paths_outside_snapshot(name):
    with pytest.raises(ds.SnapshotError):
        ds._safe_relative(name)


def test_verifier_detects_extra_files_and_schema_tamper(tmp_path, monkeypatch):
    _, snapshot, _, _ = save_snapshot(tmp_path, monkeypatch)
    (snapshot / "extra").write_text("data")
    assert ds.verify_snapshot(snapshot)["status"] == "FAIL"
    (snapshot / "extra").unlink()
    manifest = json.loads((snapshot / "manifest.json").read_text())
    manifest["partitions"][0]["num_rows"] = 9
    (snapshot / "manifest.json").write_text(json.dumps(manifest))
    assert ds.verify_snapshot(snapshot)["status"] == "FAIL"


def test_verifier_rejects_symlink_without_reading_target(tmp_path, monkeypatch):
    _, snapshot, _, _ = save_snapshot(tmp_path, monkeypatch)
    target = snapshot / "vi_train.json"
    target.unlink()
    target.symlink_to(tmp_path / "private")
    assert ds.verify_snapshot(snapshot)["status"] == "FAIL"


def test_cli_verify_is_offline_and_scope_checked(tmp_path, monkeypatch, capsys):
    cfg, snapshot, _, _ = save_snapshot(tmp_path, monkeypatch)
    config = tmp_path / "config.yaml"
    config.write_text(yaml.safe_dump({"sources": {"vigsm8k": cfg}}))
    monkeypatch.setattr(ds, "_session", lambda: pytest.fail("verify must be offline"))
    args = ["--config", str(config), "--raw-root", str(snapshot.parent.parent), "--verify-only", "--json"]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["snapshots"][0]["num_rows"] == 2
    cfg["splits"] = ["test"]
    config.write_text(yaml.safe_dump({"sources": {"vigsm8k": cfg}}))
    assert main(args) == 1


def test_writer_lock_prevents_concurrent_publish(tmp_path, monkeypatch):
    cfg, root, _, _, _ = fake_repo(tmp_path, monkeypatch)
    source_root = root / "vigsm8k"
    source_root.mkdir(parents=True)
    (source_root / f".{REV}.lock").mkdir()
    with pytest.raises(ds.SnapshotError, match="writer lock"):
        ds.snapshot_source("vigsm8k", cfg, raw_root=root)
    assert not (source_root / REV).exists()


@pytest.mark.parametrize("mutation", ["rows", "bytes", "license", "status"])
def test_verifier_checks_derived_manifest_provenance(tmp_path, monkeypatch, mutation):
    cfg, snapshot, _, _ = save_snapshot(tmp_path, monkeypatch)
    manifest_path = snapshot / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    if mutation == "rows":
        manifest["num_rows"] = 999
    elif mutation == "bytes":
        manifest["download_bytes"] = 0
    elif mutation == "license":
        manifest["license"]["declared"] = "unrelated-license"
    else:
        manifest["license"]["status"] = "unknown"
    manifest_path.write_text(json.dumps(manifest))
    assert ds.verify_snapshot(snapshot, source="vigsm8k", cfg=cfg)["status"] == "FAIL"


@pytest.mark.parametrize("malformed", [[], None, {"partitions": None}, {"partitions": [0], "files": [], "revision": REV}, {"partitions": [], "files": [], "revision": None}])
def test_malformed_manifest_is_fail_not_traceback(tmp_path, malformed):
    folder = tmp_path / "vigsm8k" / REV
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps(malformed))
    assert ds.verify_snapshot(folder)["status"] == "FAIL"


def test_cli_partial_failure_retains_completed_results(tmp_path, monkeypatch, capsys):
    import scripts.fetch_data as cli
    cfg = {"sources": {"vigsm8k": {}, "vnhsge": {}}}
    config = tmp_path / "config.yaml"
    config.write_text(yaml.safe_dump(cfg, sort_keys=False))
    def fetch(name, source_cfg, **kwargs):
        if name == "vnhsge": raise ds.SnapshotError("untrusted external body must not be echoed")
        folder = tmp_path / "raw" / name / REV
        folder.mkdir(parents=True)
        (folder / "manifest.json").write_text(json.dumps({"download_bytes": 5}))
        return {"source": name, "revision": REV, "status": "PASS", "num_rows": 2}
    monkeypatch.setattr(cli, "snapshot_source", fetch)
    assert main(["--config", str(config), "--raw-root", str(tmp_path / "raw"), "--json"]) == 1
    output = capsys.readouterr().out
    result = json.loads(output)
    assert result["snapshots"][0]["source"] == "vigsm8k"
    assert result["failed_source"] == "vnhsge"
    assert result["error_class"] == "SnapshotError"
    assert "untrusted external body" not in output
