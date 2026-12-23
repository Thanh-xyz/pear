"""Synthetic offline JSON ingestion checks, not human or judge ratings."""
import json

import pytest

import eval.tutor_review_packet as module


@pytest.fixture
def packet():
    return module.build_tutor_review_packet([
        {"id": "001", "config": "C3", "mode": mode,
         "question": r"Tính $x^2+\frac{1}{2}$ với x ∈ ℝ?",
         "response": f"Gợi ý tiếng Việt — {mode}: α ≥ 0"}
        for mode in ("full", "hint")], rubric_version="week05-v1")


def _reject_before_validation(text, tmp_path, monkeypatch, reason):
    path = tmp_path / "packet.json"
    path.write_text(text, encoding="utf-8")

    def forbidden(*args, **kwargs):
        pytest.fail("Invalid JSON reached validation/agreement")

    for name in ("validate_tutor_review_packet", "compute_packet_agreement",
                 "compute_judge_agreement", "agreement_records"):
        monkeypatch.setattr(module, name, forbidden)
    with pytest.raises(ValueError, match=reason):
        loaded = module.load_tutor_review_packet(path)
        module.compute_packet_agreement(loaded, [], [], config="C3")


def _targets(packet):
    item = packet["items"][0]
    payload = item["payload"]
    return {"packet": packet, "item": item, "payload": payload,
            "rubric": payload["rubric"]}


@pytest.mark.parametrize("level", ["packet", "item", "payload", "rubric"])
@pytest.mark.parametrize("same", [True, False])
@pytest.mark.parametrize("escaped", [True, False])
def test_duplicate_keys_at_every_level(packet, tmp_path, monkeypatch, level, same, escaped):
    target = _targets(packet)[level]
    key = next(iter(target))
    value = target[key]
    key_text = json.dumps(key)
    duplicate_key = ('"\\u%04x%s"' % (ord(key[0]), key[1:])) if escaped else key_text
    original = json.dumps(target, ensure_ascii=False)
    injected = ("{" + duplicate_key + ":" + json.dumps(value if same else "changed",
                 ensure_ascii=False) + "," + original[1:])
    text = json.dumps(packet, ensure_ascii=False).replace(original, injected, 1)
    assert text != json.dumps(packet, ensure_ascii=False)
    # A permissive decoder loses this ambiguity (even when values are equal).
    json.loads(text)
    _reject_before_validation(text, tmp_path, monkeypatch, "duplicate object key")


@pytest.mark.parametrize("level", ["packet", "item", "payload", "rubric", "array"])
@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity", "1e999", "-1e999"])
def test_nonfinite_numbers_at_every_level(packet, tmp_path, monkeypatch, level, token):
    if level == "array":
        packet["items"][0]["payload"]["rubric"]["probe"] = [{"nested": "NUMBER_SENTINEL"}]
    else:
        _targets(packet)[level]["probe"] = "NUMBER_SENTINEL"
    text = json.dumps(packet, ensure_ascii=False).replace('"NUMBER_SENTINEL"', token)
    _reject_before_validation(text, tmp_path, monkeypatch, "non-finite number")


def test_duplicate_keys_inside_nested_array(packet, tmp_path, monkeypatch):
    packet["items"][0]["payload"]["rubric"]["probe"] = ["OBJECT_SENTINEL"]
    text = json.dumps(packet).replace('"OBJECT_SENTINEL"', '{"k":1,"k":1}')
    _reject_before_validation(text, tmp_path, monkeypatch, "duplicate object key")


def test_valid_utf8_roundtrip_preserves_evidence(packet, tmp_path):
    path = module.export_tutor_review_packet(packet, tmp_path / "packet.json")
    original_bytes = path.read_bytes()
    loaded = module.load_tutor_review_packet(path)
    assert loaded == packet
    assert "tiếng Việt" in original_bytes.decode("utf-8")
    assert {item["payload"]["id"] for item in loaded["items"]} == {"001"}
    assert {item["payload"]["mode"] for item in loaded["items"]} == {"full", "hint"}
    assert all(item["review_status"] == "not_reviewed" for item in loaded["items"])
    second = module.export_tutor_review_packet(loaded, tmp_path / "again.json")
    assert second.read_bytes() == original_bytes


def test_finite_json_numbers_reach_schema_validation(packet, tmp_path, monkeypatch):
    packet["probe"] = [1.5, 1e308, -1e308, 0.0]
    path = tmp_path / "finite.json"
    path.write_text(json.dumps(packet), encoding="utf-8")
    seen = []
    monkeypatch.setattr(module, "validate_tutor_review_packet", lambda p: seen.append(p))
    assert module.load_tutor_review_packet(path) == packet
    assert seen == [packet]
