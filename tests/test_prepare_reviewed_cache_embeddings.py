"""Offline synthetic fixtures only; no encoder or automatic review decisions."""
from copy import deepcopy
import hashlib
import json

import pytest

from eval.cache_pair_review import build_pair_packet, to_cache_eval_pairs
from scripts.prepare_reviewed_cache_embeddings import main, prepare_reviewed_cache_embeddings


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@pytest.fixture
def sample():
    base = r" Tính $X^2 + \frac{1}{2}$? "
    queries = [r" $X^2 + \frac{1}{2}$ bằng gì? ", r" Tính $X^2 + \frac{1}{3}$? "]
    rows = []
    for key, label, query in zip(("007", "008"), ("paraphrase", "number_changed"), queries):
        rows.append(dict(pair_id=key, base_id="007", base_question=base, query_question=query,
                         proposed_label=label, source="fixture", split="train",
                         provenance=dict(original_sha256=digest(base), text_sha256=digest(query))))
    # Base and first pair deliberately share an ID; only role + ID + hash binds a row.
    vectors = [dict(role=role, text_id=key, text_sha256=digest(text), embedding=vec,
                    encoder_id="fixture", encoder_revision="001")
               for role, key, text, vec in [("base", "007", base, [1, 0]),
                                             ("query", "007", queries[0], [2, 1]),
                                             ("query", "008", queries[1], [0, 3])]]
    return rows, vectors


def confirmed(rows):
    packet = build_pair_packet(rows)
    for case in packet["cases"]:
        case.update(review_status="confirmed", confirmed_label=case["proposed_label"],
                    reviewer="synthetic", comment="fixture only")
    return packet


def inputs(tmp_path, reference, reviewed, vectors):
    paths = [tmp_path / name for name in ("ref.json", "reviewed.json", "vectors.jsonl", "new")]
    for path, data in zip(paths, (reference, reviewed)):
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    paths[2].write_text("".join(json.dumps(v) + "\n" for v in vectors), encoding="utf-8")
    return paths


def test_roundtrip_and_manifest(sample, tmp_path, capsys):
    rows, vectors = sample
    ref, reviewed = build_pair_packet(rows), confirmed(rows[::-1])
    paths = inputs(tmp_path, ref, reviewed, vectors[::-1])
    args = [arg for name, path in zip(("reference", "reviewed", "vectors", "output-dir"), paths)
            for arg in ("--" + name, str(path))]
    assert main(args) == 0
    out = paths[-1]
    sidecar = out / "embeddings.json"
    data = json.loads(sidecar.read_bytes())
    pairs = to_cache_eval_pairs(ref, reviewed, data)
    assert [p.base_embedding.tolist() for p in pairs] == [[1, 0], [1, 0]]
    assert [p.query_embedding.tolist() for p in pairs] == [[0, 3], [2, 1]]
    assert [p.is_paraphrase for p in pairs] == [False, True]
    manifest = json.loads((out / "manifest.json").read_bytes())
    assert manifest == json.loads(capsys.readouterr().out)
    assert (manifest["pair_count"], manifest["vector_count"], manifest["embedding_dim"]) == (2, 3, 2)
    assert (manifest["encoder_id"], manifest["encoder_revision"]) == ("fixture", "001")
    for name, path in zip(("reference", "reviewed", "vectors", "embeddings"), [*paths[:3], sidecar]):
        assert manifest[name + "_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(FileExistsError):
        main(args)
    paths = inputs(tmp_path, ref, reviewed, vectors)
    second = tmp_path / "second"
    other = prepare_reviewed_cache_embeddings(*paths[:3], second)
    assert other["vectors_sha256"] != manifest["vectors_sha256"]
    assert (second / "embeddings.json").read_bytes() == sidecar.read_bytes()


@pytest.mark.parametrize("problem", ["missing", "extra", "duplicate", "conflict", "swap", "trim",
                                     "role", "numeric_id", "encoder_id", "encoder_revision",
                                     "blank_revision", "unknown_field", "missing_hash", "duplicate_json"])
def test_provenance(sample, tmp_path, problem):
    rows, vectors = sample
    if problem == "missing":
        vectors.pop()
    elif problem == "extra":
        vectors.append(dict(vectors[0], text_id="7"))
    elif problem in {"duplicate", "conflict"}:
        vectors.append(dict(vectors[0], embedding=[1, 0] if problem == "duplicate" else [0, 1]))
    elif problem == "swap":
        vectors[1]["text_id"], vectors[2]["text_id"] = "008", "007"
    elif problem == "trim":
        vectors[0]["text_sha256"] = digest(rows[0]["base_question"].strip())
    elif problem == "role":
        vectors[0]["role"] = "other"
    elif problem == "numeric_id":
        vectors[0]["text_id"] = 7
    elif problem in {"encoder_id", "encoder_revision"}:
        vectors[0][problem] = "another"
    elif problem == "blank_revision":
        for row in vectors:
            row["encoder_revision"] = " "
    elif problem == "unknown_field":
        vectors[0]["extra"] = "no"
    elif problem == "missing_hash":
        del vectors[0]["text_sha256"]
    paths = inputs(tmp_path, build_pair_packet(rows), confirmed(rows), vectors)
    if problem == "duplicate_json":
        paths[2].write_text('{"role":"other",' + paths[2].read_text()[1:])
    with pytest.raises(ValueError):
        prepare_reviewed_cache_embeddings(*paths)
    assert not paths[-1].exists()


@pytest.mark.parametrize("value", [[], [1], [True, 1], ["1", 2], [[1, 2]], [0, 0],
                                   [float("inf"), 1], [float("nan"), 1], [1e40, 0],
                                   [1e20, 0], [1e-30, 0]])
def test_invalid_embedding(sample, tmp_path, value):
    rows, vectors = sample
    vectors[-1]["embedding"] = value
    paths = inputs(tmp_path, build_pair_packet(rows), confirmed(rows), vectors)
    with pytest.raises(ValueError):
        prepare_reviewed_cache_embeddings(*paths)
    assert not paths[-1].exists()


@pytest.mark.parametrize("problem", ["val", "test", None, "rejected", "not_reviewed", "no_evidence",
                                     "edited", "original_sha256", "text_sha256", "reviewed_reference"])
def test_review_gate(sample, tmp_path, problem):
    rows, vectors = sample
    if problem in {None, "test", "val"}:
        for row in rows:
            row["split"] = problem
    if problem in {"original_sha256", "text_sha256"}:
        rows[-1]["provenance"][problem] = "0" * 64
    ref = build_pair_packet(rows)
    if problem == "edited":
        rows[-1]["proposed_label"] = "paraphrase"  # valid recomputed hash, wrong reference
    reviewed = confirmed(rows)
    if problem in {"rejected", "not_reviewed"}:
        reviewed["cases"][0].update(review_status=problem, confirmed_label=None)
    if problem == "no_evidence":
        reviewed["cases"][0]["comment"] = ""
    if problem == "reviewed_reference":
        ref = deepcopy(reviewed)
    paths = inputs(tmp_path, ref, reviewed, vectors)
    with pytest.raises(ValueError):
        prepare_reviewed_cache_embeddings(*paths)
    assert not paths[-1].exists()
