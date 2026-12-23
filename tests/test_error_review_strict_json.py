"""Strict ingestion regression tests; exclusively synthetic tmp_path evidence."""
import json

import pandas as pd
import pytest

import eval.error_review as review


@pytest.fixture
def packet():
    return review.build_review_packet([
        {"id": "0007", "question": "Tiếng Việt\n$x^2 + \\alpha$ ≠ 0",
         "predicted_tier": 0, "label": 2, "source": "NA",
         "extra": [{"secret_source_text": "=SUM(A1:A2)"}],
         "formula_text": ["=1+1", "+1", "-1", "@SUM(A1:A2)"]},
    ])


def alter_json_cell(path, target, change):
    """Mutate a serialized object without deserializing its duplicate keys."""
    if path.suffix == ".jsonl":
        lines = path.read_text(encoding="utf-8").splitlines()
        index = 0 if target == "metadata" else 1
        lines[index] = change(lines[index])
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    else:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False)
        index, column = (0, "metadata") if target == "metadata" else (1, target)
        frame.loc[index, column] = change(frame.loc[index, column])
        frame.to_csv(path, index=False)


@pytest.mark.parametrize("suffix", ["jsonl", "csv"])
@pytest.mark.parametrize("target,key,last", [
    ("metadata", "seed", 42),
    ("source_payload", "secret_source_text", "=SUM(A1:A2)"),
    ("case", "review_status", "not_reviewed"),
])
@pytest.mark.parametrize("same", [True, False])
def test_duplicate_keys_rejected_before_validator(packet, tmp_path, monkeypatch, suffix, target, key, last, same):
    if suffix == "csv" and target == "case":
        # CSV case scalar text is not JSON: use a structured case column instead.
        target, key, last = "source_payload", "id", "0007"
    path = review.export_review_packet(packet, tmp_path / f"packet.{suffix}")
    fragment = json.dumps(key) + ":" + json.dumps(last, ensure_ascii=False)
    first = last if same else "discarded_invalid_value"
    change = lambda text: text.replace(fragment, json.dumps(key) + ":" + json.dumps(first) + "," + fragment, 1)
    alter_json_cell(path, target, change)
    # Last-wins decoding used to yield the exact original, valid packet.
    calls = []
    monkeypatch.setattr(review, "validate_review_packet", lambda value: calls.append(value))
    with pytest.raises(ValueError, match="duplicate object key") as error:
        review.load_review_packet(path)
    assert not calls
    assert ("JSONL line" if suffix == "jsonl" else "CSV record") in str(error.value)
    assert "secret_source_text" not in str(error.value)
    assert "discarded_invalid_value" not in str(error.value)


@pytest.mark.parametrize("suffix", ["jsonl", "csv"])
@pytest.mark.parametrize("target", ["metadata", "source_payload", "predicted_tier"])
@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity", "1e999"])
def test_nonfinite_rejected_at_parser(packet, tmp_path, monkeypatch, suffix, target, token):
    path = review.export_review_packet(packet, tmp_path / f"packet.{suffix}")
    if target == "metadata":
        change = lambda text: text.replace('"seed":42', '"seed":' + token)
    elif target == "source_payload":
        change = lambda text: text.replace('"secret_source_text":"=SUM(A1:A2)"', '"secret_source_text":' + token)
    elif suffix == "csv":
        change = lambda text: token
    else:
        change = lambda text: text.replace('"predicted_tier":0', '"predicted_tier":' + token, 1)
    alter_json_cell(path, target, change)
    calls = []
    monkeypatch.setattr(review, "validate_review_packet", lambda value: calls.append(value))
    with pytest.raises(ValueError, match="non-finite number"):
        review.load_review_packet(path)
    assert not calls


@pytest.mark.parametrize("suffix", ["jsonl", "csv"])
@pytest.mark.parametrize("target", ["metadata", "source_payload"])
def test_syntax_errors_are_located_without_payload_dump(packet, tmp_path, suffix, target):
    path = review.export_review_packet(packet, tmp_path / f"packet.{suffix}")
    alter_json_cell(path, target, lambda text: '{"private_question": INVALID}')
    with pytest.raises(ValueError) as error:
        review.load_review_packet(path)
    message = str(error.value)
    expected = ("JSONL line 1" if target == "metadata" else "JSONL line 2") if suffix == "jsonl" else (
        "CSV record 1, column metadata" if target == "metadata" else "CSV record 2, column source_payload")
    assert expected in message
    assert "line 1, column" in message
    assert "private_question" not in message
    assert "INVALID" not in message


@pytest.mark.parametrize("suffix", ["jsonl", "csv"])
def test_literal_roundtrip_and_no_overwrite(packet, tmp_path, suffix):
    path = review.export_review_packet(packet, tmp_path / f"packet.{suffix}")
    original = path.read_bytes()
    loaded = review.load_review_packet(path)
    assert loaded == packet
    assert loaded["cases"][0]["id"] == "0007"
    assert loaded["cases"][0]["label"] == "2"
    assert review.validate_reviews(packet, loaded)["n_reviewed"] == 0
    with pytest.raises(FileExistsError):
        review.export_review_packet(packet, path)
    assert path.read_bytes() == original


@pytest.mark.parametrize("suffix", ["jsonl", "csv"])
def test_escaped_duplicate_key(packet, tmp_path, suffix):
    path = review.export_review_packet(packet, tmp_path / f"packet.{suffix}")
    alter_json_cell(path, "metadata", lambda text: text.replace('"seed":42', '"se\\u0065d":42,"seed":42'))
    with pytest.raises(ValueError, match="duplicate object key"):
        review.load_review_packet(path)
