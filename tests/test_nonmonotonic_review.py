"""Synthetic correctness evidence only; never read real response/label ledgers."""
import copy
import json

import numpy as np
import pandas as pd
import pytest

from eval.error_analysis import analyze_non_monotonicity
from eval.nonmonotonic_review import (
    PAIRS, build_review_packet, export_review_packet, load_review_packet,
    payload_hash, validate_review_packet,
)
from examples.nonmonotonic_review_offline import run_example


@pytest.fixture
def rows():
    return [
        {"id": "0001", "source": "A", "question": 'Toán\n$x^2+\\alpha$ ≠ 0',
         "correct_local": True, "correct_flash": False, "correct_pro": False},
        {"id": "0002", "source": "A", "correct_local": None,
         "correct_flash": True, "correct_pro": False},
        {"id": "0003", "correct_local": True, "correct_pro": False},
        {"id": "0004", "source": "B", "correct_local": "True",
         "correct_flash": 1, "correct_pro": None},
        {"id": "0005", "source": "A", "correct_local": False,
         "correct_flash": True, "correct_pro": True},
    ]


def test_summary_all_pairs_and_sources(rows):
    before = copy.deepcopy(rows)
    packet = build_review_packet(rows)
    analysis = analyze_non_monotonicity(rows)
    assert packet["summary"]["overall"] == analysis["overall"]
    assert packet["summary"]["by_source"] == analysis["by_source"].to_dict("records")
    assert rows == before
    assert len(packet["cases"]) == 4
    assert len({(c["id"], tuple(c["pair"])) for c in packet["cases"]}) == 4
    for weak, strong in PAIRS:
        metric = f"{weak}_ok_{strong}_wrong"
        cases = [c for c in packet["cases"] if c["pair"] == [weak, strong]]
        assert len(cases) == analysis["overall"][metric]
        assert [c["id"] for c in cases] == analysis["overall"][metric + "_ids"]
        for group in packet["summary"]["by_source"]:
            assert sum(c["id"] in group[metric + "_ids"] for c in cases) == group[metric]
        assert all(c["denominator"] == analysis["overall"][metric + "_denominator"] for c in cases)
    assert all(c["review_status"] == "not_reviewed" for c in packet["cases"])
    packet["cases"][0]["source_payload"]["question"] = "changed"
    assert rows == before


@pytest.mark.parametrize("identity", [None, "", "  ", 1, True])
def test_reject_identity_everywhere(rows, identity):
    rows[-1]["id"] = identity
    with pytest.raises(ValueError, match="ID"):
        build_review_packet(rows)


def test_duplicate_even_nonmatching(rows):
    rows[-1]["id"] = rows[0]["id"]
    with pytest.raises(ValueError, match="Duplicate"):
        build_review_packet(rows)


@pytest.mark.parametrize("rows", [[], [{"id": "000", "correct_local": None}],
    [{"id": "001", "correct_local": 1, "correct_flash": "False", "correct_pro": None}]])
def test_zero_denominators(rows):
    packet = build_review_packet(rows)
    assert not packet["cases"]
    for weak, strong in PAIRS:
        metric = f"{weak}_ok_{strong}_wrong"
        assert packet["summary"]["overall"][metric + "_denominator"] == 0
        assert packet["summary"]["overall"][metric + "_rate"] is None
    validate_review_packet(packet)


def test_numpy_pandas_unknown():
    rows = [{"id": "000", "source": pd.NA, "correct_local": np.bool_(True),
             "correct_flash": pd.NA, "correct_pro": np.bool_(False)},
            {"id": "001", "correct_local": np.nan, "correct_pro": False}]
    packet = build_review_packet(pd.DataFrame(rows))
    assert len(packet["cases"]) == 1
    assert packet["cases"][0]["observed_correctness"]["flash"] is None
    assert packet["cases"][0]["source"] is None
    validate_review_packet(packet)


def test_roundtrip_hash_and_no_overwrite(rows, tmp_path):
    packet = build_review_packet(rows)
    path = export_review_packet(packet, tmp_path / "packet.json")
    assert load_review_packet(path) == packet == json.loads(json.dumps(packet))
    assert load_review_packet(path)["cases"][0]["id"] == "0001"
    assert load_review_packet(path)["cases"][0]["source_payload"]["question"] == rows[0]["question"]
    assert payload_hash(rows[0]) == payload_hash(dict(reversed(list(rows[0].items()))))
    rows[0]["question"] += "!"
    changed = build_review_packet(rows)
    assert changed["cases"][0]["payload_hash"] != packet["cases"][0]["payload_hash"]
    assert changed["packet_hash"] != packet["packet_hash"]
    with pytest.raises(FileExistsError):
        export_review_packet(packet, path)


@pytest.mark.parametrize("part", ["payload", "summary", "duplicate", "input", "status", "hash"])
def test_tamper_rejected(rows, part, tmp_path):
    packet = build_review_packet(rows)
    if part == "payload":
        packet["cases"][0]["source_payload"]["question"] = "changed"
    elif part == "summary":
        packet["summary"]["overall"]["local_ok_pro_wrong_denominator"] += 1
    elif part == "duplicate":
        packet["cases"].append(copy.deepcopy(packet["cases"][0]))
    elif part == "input":
        packet["inputs"][-1]["correct_local"] = True
    elif part == "status":
        packet["cases"][0]["review_status"] = "reviewed"
    else:
        packet["packet_hash"] = "0" * 64
    with pytest.raises(ValueError):
        validate_review_packet(packet)
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(packet), encoding="utf-8")
    with pytest.raises(ValueError):
        load_review_packet(path)


def test_synthetic_example(tmp_path):
    result = run_example(tmp_path)
    assert result["synthetic_only"] is True
    assert result["n_cases"] == 3
    assert validate_review_packet(load_review_packet(tmp_path / "nonmonotonic-packet.json"))["n_not_reviewed"] == 3
