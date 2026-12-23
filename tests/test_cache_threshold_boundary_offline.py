"""AP495: verify real replay against the existing tolerance, not a new policy."""
import nbformat
import numpy as np
import pytest

from notebooks.cache_threshold_boundary_view import replay


@pytest.fixture(scope="module")
def frame():
    return replay().set_index("case")


def test_decisions_use_computed_score_and_existing_tolerance(frame):
    assert len(frame) == 8
    for row in frame.itertuples():
        assert row.hit == (row.computed_cosine >= row.threshold - 1e-12)
        assert row.published_similarity == np.clip(row.computed_cosine, -1, 1)
        assert -1 <= row.published_similarity <= 1
        assert row.match_type == ("semantic" if row.hit else None)
        assert row.selected_entry == ("synthetic stored 7" if row.hit else None)
        assert row.review_status == "not_reviewed" and row.synthetic


@pytest.mark.parametrize("case,hit", [
    ("above_threshold", True), ("equal_threshold", True),
    ("below_within_tolerance", True), ("below_outside_tolerance", False),
    ("below_threshold", False), ("theta_one_distinct_vectors", True),
    ("theta_one_miss", False), ("clipped_roundoff_control", True),
])
def test_named_witnesses(frame, case, hit):
    assert bool(frame.loc[case, "hit"]) is hit


def test_distinct_vectors_and_clip_are_separate_observations(frame):
    near = frame.loc["theta_one_distinct_vectors"]
    assert not near.input_vectors_equal and not near.normalized_vectors_equal
    assert near.threshold == 1 and near.computed_cosine == 1 and near.hit
    tolerant = frame.loc["below_within_tolerance"]
    assert tolerant.computed_cosine < tolerant.threshold and tolerant.hit
    clipped = frame.loc["clipped_roundoff_control"]
    assert clipped.computed_cosine > 1 and clipped.published_similarity == 1


def test_replay_is_deterministic():
    from pandas.testing import assert_frame_equal
    assert_frame_equal(replay(), replay())


def test_notebook_imports_shared_replay():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    nb = nbformat.read(root / "notebooks/cache_threshold_boundary_offline.ipynb", as_version=4)
    code = "\n".join(c.source for c in nb.cells if c.cell_type == "code")
    assert "from notebooks.cache_threshold_boundary_view import" in code
    assert "replay()" in code and "plot_boundary(" in code
