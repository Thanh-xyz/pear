"""Strict offline ingestion contracts; all input is synthetic."""
from copy import deepcopy
import json

import numpy as np
import pytest

from eval.cache_eval import CacheEvalPair, evaluate_cache_thresholds, load_cache_eval_pairs


def record(**updates):
    item = dict(base_question="base 1", query_question="query 1", is_paraphrase=True,
                base_embedding=[1.0, 0.0], query_embedding=[1.0, 0.0])
    item.update(updates)
    return item


@pytest.mark.parametrize("bad", [
    1, [], [[1, 0]], [[1], [0]], [True, 0], [False, True],
    [np.nan, 0], [np.inf, 0], [-np.inf, 0], [1e100, 0],
    ["1", "0"], [None, 0], [1j, 0], [[1], 0], [1, 0, 0],
])
@pytest.mark.parametrize("field", ["base_embedding", "query_embedding"])
@pytest.mark.parametrize("as_dataclass", [False, True])
def test_bad_vectors_rejected_consistently(bad, field, as_dataclass):
    item = record(**{field: bad})
    if as_dataclass:
        item = CacheEvalPair(**item)
    with pytest.raises(ValueError):
        evaluate_cache_thresholds([item], thresholds=(0.95,))


@pytest.mark.parametrize("updates", [
    {"base_question": None}, {"base_question": 123}, {"query_question": "  "},
    {"is_paraphrase": 1}, {"is_paraphrase": "true"}, {"tier": None},
    {"base_answer": []},
])
@pytest.mark.parametrize("as_dataclass", [False, True])
def test_schema_consistent_for_both_entry_paths(updates, as_dataclass):
    item = record(**updates)
    if as_dataclass:
        item = CacheEvalPair(**item)
    with pytest.raises(ValueError):
        evaluate_cache_thresholds([item], thresholds=(0.95,))


@pytest.mark.parametrize("payload", [
    '{"x": 1, "x": 2}', '{"nested": {"x": 1, "x": 2}}',
    '{"x": NaN}', '{"x": Infinity}', '{"x": -Infinity}',
    '[]', 'null', 'true', '42', '"text"', '{}', '{broken',
    json.dumps(record(extra="unknown")), json.dumps(record(base_question=None)),
    json.dumps(record(query_embedding=[[1, 0]])),
    json.dumps(record(query_embedding=[True, 0])),
    json.dumps(record(query_embedding=[1e100, 0])),
    json.dumps(record()).replace('"is_paraphrase": true',
                                 '"is_paraphrase": true, "is_paraphrase": false'),
    json.dumps(record()).replace('[1.0, 0.0]', '[1e999, 0.0]'),
])
def test_jsonl_errors_include_physical_path_and_line(tmp_path, payload):
    path = tmp_path / "bad.jsonl"
    path.write_text(json.dumps(record()) + "\n\n" + payload + "\n", encoding="utf-8")
    before = path.read_bytes()
    with pytest.raises(ValueError) as error:
        load_cache_eval_pairs(path)
    assert f"{path}:3:" in str(error.value)
    assert path.read_bytes() == before


@pytest.mark.parametrize("as_dataclass", [False, True])
def test_cross_pair_dimensions_rejected_before_cache(monkeypatch, tmp_path, as_dataclass):
    import eval.cache_eval as module

    def forbidden_cache(*args, **kwargs):
        pytest.fail("cache must not be constructed for malformed inputs")

    monkeypatch.setattr(module, "SemanticCache", forbidden_cache)
    items = [record(), record(base_embedding=[1, 0, 0], query_embedding=[1, 0, 0])]
    path = tmp_path / "dimensions.jsonl"
    path.write_text("\n".join(map(json.dumps, items)), encoding="utf-8")
    with pytest.raises(ValueError, match="dim mismatch") as error:
        load_cache_eval_pairs(path)
    assert f"{path}:2:" in str(error.value)
    if as_dataclass:
        items = [CacheEvalPair(**item) for item in items]
    with pytest.raises(ValueError, match="dim mismatch"):
        evaluate_cache_thresholds(items)


@pytest.mark.parametrize("vector", [[1, 0], (1.0, 0.0), np.array([1, 0], dtype=np.float64)])
@pytest.mark.parametrize("as_dataclass", [False, True])
def test_valid_inputs_keep_metrics_and_are_not_mutated(vector, as_dataclass, tmp_path):
    item = record(base_embedding=deepcopy(vector), query_embedding=deepcopy(vector))
    if as_dataclass:
        item = CacheEvalPair(**item)
    snapshot = deepcopy(item)
    row = evaluate_cache_thresholds([item], thresholds=(0.95,))[0]
    assert (row["tp"], row["fp"], row["fn"], row["tn"]) == (1, 0, 0, 0)
    assert row["precision"] == row["correct_hit_precision"] == row["recall"] == 1.0
    for name in ("base_embedding", "query_embedding"):
        value = getattr(item, name) if as_dataclass else item[name]
        previous = getattr(snapshot, name) if as_dataclass else snapshot[name]
        np.testing.assert_array_equal(value, previous)
    if not as_dataclass:
        assert item.keys() == snapshot.keys()
    path = tmp_path / "valid.jsonl"
    path.write_text("\n" + json.dumps(record(base_answer="answer", tier="local")) + "\n\n",
                    encoding="utf-8")
    before = path.read_bytes()
    loaded_row = evaluate_cache_thresholds(load_cache_eval_pairs(path), thresholds=(0.95,))[0]
    for name in ("tp", "fp", "fn", "tn", "precision", "correct_hit_precision"):
        assert loaded_row[name] == row[name]
    assert path.read_bytes() == before
