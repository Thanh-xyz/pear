"""Offline AP10001 -> human decisions (fixtures only) -> cache threshold table."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from eval.cache_pair_review import IMMUTABLE, build_pair_packet
from scripts.build_cache_pair_review_packet import build_review_packet
from scripts.evaluate_reviewed_cache_pairs import main
from scripts.live_cache_paraphrase_pairs import check_pair, digest


def _write(path, obj):
    path.write_text(json.dumps(obj) + "\n", encoding="utf-8")


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _args(root, grid="0.7,0.9", *, output="out"):
    return ["--reference", str(root / "reference.json"), "--reviewed", str(root / "reviewed.json"),
            "--embeddings", str(root / "embeddings.json"), "--output-dir", str(root / output),
            "--thresholds", grid]


def _prepare(root, *, only=None, split="train"):
    train, generated = root / "train.jsonl", root / "pairs.jsonl"
    bases = [dict(id=key, group_id=key, source="fixture", split="train", gold="03",
                  question=f"Tính $x^2 + {n}$?") for key, n in [("001", 3), ("002", 7)]]
    train.write_text("".join(json.dumps(b) + "\n" for b in bases), encoding="utf-8")
    rows = []
    vectors = {}
    # Orthogonal bases. Cosines to the target: positive 1, .8; negative .8, .6.
    for base, n, vec, pos, neg in [
        (bases[0], 3, [1, 0, 0], [1, 0, 0], [4, 0, 3]),
        (bases[1], 7, [0, 1, 0], [0, 4, 3], [0, 3, 4]),
    ]:
        for kind, text, query in [("paraphrase", f"$x^2 + {n}$ bằng gì?", pos),
                                  ("number_changed", f"Tính $x^2 + {n+1}$?", neg)]:
            if only and kind != only:
                continue
            rows.append(dict(id=base["id"], group_id=base["group_id"], source="fixture",
                             split="train", pair_type=kind, text=text, text_sha256=digest(text),
                             original_sha256=digest(base["question"]),
                             input_sha256=sha256(train.read_bytes()).hexdigest(),
                             check=check_pair(base["question"], text, kind)))
            vectors[f"{base['id']}:{kind}"] = dict(base_embedding=vec, query_embedding=query)
    generated.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    reference, audit = build_review_packet(train, generated)
    assert audit["accepted_pairs"] == len(rows)
    if split != "train":
        reference = build_pair_packet([dict({k: c[k] for k in IMMUTABLE}, split=split)
                                       for c in reference["cases"]])
    reviewed = deepcopy(reference)
    for case in reviewed["cases"]:
        case.update(review_status="confirmed", confirmed_label=case["proposed_label"],
                    reviewer="fixture", comment="synthetic decision")
        vectors[case["pair_id"]]["content_hash"] = case["content_hash"]
    _write(root / "reference.json", reference)
    _write(root / "reviewed.json", reviewed)
    _write(root / "embeddings.json", vectors)


def _reject(root, args=None):
    with pytest.raises(SystemExit) as exc:
        main(args if args is not None else _args(root))
    assert exc.value.code == 2
    assert not (root / "out").exists()


def test_ap10001_sweep_and_hashes(tmp_path, capsys):
    _prepare(tmp_path)
    args = _args(tmp_path, "0.9,0.7")
    assert main(args) == 0
    out = tmp_path / "out"
    manifest = _read(out / "manifest.json")
    assert manifest == json.loads(capsys.readouterr().out)
    assert manifest["pair_count"] == 4 and manifest["embedding_dim"] == 3
    assert manifest["unique_normalized_bases"] == 2
    assert manifest["thresholds"] == [0.9, 0.7]
    assert manifest["thresholds_sha256"] == sha256(b"[0.9,0.7]").hexdigest()
    assert manifest["packet_hash"] == _read(tmp_path / "reference.json")["packet_hash"]
    for name in ("reference", "reviewed", "embeddings"):
        assert manifest[name + "_sha256"] == sha256((tmp_path / f"{name}.json").read_bytes()).hexdigest()
    table = out / manifest["table"]
    assert manifest["table_sha256"] == sha256(table.read_bytes()).hexdigest()
    rows = _read(table)
    assert manifest["row_count"] == len(rows) == 4
    assert [(r["require_same_numbers"], r["theta"]) for r in rows] == [
        (True, 0.9), (True, 0.7), (False, 0.9), (False, 0.7)]
    assert [(r["tp"], r["n_paraphrase"], r["true_hit_rate"],
             r["fp"], r["n_adversarial"], r["false_hit_rate"]) for r in rows] == [
        (1, 2, .5, 0, 2, 0), (2, 2, 1, 0, 2, 0),
        (1, 2, .5, 0, 2, 0), (2, 2, 1, 1, 2, .5)]
    before = {p: p.read_bytes() for p in out.iterdir()}
    with pytest.raises(SystemExit):
        main(args)
    assert before == {p: p.read_bytes() for p in out.iterdir()}


def test_review_order_cannot_change_cosine_ties(tmp_path):
    _prepare(tmp_path, only="paraphrase")
    path = tmp_path / "embeddings.json"
    vectors = _read(path)
    # Both bases tie for the first query; the other query misses both.
    vectors["002:paraphrase"].update(base_embedding=[1, 0, 0], query_embedding=[0, 1, 0])
    _write(path, vectors)
    assert main(_args(tmp_path, "0.9")) == 0
    reviewed = tmp_path / "reviewed.json"
    packet = _read(reviewed)
    packet["cases"].reverse()
    rebuilt = build_pair_packet([{k: c[k] for k in IMMUTABLE} for c in packet["cases"]])
    packet["packet_hash"] = rebuilt["packet_hash"]
    _write(reviewed, packet)
    assert main(_args(tmp_path, "0.9", output="reordered")) == 0
    manifest = _read(tmp_path / "reordered/manifest.json")
    assert manifest["pair_order"] == "reference"
    assert manifest["reviewed_packet_hash"] != manifest["packet_hash"]
    before = _read(tmp_path / "out/thresholds.json")
    after = _read(tmp_path / "reordered/thresholds.json")
    for left, right in zip(before, after, strict=True):
        assert left["evaluated_hits"] == right["evaluated_hits"] == 1
        for field in ("tp", "fn", "wrong_entry_hits", "true_hit_rate", "correct_hit_precision"):
            assert left[field] == right[field]


@pytest.mark.parametrize("only,denominator,rate", [
    ("paraphrase", "n_adversarial", "false_hit_rate"),
    ("number_changed", "n_paraphrase", "true_hit_rate"),
])
def test_absent_class_is_null(tmp_path, only, denominator, rate):
    _prepare(tmp_path, only=only)
    assert main(_args(tmp_path)) == 0
    rows = _read(tmp_path / "out/thresholds.json")
    assert len(rows) == 4 and all(r[denominator] == 0 and r[rate] is None for r in rows)


@pytest.mark.parametrize("split", [None, "val", "test"])
def test_train_only(tmp_path, split):
    _prepare(tmp_path, split=split)
    _reject(tmp_path)


@pytest.mark.parametrize("change", ["not_reviewed", "rejected", "rehash", "same_review"])
def test_review_gate(tmp_path, change):
    _prepare(tmp_path)
    path = tmp_path / "reviewed.json"
    obj = _read(path)
    case = obj["cases"][-1]
    if change == "same_review":
        path = tmp_path / "reference.json"
    elif change == "rehash":
        case["query_question"] += " edited"
        rebuilt = build_pair_packet([{k: c[k] for k in IMMUTABLE} for c in obj["cases"]])
        obj["packet_hash"] = rebuilt["packet_hash"]
        case["content_hash"] = rebuilt["cases"][-1]["content_hash"]
        vectors = _read(tmp_path / "embeddings.json")
        vectors[case["pair_id"]]["content_hash"] = case["content_hash"]
        _write(tmp_path / "embeddings.json", vectors)
    else:
        case.update(review_status=change, confirmed_label=None)
    _write(path, obj)
    _reject(tmp_path)


def test_counts_use_confirmed_label_not_proposal(tmp_path):
    _prepare(tmp_path)
    path = tmp_path / "reviewed.json"
    reviewed = _read(path)
    case = next(c for c in reviewed["cases"] if c["pair_id"] == "001:paraphrase")
    case["confirmed_label"] = "number_changed"
    _write(path, reviewed)
    assert main(_args(tmp_path, "0.9")) == 0
    rows = _read(tmp_path / "out/thresholds.json")
    assert [(r["tp"], r["n_paraphrase"], r["fp"], r["n_adversarial"]) for r in rows] == [
        (0, 1, 1, 3), (0, 1, 1, 3)]


@pytest.mark.parametrize("change", ["missing", "extra", "hash", "dimension", "bad_entry",
                                    "conflicting_base"])
def test_binding(tmp_path, change):
    _prepare(tmp_path)
    path = tmp_path / "embeddings.json"
    obj = _read(path)
    key = next(iter(obj))
    if change == "missing":
        del obj[key]
    elif change == "extra":
        obj["extra"] = obj[key]
    elif change == "hash":
        obj[key]["content_hash"] = "0" * 64
    elif change == "dimension":
        obj[key].update(base_embedding=[1], query_embedding=[1])
    elif change == "conflicting_base":
        obj["001:number_changed"]["base_embedding"] = [0, 0, 1]
    else:
        obj[key] = None
    _write(path, obj)
    _reject(tmp_path)


@pytest.mark.parametrize("bad", [[], [1], [True, 0, 0], ["1", 0, 0], [[1, 0, 0]],
                                 [float("nan"), 0, 0], [0, 0, 0], [1e30, 0, 0]])
def test_invalid_vector(tmp_path, bad):
    _prepare(tmp_path)
    path = tmp_path / "embeddings.json"
    obj = _read(path)
    next(iter(obj.values()))["query_embedding"] = bad
    _write(path, obj)
    _reject(tmp_path)


def test_duplicate_sidecar_pair_id(tmp_path):
    _prepare(tmp_path)
    path = tmp_path / "embeddings.json"
    text = path.read_text(encoding="utf-8")
    path.write_text('{"001:paraphrase":null,' + text[1:], encoding="utf-8")
    _reject(tmp_path)


@pytest.mark.parametrize("name", ["reference", "reviewed", "embeddings"])
def test_duplicate_nested_keys(tmp_path, name):
    _prepare(tmp_path)
    path = tmp_path / f"{name}.json"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace('"content_hash":', '"content_hash":0,"content_hash":', 1),
                    encoding="utf-8")
    _reject(tmp_path)


@pytest.mark.parametrize("grid", [None, "", "0.7,", "0.5,nan", "inf", "1.1", "-0.1"])
def test_grid_required_and_strict(tmp_path, grid):
    _prepare(tmp_path)
    _reject(tmp_path, _args(tmp_path)[:-2] if grid is None else _args(tmp_path, grid))
