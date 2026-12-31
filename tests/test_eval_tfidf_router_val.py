import json

import numpy as np
import pandas as pd
import pytest

from scripts.eval_tfidf_router_val import aucs, dispatch, load_join, policy


def test_load_join_matches_only_requested_split(tmp_path):
    dataset = tmp_path / "dataset.jsonl"
    labels = tmp_path / "labels.jsonl"
    dataset.write_text(json.dumps({"id": "a", "split": "train", "question": "Q", "group_id": "g",
                                  "source": "s"}) + "\n", encoding="utf-8")
    labels.write_text(json.dumps({"id": "a", "question": "Q", "group_id": "g", "source": "s",
                                 "correct_local": True, "correct_flash": False,
                                 "correct_pro": None}) + "\n", encoding="utf-8")
    frame = load_join(dataset, labels, "train")
    assert frame.id.tolist() == ["a"]
    assert pd.isna(frame.loc[0, "correct_pro"])


def test_load_join_rejects_question_mismatch(tmp_path):
    (tmp_path / "d.jsonl").write_text(json.dumps({"id": "a", "split": "val", "question": "different",
        "group_id": "g", "source": "s"}) + "\n", encoding="utf-8")
    (tmp_path / "l.jsonl").write_text(json.dumps({"id": "a", "question": "Q", "group_id": "g",
        "source": "s", "correct_local": True, "correct_flash": True, "correct_pro": True}) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="question mismatch"):
        load_join(tmp_path / "d.jsonl", tmp_path / "l.jsonl", "val")


def test_dispatch_falls_back_to_pro_and_policy_preserves_missingness():
    scores = np.array([[0.2, 0.7, 0.8], [0.1, 0.2, 0.3]])
    assert dispatch(scores, 0.5).tolist() == [1, 2]
    frame = pd.DataFrame({"correct_local": [True, False], "correct_flash": [None, True],
                          "correct_pro": [False, True]})
    out = policy(frame, np.array([1, 2]))
    assert out["correct_observed"] == 1
    assert out["correct_missing"] == 1
    assert out["accuracy"] == 1.0
    assert out["cost_usd"] is None


def test_auc_uses_tier_specific_known_rows():
    frame = pd.DataFrame({"correct_local": [True, False, None], "correct_flash": [True, False, True],
                          "correct_pro": [None, True, False]})
    scores = np.array([[.9, .8, .7], [.1, .2, .8], [.5, .9, .1]])
    result = aucs(frame, scores)
    assert [x["n"] for x in result] == [2, 3, 2]
    assert all(x["auc"] == 1.0 for x in result)
