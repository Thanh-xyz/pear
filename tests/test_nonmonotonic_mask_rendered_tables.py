"""AP670: emitted HTML is evidence, kernel DataFrames alone are not.

Synthetic presentation regression only; no estimate of real-model prevalence.
"""
from copy import deepcopy
from html.parser import HTMLParser
import json
from pathlib import Path

import nbformat
import pandas as pd
import pytest

from examples import nonmonotonic_observation_bias_offline as harness

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/nonmonotonic_observation_bias_offline.ipynb"


class TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("th", "td"):
            self.cell = []

    def handle_data(self, text):
        if self.cell is not None:
            self.cell.append(text)

    def handle_endtag(self, tag):
        if tag in ("th", "td") and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


NAMES = ("truth", "mask", "observed_cascade", "metrics", "negative_control")


def tables(nb):
    outputs = [o for c in nb.cells for o in c.get("outputs", [])
               if "text/html" in o.get("data", {})]
    assert len(outputs) == len(NAMES)
    frames = {}
    for name, output in zip(NAMES, outputs):
        parser = TableParser()
        parser.feed(output["data"]["text/html"])
        header, *rows = parser.rows
        assert len(set(header)) == len(header)
        assert all(len(row) == len(header) for row in rows)
        frames[name] = pd.DataFrame([r[1:] for r in rows], columns=header[1:])
    return frames


def keyed(frame, keys, expected):
    assert not frame.duplicated(keys).any(), "duplicate rendered identity"
    result = frame.set_index(keys)
    assert set(result.index) == set(expected), "missing/extra rendered identity"
    return result


def number(value, expected):
    if expected is None:
        assert value == "NaN", "undefined observed rate must stay undefined"
    else:
        assert float(value) == pytest.approx(expected, abs=5e-7, rel=0)


def check_tables(frames):
    reference = harness.run_example()
    oracle = {r["id"]: r for r in reference["oracle"]}
    truth = keyed(frames["truth"], "id", oracle)
    assert len(truth) == 8
    for identity, row in oracle.items():
        for tier in harness.TIERS:
            assert truth.loc[identity, f"correct_{tier}"] == str(row[f"correct_{tier}"])
    expected_mask = {(policy, identity): mask for policy, masks in reference["masks"].items()
                     for identity, mask in masks.items()}
    masks = keyed(frames["mask"], ["policy", "id"], expected_mask)
    assert len(masks) == 24
    for key, mask in expected_mask.items():
        for tier, visible in zip(harness.TIERS, mask):
            assert masks.loc[key, f"observed_{tier}"] == str(visible)

    observed = keyed(frames["observed_cascade"], "id", oracle)
    for identity in oracle:
        for tier in harness.TIERS:
            visible = masks.loc[("cascade", identity), f"observed_{tier}"] == "True"
            assert observed.loc[identity, f"correct_{tier}"] == (
                truth.loc[identity, f"correct_{tier}"] if visible else "None")
            assert observed.loc[identity, f"status_{tier}"] == (
                "observed" if visible else "skipped_cascade")

    pair_keys = [(p, f"{a}–{b}") for p in reference["masks"] for a, b in harness.PAIRS]
    metrics = keyed(frames["metrics"], ["policy", "pair"], pair_keys)
    assert len(metrics) == 9
    local_pro = []
    for policy in reference["masks"]:
        for weak, strong in harness.PAIRS:
            # Recompute from emitted truth joined to emitted masks, never row order.
            ids = [i for i in truth.index
                   if all(masks.loc[(policy, i), f"observed_{t}"] == "True"
                          for t in (weak, strong))]
            findings = sum(truth.loc[i, f"correct_{weak}"] == "True" and
                           truth.loc[i, f"correct_{strong}"] == "False" for i in ids)
            row = metrics.loc[(policy, f"{weak}–{strong}")]
            expected = dict(findings=findings, observed_pairs=len(ids),
                            observed_pair_rate=findings / len(ids) if ids else None,
                            all_synthetic_rows=len(truth), observed_pair_coverage=len(ids) / len(truth))
            for column, value in expected.items():
                number(row[column], value)
            overall = reference["results"][policy]["analysis"]["overall"]
            key = f"{weak}_ok_{strong}_wrong"
            assert (findings, len(ids)) == (overall[key], overall[key + "_denominator"])
            if (weak, strong) == ("local", "pro"):
                local_pro.append(dict(policy=policy, **expected))
    assert {r["policy"]: r["observed_pairs"] for r in local_pro} == dict(complete=8, cascade=2, no_pro=0)
    assert {r["policy"]: r["findings"] for r in local_pro} == dict(complete=2, cascade=0, no_pro=0)

    control = frames["negative_control"]
    assert len(control) == 1
    control = control.iloc[0]
    assert control.same_helper_input_payload == control.same_helper_output == "True"
    mask = reference["masks"]["cascade"]
    alternate = reference["hidden_oracle_control"]["alternate_oracle"]
    baseline_payload = harness.observe(reference["oracle"], mask)
    alternate_payload = harness.observe(alternate, mask)
    assert baseline_payload == alternate_payload
    assert harness.evaluate_observed(baseline_payload) == harness.evaluate_observed(alternate_payload)
    number(control.baseline_oracle_local_pro_rate, .25)
    alternate_rate = sum(r["correct_local"] and not r["correct_pro"] for r in alternate) / len(alternate)
    assert alternate_rate == 0
    number(control.alternate_oracle_local_pro_rate, alternate_rate)
    return local_pro


@pytest.fixture(scope="module")
def rendered(tmp_path_factory):
    saved = nbformat.read(NOTEBOOK, as_version=4)
    # AP414 launches a new kernel and replaces outputs on every executed cell.
    # Reuse its network AND data/model read guard, not its saved-output assertions.
    from test_nonmonotonic_observation_bias_notebook import executed
    fresh = executed.__wrapped__()
    assert all(c.execution_count is not None for c in fresh.cells if c.cell_type == "code")
    assert not any(o.output_type == "error" for c in fresh.cells for o in c.get("outputs", []))
    frames = tables(fresh)
    local_pro = check_tables(frames)
    artifact = dict(schema_version=1, task_id="AP670", source="fresh-kernel HTML",
                    tables={k: v.to_dict("records") for k, v in frames.items()},
                    local_pro=local_pro, synthetic_only=True, review_status="not_reviewed")
    path = tmp_path_factory.mktemp("ap670-rendered") / "rendered_tables.json"
    path.write_text(json.dumps(artifact, ensure_ascii=False, indent=2, allow_nan=False))
    return {"saved": saved, "fresh": fresh}


@pytest.mark.parametrize("source", ["saved", "fresh"])
def test_rendered_values(rendered, source):
    check_tables(tables(rendered[source]))


def test_identity_joins_ignore_row_order(rendered):
    check_tables({k: v.iloc[::-1].reset_index(drop=True) for k, v in tables(rendered["fresh"]).items()})


@pytest.mark.parametrize("mutation", ["denominator", "missing_is_wrong", "undefined_zero",
                                      "oracle_from_log", "drop_mask_id", "swap_truth"])
def test_corrupted_html_is_rejected(rendered, mutation):
    nb = deepcopy(rendered["fresh"])
    frames = tables(nb)
    metrics = frames["metrics"]
    if mutation == "denominator":
        metrics.loc[(metrics.policy == "cascade") & (metrics.pair == "local–pro"), "observed_pairs"] = "8"
    elif mutation == "missing_is_wrong":
        view = frames["observed_cascade"]
        view.loc[view.correct_pro == "None", "correct_pro"] = "False"
    elif mutation == "undefined_zero":
        metrics.loc[(metrics.policy == "no_pro") & (metrics.pair == "local–pro"), "observed_pair_rate"] = "0"
    elif mutation == "oracle_from_log":
        frames["negative_control"]["baseline_oracle_local_pro_rate"] = "0"
    elif mutation == "drop_mask_id":
        frames["mask"] = frames["mask"].iloc[1:]
    else:
        frames["truth"].loc[0, "correct_pro"] = "False"
    outputs = [o for c in nb.cells for o in c.get("outputs", []) if "text/html" in o.get("data", {})]
    for output, name in zip(outputs, NAMES):
        output["data"]["text/html"] = frames[name].to_html()
    with pytest.raises(AssertionError):
        check_tables(tables(nb))
