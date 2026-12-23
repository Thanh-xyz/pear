"""Offline declaration-consistency gate; never certifies official results."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path, PureWindowsPath
import stat


EVIDENCE_KINDS = {"synthetic", "diagnostic", "official", "unknown"}
INTENDED_USES = {"illustration", "diagnostic", "official_heldout"}
SPLITS = {"train", "val", "test", "synthetic"}
REFERENCE_ROLES = {"source", "review", "scope"}


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _parts(name):
    if (not isinstance(name, str) or not name or "\\" in name
            or "\x00" in name or PureWindowsPath(name).drive):
        raise ValueError("invalid local path")
    parts = name.split("/")
    if any(p in {"", ".", ".."} for p in parts):
        raise ValueError("path must stay under root")
    reserved = {".secrets", ".ssh", ".aws", ".codex", ".opencode", "auth",
                "auth.json", "credentials", "credentials.json"}
    if any(p.lower().startswith(".env") or p.lower() in reserved
           or any(s in p.lower() for s in ("secret", "credential", "api_key"))
           or p.lower().endswith((".key", ".pem")) for p in parts):
        raise ValueError("credential-like paths forbidden")
    return parts


def _open(root_fd, name):
    """No symlinks, traversal, network, devices or FIFO reads (POSIX)."""
    parts = _parts(name)
    directory = os.dup(root_fd)
    try:
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                            dir_fd=directory)
            os.close(directory)
            directory = child
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                     dir_fd=directory)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            os.close(fd)
            raise ValueError("not a regular file")
        return os.fdopen(fd, "rb")
    finally:
        os.close(directory)


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def validate_manifest(root, manifest):
    """Manifest path relative to explicit root. Only manifest contents are read.

    PASS means consistent non-official declarations, not acceptance of evidence.
    Every official claim is UNVERIFIED even with existing review/scope files.
    """
    output = {"status": "FAIL", "checked": 0, "findings": [],
              "official_verification": "not_performed"}

    def issue(code, reason, result_id=None, severity="error"):
        output["findings"].append({"id": f"E{len(output['findings']) + 1:04d}",
                                   "result_id": result_id, "code": code,
                                   "reason": reason, "severity": severity})

    root_fd = None
    try:
        root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        with _open(root_fd, manifest) as handle:
            data = json.load(handle, object_pairs_hook=_pairs)
        if (not isinstance(data, dict) or set(data) != {"version", "results"}
                or type(data["version"]) is not int or data["version"] != 1
                or not isinstance(data["results"], list) or not data["results"]):
            raise ValueError("expected version=1 and nonempty results")
    except (OSError, ValueError, UnicodeError, RecursionError):
        if root_fd is not None:
            os.close(root_fd)
        issue("invalid_manifest", "Manifest unreadable, unsafe, duplicate-key or invalid schema")
        return output

    def local_file(name, code, rid):
        try:
            with _open(root_fd, name):
                pass
            return True
        except (OSError, ValueError):
            issue(code, "Expected existing regular local file under root; no symlinks", rid)
            return False

    ids, artifacts = set(), {}
    try:
        for index, entry in enumerate(data["results"]):
            output["checked"] += 1
            if not isinstance(entry, dict):
                issue("invalid_entry", f"Result at index {index} must be an object")
                continue
            rid = entry.get("result_id")
            if not _text(rid):
                issue("invalid_result_id", f"Nonempty string ID required at index {index}")
                rid = None
            elif rid in ids:
                issue("duplicate_result_id", "Result IDs must be unique", rid)
            else:
                ids.add(rid)
            required = {"result_id", "artifact_path", "split", "evidence_kind",
                        "intended_use", "evidence_refs"}
            if set(entry) != required:
                issue("entry_schema", "Exactly the six documented result fields required", rid)
            split, kind, use = (entry.get(k) for k in ("split", "evidence_kind", "intended_use"))
            # Type checks before set membership keep malformed JSON fail-closed.
            for value, allowed, code in ((split, SPLITS, "invalid_split"),
                                         (kind, EVIDENCE_KINDS, "invalid_evidence_kind"),
                                         (use, INTENDED_USES, "invalid_intended_use")):
                if not isinstance(value, str) or value not in allowed:
                    issue(code, "Missing or unsupported enum value", rid)
            if kind == "unknown":
                issue("unknown_evidence", "Unknown evidence is not acceptable provenance", rid)
            path = entry.get("artifact_path")
            if local_file(path, "invalid_artifact", rid):
                signature = (split, kind, use)
                if path in artifacts and artifacts[path] != signature:
                    issue("conflicting_artifact", "Same artifact has conflicting split/kind/use", rid)
                artifacts[path] = signature
            refs = entry.get("evidence_refs")
            roles = set()
            if not isinstance(refs, list) or not refs:
                issue("missing_evidence", "Nonempty evidence_refs required", rid)
            else:
                for ref in refs:
                    if (not isinstance(ref, dict) or set(ref) != {"role", "path"}
                            or not isinstance(ref.get("role"), str)
                            or ref["role"] not in REFERENCE_ROLES):
                        issue("invalid_reference", "Reference needs supported role and local path", rid)
                        continue
                    if local_file(ref["path"], "invalid_reference_path", rid):
                        roles.add(ref["role"])
            if "source" not in roles:
                issue("missing_source", "Existing source reference required", rid)
            if use == "official_heldout":
                if kind != "official" or split not in ("val", "test"):
                    issue("ineligible_official", "Official held-out use requires official kind and val/test split", rid)
            if split == "synthetic" and kind != "synthetic":
                issue("conflicting_kind_split", "Synthetic split cannot declare nonsynthetic evidence", rid)
            if kind == "official" or use == "official_heldout":
                missing = {"review", "scope"} - roles
                if missing:
                    issue("missing_official_references", "Missing existing review/scope reference(s): "
                          + ", ".join(sorted(missing)), rid, "unverified")
                issue("official_unverified", "Self-declared metadata and file existence cannot verify official provenance", rid, "unverified")
    finally:
        os.close(root_fd)
    if any(f["severity"] == "error" for f in output["findings"]):
        output["status"] = "FAIL"
    elif output["findings"]:
        output["status"] = "UNVERIFIED"
    else:
        output["status"] = "PASS"
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--manifest", required=True, help="Local path relative to root")
    args = parser.parse_args(argv)
    result = validate_manifest(args.root, args.manifest)
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return {"PASS": 0, "FAIL": 1, "UNVERIFIED": 2}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
