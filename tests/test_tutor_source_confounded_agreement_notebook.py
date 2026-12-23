"""AP442 independent arithmetic and notebook contract; offline fixture only."""
import json
import math
from pathlib import Path

import pandas as pd
import pytest

NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks/tutor_source_confounded_agreement_offline.ipynb"


@pytest.fixture(scope="module")
def ns():
    notebook = json.loads(NOTEBOOK.read_text())
    scope = {"__name__": "ap442_test"}
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            source = "".join(cell["source"])
            if "def build_fixture" in source:
                exec(compile(source, str(NOTEBOOK), "exec"), scope)
    return scope


def independent_r(frame):
    """Centered sums (no production correlation helper, pandas corr, or numpy)."""
    x, y = frame.reference.tolist(), frame.judge.tolist()
    if len(x) < 2:
        return None
    mx, my = sum(x) / len(x), sum(y) / len(y)
    vx = sum((a-mx)**2 for a in x)
    vy = sum((b-my)**2 for b in y)
    return sum((a-mx)*(b-my) for a, b in zip(x, y)) / math.sqrt(vx*vy) if vx*vy else None


def test_fixture_identity_complete_and_labeled(ns):
    frame = ns["build_fixture"]()
    pd.testing.assert_frame_equal(frame, ns["build_fixture"]())
    assert frame.id.is_unique and frame.id.map(lambda x: isinstance(x, str)).all()
    assert frame.source.nunique() == 2
    assert frame.groupby("source").size().to_dict() == {"source_high": 3, "source_low": 3}
    assert set(frame.reviewer_kind) == {"fixture"}
    assert set(frame.review_status) == {"not_reviewed"}
    for column in ("reference", "judge"):
        assert pd.api.types.is_integer_dtype(frame[column])
        assert frame[column].between(1, 5).all()
        assert not frame[column].isna().any()


def test_independent_simpson_witness_and_agreement(ns):
    frame = ns["build_fixture"]()
    table = ns["agreement_table"](frame)
    assert table.loc["pooled", "pearson"] == pytest.approx(77/89)
    assert independent_r(frame) == pytest.approx(77/89)
    for name, group in [("pooled", frame), *frame.groupby("source")]:
        stats = table.loc[name]
        assert stats.pearson == pytest.approx(independent_r(group))
        assert stats.n_pairs == len(group)
        assert stats.exact_agreement == pytest.approx(1/3)
        assert stats.mean_absolute_difference == pytest.approx(2/3)
        if name != "pooled":
            assert stats.pearson == pytest.approx(-.5)
            assert stats.spearman == pytest.approx(-.5)
    # Independent tied-rank Spearman via pandas average ranking plus centered sums.
    ranked = frame[["reference", "judge"]].rank(method="average")
    assert table.loc["pooled", "spearman"] == pytest.approx(independent_r(ranked))


def test_mix_changes_only_weights_not_pairs_or_within_source_metrics(ns):
    frame = ns["build_fixture"]()
    before = frame.copy(deep=True)
    other = ns["change_mix"](frame, {"source_low": 9, "source_high": 1})
    assert len(other) == 30 and other.id.nunique() == 6
    assert other.groupby("source").size().to_dict() == {"source_high": 3, "source_low": 27}
    pd.testing.assert_frame_equal(frame, before)
    pd.testing.assert_frame_equal(other.drop_duplicates().sort_values("id").reset_index(drop=True),
                                  frame.sort_values("id").reset_index(drop=True))
    base, weighted = ns["agreement_table"](frame), ns["agreement_table"](other)
    assert weighted.loc["pooled", "pearson"] == pytest.approx(independent_r(other))
    for metric in ("pearson", "spearman"):
        assert abs(base.loc["pooled", metric] - weighted.loc["pooled", metric]) > .1
        for source in frame.source.unique():
            assert base.loc[source, metric] == pytest.approx(weighted.loc[source, metric])
    for source in frame.source.unique():
        for metric in ("exact_agreement", "mean_absolute_difference"):
            assert base.loc[source, metric] == pytest.approx(weighted.loc[source, metric])


@pytest.mark.parametrize("case", ["empty", "single", "constant_reference", "constant_judge", "both_constant"])
def test_undefined_is_none_not_zero(ns, case):
    frame = ns["build_fixture"]().iloc[:2].copy()
    if case == "empty":
        frame = frame.iloc[:0]
    elif case == "single":
        frame = frame.iloc[:1]
    else:
        for column in ("reference", "judge"):
            if case == f"constant_{column}" or case == "both_constant":
                frame[column] = 3
    result = ns["metrics"](frame)
    assert result["pearson"] is None and result["spearman"] is None
    assert independent_r(frame) is None
    assert '"pearson": null' in json.dumps(result, allow_nan=False)
    if case == "empty":
        assert result["exact_agreement"] is None
        assert result["mean_absolute_difference"] is None


def test_row_order_invariance(ns):
    frame = ns["change_mix"](ns["build_fixture"](), {"source_low": 9, "source_high": 1})
    before = frame.copy(deep=True)
    for seed in (0, 442, 2026):
        pd.testing.assert_frame_equal(ns["agreement_table"](frame),
            ns["agreement_table"](frame.sample(frac=1, random_state=seed)))
    pd.testing.assert_frame_equal(frame, before)


def test_saved_clean_run_outputs_and_scope():
    nb = json.loads(NOTEBOOK.read_text())
    cells = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert [c["execution_count"] for c in cells] == list(range(1, len(cells)+1))
    outputs = [o for c in cells for o in c["outputs"]]
    assert not any(o["output_type"] == "error" for o in outputs)
    assert sum("image/png" in o.get("data", {}) for o in outputs) == 1
    assert sum("text/html" in o.get("data", {}) for o in outputs) >= 4
    text = "".join("".join(c["source"]) for c in nb["cells"])
    assert "week05:51" in text and "20 real questions" in text and "LOSO" in text
    assert "from eval.chain_eval import pearson_corr, spearman_corr" in text
