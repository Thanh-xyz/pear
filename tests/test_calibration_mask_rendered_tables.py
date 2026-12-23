"""AP654: check actual HTML values, not only in-kernel DataFrames.

Oracle values exist only in the eight-question synthetic/not_reviewed fixture.
Neither this render contract nor its fully-observed control certifies real val.
"""
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

from examples import calibration_cascade_observation_bias_offline as harness


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/calibration_cascade_observation_bias_offline.ipynb"


class _TableParser(HTMLParser):
    """Read pandas' emitted HTML without optional read_html dependencies."""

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

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("th", "td") and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def _tables(nb):
    html = [o["data"]["text/html"] for c in nb.cells if c.cell_type == "code"
            for o in c.get("outputs", []) if "text/html" in o.get("data", {})]
    assert len(html) == 3, "summary, mask and separate full-observation control"
    frames = []
    for text in html:
        parser = _TableParser()
        parser.feed(text)
        header, *rows = parser.rows
        assert len(header) == len(set(header)), "duplicate HTML columns"
        assert all(len(row) == len(header) for row in rows), "truncated HTML rows"
        # Pandas renders its index as the first th in every row.
        frames.append(pd.DataFrame([r[1:] for r in rows], columns=header[1:]))
    return frames


def _numeric_equal(actual, expected):
    assert pd.to_numeric(actual, errors="raise").tolist() == pytest.approx(
        expected.astype(float).tolist(), abs=5e-7, rel=0)


def _check_tables(frames):
    summary, mask, control = frames
    fixture = harness.make_fixture().set_index("question_id")
    reference = harness.run_control()
    complete = harness.run_control(fully_observed=True)
    for rendered, result in ((summary, reference), (control, complete)):
        assert rendered.tier.is_unique
        assert set(rendered.tier) == set(harness.TIERS)
        rendered = rendered.set_index("tier").loc[list(harness.TIERS)]
        expected = result["summary"].set_index("tier").loc[list(harness.TIERS)]
        required = {"n_observed", "oracle_all_brier", "observed_only_brier",
                    "oracle_all_ece", "observed_only_ece"}
        assert required <= set(rendered.columns)
        for column in rendered:
            assert column in expected.columns
            _numeric_equal(rendered[column], expected[column])

    summary = summary.set_index("tier").loc[list(harness.TIERS)]
    assert {"n_total", "n_unobserved", "observation_rate"} <= set(summary.columns)
    _numeric_equal(summary.n_total, pd.Series([8, 8, 8]))
    _numeric_equal(summary.n_observed, pd.Series([8, 4, 2]))
    _numeric_equal(summary.n_unobserved, pd.Series([0, 4, 6]))
    _numeric_equal(summary.observation_rate, pd.Series([1, .5, .25]))
    # All-oracle correctness rates differ from observation rates in this witness.
    assert fixture.correct_local.mean() == .5
    assert float(summary.loc["local", "observation_rate"]) != fixture.correct_local.mean()
    assert mask.question_id.is_unique
    assert set(mask.question_id) == set(fixture.index), "do not shrink denominator"
    mask = mask.set_index("question_id").loc[fixture.index]
    expected_view = reference["observed_slots"].set_index("question_id").loc[fixture.index]
    assert mask.review_status.eq("not_reviewed").all()
    for tier in harness.TIERS:
        observed = expected_view[f"observed_{tier}"]
        assert mask[f"observed_{tier}"].tolist() == observed.map(str).tolist()
        for prefix in ("p", "correct"):
            column = f"{prefix}_{tier}"
            assert mask.loc[~observed, column].eq("NaN").all(), (tier, column)
            _numeric_equal(mask.loc[observed, column], fixture.loc[observed, column])
    control = control.set_index("tier").loc[list(harness.TIERS)]
    _numeric_equal(control.n_observed, pd.Series([8, 8, 8]))
    for metric in ("brier", "ece"):
        _numeric_equal(control[f"oracle_all_{metric}"],
                       pd.to_numeric(control[f"observed_only_{metric}"]))
        assert (summary[f"oracle_all_{metric}"] != summary[f"observed_only_{metric}"]).any()


@pytest.fixture(scope="module")
def rendered_outputs(tmp_path_factory):
    saved = nbformat.read(NOTEBOOK, as_version=4)
    fresh = deepcopy(saved)
    for cell in fresh.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    guard = nbformat.v4.new_code_cell(
        "import socket\n"
        "def _deny_network(*args, **kwargs):\n"
        "    raise AssertionError('AP654 network forbidden')\n"
        "socket.socket.connect = _deny_network\n"
        "socket.socket.connect_ex = _deny_network\n"
        "socket.create_connection = _deny_network\n"
        "socket.getaddrinfo = _deny_network\n"
        f"AP568_REPO_ROOT = {str(ROOT)!r}\n")
    fresh.cells.insert(0, guard)
    workdir = tmp_path_factory.mktemp("ap654-clean-kernel")
    NotebookClient(fresh, timeout=120, kernel_name="python3",
                   resources={"metadata": {"path": str(workdir)}}).execute()
    assert all(o.output_type != "error" for c in fresh.cells if c.cell_type == "code"
               for o in c.outputs)
    return {"saved": saved, "clean_kernel": fresh}


@pytest.mark.parametrize("source", ["saved", "clean_kernel"])
def test_html_values_coverage_and_id_missingness(rendered_outputs, source):
    _check_tables(_tables(rendered_outputs[source]))


@pytest.mark.parametrize("mutation", ["zero_p", "zero_correct", "swap_metrics",
                                      "coverage", "drop_id", "rate_is_correctness",
                                      "control_coverage", "control_is_local_first"])
def test_html_output_mutations_are_rejected(rendered_outputs, mutation):
    nb = deepcopy(rendered_outputs["clean_kernel"])
    outputs = [o for c in nb.cells if c.cell_type == "code" for o in c.get("outputs", [])
               if "text/html" in o.get("data", {})]
    frames = _tables(nb)
    summary, mask, control = frames
    pro = summary.index[summary.tier.eq("pro")][0]
    if mutation in ("zero_p", "zero_correct"):
        column = "p_pro" if mutation == "zero_p" else "correct_pro"
        mask.loc[mask.question_id.eq("synthetic-0"), column] = "0"
    elif mutation == "swap_metrics":
        a, b = "oracle_all_brier", "observed_only_brier"
        summary.loc[pro, [a, b]] = summary.loc[pro, [b, a]].to_numpy()
    elif mutation == "coverage":
        summary.loc[pro, "n_observed"] = "8"
    elif mutation == "drop_id":
        frames[1] = mask.iloc[1:]
    elif mutation == "rate_is_correctness":
        summary.loc[pro, "observation_rate"] = "0.875"
    elif mutation == "control_coverage":
        control.loc[control.tier.eq("pro"), "n_observed"] = "2"
    else:
        frames[2] = summary[control.columns].copy()
    # Mutate a copy of actual emitted output, then parse the HTML again.
    for output, frame in zip(outputs, frames):
        output["data"]["text/html"] = frame.to_html()
    with pytest.raises(AssertionError):
        _check_tables(_tables(nb))
