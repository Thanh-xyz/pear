"""Selector boundary tests using only synthetic records and sentinel inputs."""
import json

import pytest

import eval.chain_strata as strata


class UntouchableRecords:
    def __iter__(self):
        raise AssertionError("invalid selector consumed records")


def unexpected_call(*args, **kwargs):
    raise AssertionError("invalid selector invoked record processing")


INVALID_SELECTORS = [
    *({"split_name": value} for value in ("", " \t\n", 0, False, [], {}, b"val")),
    *({"configs": value} for value in (
        "C0", "", b"C0", bytearray(b"C0"), 0, False, 1.5,
        {"C0": True}, {}, {"C0"}, frozenset({"C0"}),
        [None], [False], [0], [[]], [{}], [b"C0"],
        [""], [" \t\n"], ["C0", None], ("C0", ""), ["unknown"],
    )),
]


@pytest.mark.parametrize("selectors", INVALID_SELECTORS)
def test_invalid_selectors_precede_record_consumption_and_summary(monkeypatch, selectors):
    monkeypatch.setattr(strata, "summarize_chain_logs", unexpected_call)
    field = next(iter(selectors))
    with pytest.raises(ValueError, match=field):
        strata.summarize_chain_strata(UntouchableRecords(), **selectors)


@pytest.mark.parametrize("selectors", INVALID_SELECTORS)
def test_invalid_selectors_precede_jsonl_loading(monkeypatch, selectors):
    monkeypatch.setattr(strata, "load_chain_records", unexpected_call)
    monkeypatch.setattr(strata, "summarize_chain_logs", unexpected_call)
    with pytest.raises(ValueError, match=next(iter(selectors))):
        strata.summarize_chain_strata_jsonl("not-read.jsonl", **selectors)


def test_generator_is_not_a_config_sequence():
    with pytest.raises(ValueError, match="configs.*Sequence"):
        strata.summarize_chain_strata(UntouchableRecords(), configs=(c for c in ["C0"]))


def synthetic_record(**changes):
    return {"id": "synthetic", "split": "custom-split", "config": "C0",
            "final_text": "synthetic", "correct": True, **changes}


@pytest.mark.parametrize("configs,expected", [
    (None, 1), (["C0"], 1), (("C0",), 1), (["C0", "C0"], 1),
    ([], 0), ((), 0), (["C3"], 0),
])
def test_valid_sequences_and_arbitrary_split_names(configs, expected):
    result = strata.summarize_chain_strata(
        [synthetic_record()], split_name="custom-split", configs=configs,
    )
    assert result["n_input"] == 1
    assert result["n_selected"] == expected
    assert strata.summarize_chain_strata([], configs=configs)["rows"] == []


@pytest.mark.parametrize("split_name", ["absent", " custom-split "])
def test_unknown_split_remains_valid_and_is_not_trimmed(split_name):
    result = strata.summarize_chain_strata([synthetic_record()], split_name=split_name)
    assert result["n_input"] == 1
    assert result["n_selected"] == 0


@pytest.mark.parametrize("selectors", [
    {"split_name": "absent"}, {"configs": []}, {"configs": ()},
    {"configs": ["C3"]}, {"split_name": "absent", "configs": ["C3"]},
])
def test_valid_selectors_still_validate_excluded_records(selectors):
    with pytest.raises(ValueError, match="cost_usd"):
        strata.summarize_chain_strata([synthetic_record(cost_usd=-1)], **selectors)
    with pytest.raises(ValueError, match="duplicate"):
        strata.summarize_chain_strata([synthetic_record(), synthetic_record()], **selectors)


def test_tuple_selection_mode_alias_jsonl_and_cli(tmp_path, capsys):
    records = [synthetic_record(mode="hint"),
               synthetic_record(id="alias", tutor_mode="hint")]
    expected = strata.summarize_chain_strata(records, split_name="custom-split", configs=("C0",))
    assert expected["n_strata"] == 1
    assert expected["n_selected"] == 2
    path = tmp_path / "synthetic.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in records), encoding="utf-8")
    assert strata.summarize_chain_strata_jsonl(
        path, split_name="custom-split", configs=("C0",),
    ) == expected
    assert strata.main([str(path), "--split", "custom-split", "--config", "C0"]) == 0
    assert json.loads(capsys.readouterr().out) == expected
