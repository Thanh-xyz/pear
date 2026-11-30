"""Pinned raw Hugging Face snapshots; no model calls or environment/key loading.

Raw repository bytes are retained. Metadata and pandas views describe provenance,
not data quality. No remote dataset Python is executed and images are not decoded.
"""
from __future__ import annotations

from datetime import datetime, timezone
from contextlib import contextmanager
from fnmatch import fnmatchcase
from hashlib import sha1, sha256
from importlib.metadata import version
import json
import os
from pathlib import Path, PurePosixPath
import re
import tempfile
from urllib.parse import quote

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
SUBJECTS = ["algebra", "counting_and_probability", "geometry", "intermediate_algebra",
            "number_theory", "prealgebra", "precalculus"]
MAX_BYTES = 500_000_000
SHA = re.compile(r"[0-9a-f]{40}")
REQUIRED_COLUMNS = {
    "vimathqa": {"question", "answer", "right_choice", "choices"},
    "vigsm8k": {"question", "answer", "index"},
    "vnhsge": {"id", "question", "choice", "explanation"},
    "math_vi": {"problem", "solution", "level", "type"},
}


class SnapshotError(ValueError):
    """A snapshot could not be completed or verified; never includes HTTP bodies."""


def file_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _json_write(path: Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def _safe_relative(value: str) -> str:
    p = PurePosixPath(value)
    if not value or p.is_absolute() or ".." in p.parts or "\\" in value or "\0" in value or str(p) != value:
        raise SnapshotError("Invalid relative snapshot file path")
    return value


def _local_file(root: Path, value: str) -> Path:
    target = root / _safe_relative(value)
    # Reject links even when they point within the snapshot: retained bytes must be local.
    if any(part.is_symlink() for part in [target, *target.parents] if part != root.parent):
        raise SnapshotError("Linked snapshot path is not allowed")
    if not target.resolve().is_relative_to(root.resolve()):
        raise SnapshotError("Snapshot path escapes its directory")
    return target


def _session() -> requests.Session:
    session = requests.Session()
    # Public unauthenticated requests; do not consult netrc or environment credentials.
    session.trust_env = False
    return session


def _request(session, url: str, *, stream: bool = False):
    for attempt in range(3):
        try:
            response = session.get(url, timeout=(15, 90), stream=stream)
        except requests.RequestException:
            if attempt == 2:
                raise SnapshotError("Public Hugging Face request failed after 3 attempts") from None
            continue
        if response.status_code == 200:
            return response
        response.close()
        if response.status_code not in {429, 500, 502, 503, 504} or attempt == 2:
            raise SnapshotError(f"Public Hugging Face request failed: HTTP {response.status_code}")
    raise SnapshotError("Public Hugging Face request failed")


def _scope(source: str, cfg: dict) -> list[tuple[str, str]]:
    if source not in REQUIRED_COLUMNS:
        raise SnapshotError("Unsupported source")
    if source == "math_vi":
        configs = cfg.get("snapshot_configs", SUBJECTS)
        splits = cfg.get("snapshot_splits", ["train"])
    else:
        configs = [cfg.get("config", "default")]
        splits = cfg.get("splits", [])
    if not configs or not splits or not all(isinstance(x, str) and x for x in [*configs, *splits]):
        raise SnapshotError("Snapshot configs and splits must be non-empty strings")
    if len(configs) != len(set(configs)) or len(splits) != len(set(splits)):
        raise SnapshotError("Duplicate configured snapshot partition")
    return [(config, split) for config in configs for split in splits]


def _patterns(source: str, config: str, split: str, card: dict) -> list[str]:
    configs = card.get("configs", [])
    for group in configs:
        if group.get("config_name") == config:
            for data in group.get("data_files", []):
                if data.get("split") == split:
                    paths = data["path"]
                    return paths if isinstance(paths, list) else [paths]
    # This repository's JSON files are discovered by the same filenames as datasets.
    if source == "vigsm8k" and config == "default" and split in {"train", "test"}:
        return [f"vi_{split}.json"]
    raise SnapshotError("Configured partition has no explicit raw file mapping")


def _expected_count(card: dict, config: str, split: str) -> int | None:
    infos = card.get("dataset_info", [])
    if isinstance(infos, dict):
        infos = [infos]
    for info in infos:
        if info.get("config_name", "default") == config:
            for row in info.get("splits", []):
                if row.get("name") == split:
                    return row.get("num_examples")
    return None


def resolve_source_plan(source: str, cfg: dict, *, session=None, max_bytes: int = MAX_BYTES) -> dict:
    """Resolve one repo SHA, then obtain all metadata/file mappings at that SHA."""
    scope = _scope(source, cfg)
    repo = cfg.get("hf_id", "")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise SnapshotError("Invalid Hugging Face repository id")
    revision = cfg.get("revision")
    if revision is not None and not SHA.fullmatch(revision):
        raise SnapshotError("revision must be a full 40-character commit SHA")
    owned = session is None
    session = session or _session()
    try:
        if revision is None:
            response = _request(session, f"https://huggingface.co/api/datasets/{repo}")
            with response:
                revision = response.json()["sha"]
        if not isinstance(revision, str) or not SHA.fullmatch(revision):
            raise SnapshotError("Hugging Face did not return a full immutable commit SHA")
        url = f"https://huggingface.co/api/datasets/{repo}/revision/{revision}?blobs=true"
        with _request(session, url) as response:
            metadata = response.json()
        if metadata.get("sha") != revision:
            raise SnapshotError("Pinned metadata revision mismatch")
        card = metadata.get("cardData") or {}
        siblings = {x["rfilename"]: x for x in metadata.get("siblings", [])}
        partitions, selected = [], set()
        for config, split in scope:
            patterns = _patterns(source, config, split, card)
            names = sorted(name for name in siblings if any(fnmatchcase(name, pattern) for pattern in patterns))
            if not names or any(Path(name).suffix not in {".parquet", ".json", ".jsonl"} for name in names):
                raise SnapshotError("Configured partition is missing supported raw files")
            selected.update(names)
            partitions.append({"config": config, "split": split, "files": names,
                               "card_num_rows": _expected_count(card, config, split)})
        # Keep pinned card/license/attributes alongside data, not the rest of the repository.
        selected.update(name for name in siblings if name in {"README.md", ".gitattributes"}
                        or Path(name).name.lower() in {"license", "license.md", "license.txt", "copying"})
        files = []
        for name in sorted(selected):
            _safe_relative(name)
            item = siblings[name]
            size = item.get("size")
            if type(size) is not int or size < 0:
                raise SnapshotError("Selected file size is unknown; cannot enforce download cap")
            files.append({"path": name, "size_bytes": size, "git_blob_sha1": item.get("blobId"),
                          "upstream_sha256": (item.get("lfs") or {}).get("sha256")})
        total = sum(item["size_bytes"] for item in files)
        if type(max_bytes) is not int or max_bytes < 1 or total > max_bytes:
            raise SnapshotError("Selected download exceeds byte cap")
        return {"source": source, "hf_id": repo, "revision": revision, "partitions": partitions,
                "files": files, "download_bytes": total, "metadata": metadata, "metadata_url": url}
    except (KeyError, TypeError, json.JSONDecodeError):
        raise SnapshotError("Invalid public repository metadata") from None
    finally:
        if owned:
            session.close()


def _read_raw(path: Path) -> pd.DataFrame:
    if path.suffix == ".parquet":
        return pd.read_parquet(path)
    # json.load avoids pandas' default numeric and date inference on gold/ID strings.
    with path.open(encoding="utf-8") as stream:
        rows = [json.loads(line) for line in stream if line.strip()] if path.suffix == ".jsonl" else json.load(stream)
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise SnapshotError("Raw JSON is not an array of records")
    return pd.DataFrame(rows, dtype=object)


def _partition_frame(root: Path, partition: dict) -> pd.DataFrame:
    frames = [_read_raw(_local_file(root, name)) for name in partition["files"]]
    return pd.concat(frames, ignore_index=True)


def _schema(frame: pd.DataFrame) -> list[dict]:
    return [{"name": str(name), "dtype": str(dtype)} for name, dtype in frame.dtypes.items()]


def _describe_partitions(root: Path, source: str, partitions: list[dict]) -> list[dict]:
    described = []
    for item in partitions:
        frame = _partition_frame(root, item)
        if not REQUIRED_COLUMNS[source].issubset(frame.columns):
            raise SnapshotError("Downloaded partition is missing required source columns")
        if item.get("card_num_rows") is not None and len(frame) != item["card_num_rows"]:
            raise SnapshotError("Downloaded row count differs from the pinned dataset card")
        id_column = next((name for name in ["id", "index"] if name in frame.columns), None)
        described.append({**item, "num_rows": len(frame), "schema": _schema(frame),
                          "raw_id_column": id_column,
                          "row_locator": "config/split/zero_based_row_index",
                          "raw_id_policy": "native_column_as_string" if id_column else "zero_based_row_index_as_string"})
    return described


def _download(plan: dict, item: dict, root: Path, session) -> dict:
    target = _local_file(root, item["path"])
    target.parent.mkdir(parents=True, exist_ok=True)
    url = f"https://huggingface.co/datasets/{plan['hf_id']}/resolve/{plan['revision']}/{quote(item['path'], safe='/')}"
    digest = sha256()
    git_digest = sha1(f"blob {item['size_bytes']}\0".encode())
    size = 0
    try:
        with _request(session, url, stream=True) as response, target.open("xb") as out:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                size += len(chunk)
                if size > item["size_bytes"]:
                    raise SnapshotError("Downloaded file exceeds the pinned metadata size")
                out.write(chunk)
                digest.update(chunk)
                git_digest.update(chunk)
    except requests.RequestException:
        raise SnapshotError("Public raw download failed; final snapshot was not published") from None
    if size != item["size_bytes"]:
        raise SnapshotError("Downloaded file size differs from pinned metadata")
    if item["upstream_sha256"]:
        if digest.hexdigest() != item["upstream_sha256"]:
            raise SnapshotError("Downloaded LFS file hash differs from pinned metadata")
    elif item["git_blob_sha1"] and git_digest.hexdigest() != item["git_blob_sha1"]:
        raise SnapshotError("Downloaded git blob hash differs from pinned metadata")
    return {**item, "sha256": digest.hexdigest(), "url": url, "role": "raw_data" if target.suffix in {".parquet", ".json", ".jsonl"} else "source_document"}


def verify_snapshot(snapshot_dir: str | Path, *, source: str | None = None, cfg: dict | None = None) -> dict:
    """Verify retained bytes, row counts and schema entirely offline; never writes."""
    root = Path(snapshot_dir).absolute()
    issues = []
    manifest = {}
    manifest_hash = None
    try:
        if root.is_symlink():
            raise SnapshotError("Snapshot directory is a symlink")
        manifest_path = _local_file(root, "manifest.json")
        manifest_hash = file_sha256(manifest_path)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict) or not isinstance(manifest.get("partitions"), list) or not isinstance(manifest.get("files"), list):
            manifest = {}
            raise SnapshotError("Invalid snapshot manifest structure")
        if not isinstance(manifest.get("revision"), str):
            raise SnapshotError("Invalid snapshot revision type")
        if manifest.get("schema_version") != 1 or not SHA.fullmatch(manifest.get("revision", "")):
            raise SnapshotError("Invalid snapshot manifest identity/schema")
        manifest_source = manifest["source"]
        if manifest_source not in REQUIRED_COLUMNS or root.name != manifest["revision"] or root.parent.name != manifest_source:
            raise SnapshotError("Snapshot directory does not match its source/revision")
        if source is not None and source != manifest_source:
            raise SnapshotError("Configured source differs from manifest")
        source = manifest_source
        if cfg is not None:
            if cfg["hf_id"] != manifest["hf_id"] or cfg.get("revision", manifest["revision"]) != manifest["revision"]:
                raise SnapshotError("Configured repository/revision differs from manifest")
            if set(_scope(source, cfg)) != {(p["config"], p["split"]) for p in manifest["partitions"]}:
                raise SnapshotError("Configured partition scope differs from manifest")
        expected = set()
        for item in manifest["files"]:
            name = item["path"]
            if name in expected:
                raise SnapshotError("Duplicate manifest file path")
            expected.add(name)
            path = _local_file(root, name)
            if not path.is_file() or path.stat().st_size != item["size_bytes"] or file_sha256(path) != item["sha256"]:
                issues.append(f"File byte/hash mismatch: {name}")
            if item.get("upstream_sha256") and item["upstream_sha256"] != item["sha256"]:
                issues.append(f"Upstream LFS hash mismatch: {name}")
        actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
        if actual != expected | {"manifest.json"}:
            issues.append("Snapshot has unlisted or missing files")
        if not issues:
            partitions = manifest["partitions"]
            keys = [(p["config"], p["split"]) for p in partitions]
            if not partitions or len(keys) != len(set(keys)):
                raise SnapshotError("Missing or duplicate snapshot partitions")
            raw_files = {item["path"] for item in manifest["files"] if item["role"] == "raw_data"}
            if raw_files != {name for p in partitions for name in p["files"]}:
                raise SnapshotError("Raw files and partition assignments differ")
            described = _describe_partitions(root, source, partitions)
            if described != partitions:
                issues.append("Partition row counts/schema/locators differ from retained data")
            api = json.loads(_local_file(root, "metadata.json").read_text())
            if not isinstance(api, dict):
                raise SnapshotError("Invalid pinned repository metadata")
            if api.get("sha") != manifest["revision"] or api.get("id") != manifest["hf_id"]:
                issues.append("Pinned metadata does not match manifest identity")
            if type(manifest.get("num_rows")) is not int or manifest["num_rows"] != sum(p["num_rows"] for p in partitions):
                issues.append("Manifest total rows differ from its partitions")
            upstream_files = [item for item in manifest["files"] if item["role"] != "repository_metadata"]
            if type(manifest.get("download_bytes")) is not int or manifest["download_bytes"] != sum(item["size_bytes"] for item in upstream_files):
                issues.append("Manifest download bytes differ from retained repository files")
            declared = (api.get("cardData") or {}).get("license")
            license_info = manifest["license"]
            if not isinstance(license_info, dict):
                raise SnapshotError("Invalid manifest license structure")
            expected_status = "declared_in_pinned_card" if declared else "unknown"
            if license_info.get("declared") != declared or license_info.get("status") != expected_status:
                issues.append("Manifest license differs from pinned card metadata")
            siblings = {item["rfilename"]: item for item in api["siblings"]}
            for part in partitions:
                expected_files = sorted(name for name in siblings if any(fnmatchcase(name, pattern) for pattern in _patterns(source, part["config"], part["split"], api.get("cardData") or {})))
                if part["files"] != expected_files or part.get("card_num_rows") != _expected_count(api.get("cardData") or {}, part["config"], part["split"]):
                    issues.append("Partition differs from pinned repository metadata")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        issues.append("Snapshot manifest, paths or data are invalid")
    safe_partitions = manifest.get("partitions", [])
    if not isinstance(safe_partitions, list):
        safe_partitions = []
    return {"status": "PASS" if not issues else "FAIL", "scope": "raw_integrity_only",
            "source": manifest.get("source"), "revision": manifest.get("revision"),
            "snapshot_dir": str(root), "manifest_sha256": manifest_hash,
            "num_rows": sum(p.get("num_rows", 0) for p in safe_partitions if isinstance(p, dict) and type(p.get("num_rows")) is int),
            "issues": issues}


@contextmanager
def _snapshot_lock(parent: Path, revision: str):
    """A finite exclusive writer lock shared by CLI invocations; no stale-lock cleanup."""
    lock = parent / f".{revision}.lock"
    try:
        lock.mkdir()
    except FileExistsError:
        raise SnapshotError("Snapshot writer lock exists; refusing concurrent write") from None
    try:
        yield
    finally:
        lock.rmdir()


def snapshot_source(source: str, cfg: dict, *, raw_root: str | Path = ROOT / "data/raw",
                    max_bytes: int = MAX_BYTES) -> dict:
    """Stage selected raw files then publish once; existing snapshots are only verified."""
    base = Path(raw_root).absolute()
    if base.is_symlink():
        raise SnapshotError("Raw root must not be a symlink")
    parent = base / source
    if parent.is_symlink():
        raise SnapshotError("Source directory must not be a symlink")
    with _session() as session:
        plan = resolve_source_plan(source, cfg, session=session, max_bytes=max_bytes)
        final = parent / plan["revision"]
        if final.exists() or final.is_symlink():
            result = verify_snapshot(final, source=source, cfg={**cfg, "revision": plan["revision"]})
            if result["status"] != "PASS":
                raise SnapshotError("Existing snapshot failed verification; refusing overwrite")
            existing = json.loads((final / "manifest.json").read_text())
            if [(p["config"], p["split"], p["files"]) for p in existing["partitions"]] != [(p["config"], p["split"], p["files"]) for p in plan["partitions"]] or existing["hf_id"] != plan["hf_id"]:
                raise SnapshotError("Existing snapshot scope differs; refusing overwrite")
            return {**result, "reused": True}
        parent.mkdir(parents=True, exist_ok=True)
        with _snapshot_lock(parent, plan["revision"]), tempfile.TemporaryDirectory(prefix=f".{plan['revision']}.staging-", dir=parent) as stage:
            if final.exists() or final.is_symlink():
                raise SnapshotError("Snapshot appeared before writer lock; refusing overwrite")
            staging = Path(stage)
            files = [_download(plan, item, staging, session) for item in plan["files"]]
            metadata_path = staging / "metadata.json"
            _json_write(metadata_path, plan["metadata"])
            files.append({"path": "metadata.json", "size_bytes": metadata_path.stat().st_size,
                          "sha256": file_sha256(metadata_path), "role": "repository_metadata",
                          "url": plan["metadata_url"]})
            partitions = _describe_partitions(staging, source, plan["partitions"])
            declared = (plan["metadata"].get("cardData") or {}).get("license")
            manifest = {"schema_version": 1, "source": source, "hf_id": plan["hf_id"],
                        "revision": plan["revision"], "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
                        "library_versions": {name: version(name) for name in ["pandas", "pyarrow", "requests", "datasets", "huggingface-hub"]},
                        "license": {"declared": declared, "status": "declared_in_pinned_card" if declared else "unknown",
                                    "evidence_path": "README.md" if (staging / "README.md").exists() else "metadata.json",
                                    "legal_review": "not_reviewed"},
                        "partitions": partitions, "files": files,
                        "num_rows": sum(p["num_rows"] for p in partitions),
                        "download_bytes": plan["download_bytes"],
                        "filtering": "none; configured raw partitions retained in full",
                        "quality_review": "not_reviewed", "translations_generated": False}
            _json_write(staging / "manifest.json", manifest)
            # No final directory is visible until every selected file/schema/count passed.
            os.rename(staging, final)
        result = verify_snapshot(final)
        if result["status"] != "PASS":
            raise SnapshotError("Published snapshot failed offline verification")
        return {**result, "reused": False}


def read_snapshot_frame(snapshot_dir: str | Path, config: str, split: str, *, verify: bool = True) -> pd.DataFrame:
    """Read source fields unchanged and add explicit row locators; never decode images."""
    root = Path(snapshot_dir).absolute()
    if verify and verify_snapshot(root)["status"] != "PASS":
        raise SnapshotError("Snapshot failed integrity verification")
    manifest = json.loads(_local_file(root, "manifest.json").read_text())
    parts = [p for p in manifest["partitions"] if p["config"] == config and p["split"] == split]
    if len(parts) != 1:
        raise SnapshotError("Requested config/split is absent or ambiguous")
    frame = _partition_frame(root, parts[0])
    columns = {"_source", "_source_revision", "_source_config", "_original_split", "_raw_row_index", "_raw_id"}
    if columns & set(frame.columns):
        raise SnapshotError("Source fields conflict with provenance metadata columns")
    id_column = parts[0]["raw_id_column"]
    raw_id = frame[id_column].astype("string") if id_column else pd.Series([str(i) for i in range(len(frame))], dtype="string")
    for key, value in {"_source": manifest["source"], "_source_revision": manifest["revision"],
                       "_source_config": config, "_original_split": split}.items():
        frame[key] = value
    frame["_raw_row_index"] = range(len(frame))
    frame["_raw_id"] = raw_id
    return frame


def snapshot_inventory(raw_root: str | Path = ROOT / "data/raw") -> pd.DataFrame:
    """Pandas manifest inventory for notebook/CLI; does not imply content QA."""
    rows = []
    for path in sorted(Path(raw_root).glob("*/*/manifest.json")):
        result = verify_snapshot(path.parent)
        if result["status"] != "PASS":
            raise SnapshotError("Inventory found an invalid snapshot")
        manifest = json.loads(path.read_text())
        for part in manifest["partitions"]:
            rows.append({"source": manifest["source"], "hf_id": manifest["hf_id"], "revision": manifest["revision"],
                         "config": part["config"], "split": part["split"], "num_rows": part["num_rows"],
                         "license": manifest["license"]["declared"] or "unknown",
                         "manifest_sha256": result["manifest_sha256"], "integrity_status": result["status"],
                         "snapshot_dir": str(path.parent)})
    return pd.DataFrame(rows, columns=["source", "hf_id", "revision", "config", "split", "num_rows", "license", "manifest_sha256", "integrity_status", "snapshot_dir"])
