"""Bind existing local vectors to confirmed train pairs, without running an encoder.

--vectors is UTF-8 JSONL with exactly these fields per object:
  role: "base" or "query"; text_id: base_id or pair_id respectively (string);
  text_sha256: lowercase SHA-256 of the exact corresponding question's UTF-8
    bytes, including whitespace, without JSON quoting or normalization;
  embedding: nonempty numeric array; encoder_id, encoder_revision: strings.
Supply one row per distinct base and one per query, all from one encoder revision.
--output-dir must be new. It receives embeddings.json and manifest.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.cache_eval import _coerce_embedding, _reject_json_constant, _unique_json_object
from eval.cache_pair_review import validate_pair_reviews


FIELDS = {"role", "text_id", "text_sha256", "embedding", "encoder_id", "encoder_revision"}


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _parse(text):
    return json.loads(text, object_pairs_hook=_unique_json_object,
                      parse_constant=_reject_json_constant)


def _encode(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                       separators=(",", ":")) + "\n").encode("utf-8")


def _expected_texts(reference, reviewed):
    validate_pair_reviews(reference, reviewed)
    if any(c["review_status"] != "not_reviewed" for c in reference["cases"]):
        raise ValueError("Expected an unreviewed reference packet")
    expected = {}
    for case in reviewed["cases"]:
        if case["split"] != "train" or case["review_status"] != "confirmed":
            raise ValueError("All pairs must be confirmed and train-only")
        for role, key, field in (("base", "base_id", "original_sha256"),
                                 ("query", "pair_id", "text_sha256")):
            digest = _sha(case[role + "_question"].encode("utf-8"))
            # AP10001 also records upstream text hashes. Never trust them in
            # place of hashing the actual question, even for a valid packet.
            if case["provenance"].get(field, digest) != digest:
                raise ValueError(f"Inconsistent packet provenance: {field}")
            expected[role, case[key]] = digest
    return expected


def _read_vectors(raw, expected):
    rows = []
    for n, line in enumerate(raw.decode("utf-8").split("\n"), 1):
        if not line.strip():
            continue
        row = _parse(line)
        if (not isinstance(row, dict) or set(row) != FIELDS
                or any(not isinstance(row[k], str) or not row[k].strip()
                       for k in FIELDS - {"embedding"})):
            raise ValueError(f"Invalid vector fields on line {n}")
        rows.append(row)
    if not rows:
        raise ValueError("Empty vector table")
    table = pd.DataFrame(rows, dtype=object).set_index(["role", "text_id"], verify_integrity=True)
    if set(table.index) != set(expected):
        raise ValueError("Vector keys must match the packet exactly")
    encoders = table[["encoder_id", "encoder_revision"]].drop_duplicates()
    if len(encoders) != 1:
        raise ValueError("Mixed encoder IDs or revisions")

    vectors = {}
    dim = None
    for row in table.itertuples():
        if row.text_sha256 != expected[row.Index]:
            raise ValueError(f"Vector text_sha256 mismatch for {row.Index!r}")
        vector = _coerce_embedding(row.embedding, "embedding")
        if dim is not None and vector.size != dim:
            raise ValueError("Inconsistent embedding dimensions")
        dim = vector.size
        with np.errstate(over="ignore", under="ignore", invalid="ignore"):
            norm = np.linalg.norm(vector)
        if not np.isfinite(norm) or norm <= 0:
            raise ValueError("Expected a finite positive float32 norm")
        vectors[row.Index] = row.embedding
    return vectors, dim, encoders.iloc[0].to_dict()


def prepare_reviewed_cache_embeddings(reference, reviewed, vectors, output_dir):
    """Validate and hash the same byte snapshots; publish only after validation."""
    original = Path(reference).read_bytes()
    edited = Path(reviewed).read_bytes()
    packet = _parse(edited.decode("utf-8"))
    expected = _expected_texts(_parse(original.decode("utf-8")), packet)
    source = Path(vectors).read_bytes()
    index, dim, encoder = _read_vectors(source, expected)
    sidecar = _encode({
        case["pair_id"]: {
            "content_hash": case["content_hash"],
            "base_embedding": index["base", case["base_id"]],
            "query_embedding": index["query", case["pair_id"]],
        }
        for case in packet["cases"]
    })
    manifest = {
        "schema_version": 1, "split": "train", **encoder,
        "reference_sha256": _sha(original), "reviewed_sha256": _sha(edited),
        "vectors_sha256": _sha(source), "embeddings_sha256": _sha(sidecar),
        "pair_count": len(packet["cases"]), "vector_count": len(index),
        "embedding_dim": dim,
    }
    metadata = _encode(manifest)
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=False)
    for filename, data in (("embeddings.json", sidecar), ("manifest.json", metadata)):
        with (directory / filename).open("xb") as stream:
            stream.write(data)
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("reference", "reviewed", "vectors", "output-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    manifest = prepare_reviewed_cache_embeddings(**vars(parser.parse_args(argv)))
    print(json.dumps(manifest, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
