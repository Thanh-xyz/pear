"""Offline safeguards for AP9405."""
import json

import numpy as np
import pandas as pd
import pytest

from scripts import val_train_size_ablation as m


def sample():
    def frame(split, count):
        return pd.DataFrame({"id": [f"{split}-{i}" for i in range(count)],
                             "group_id": [f"{split}-g{i // 2}" for i in range(count)],
                             "split": split, "status": "assigned",
                             "correct_local": [False, True] * (count // 2)})
    train, val = frame("train", 40), frame("val", 12)
    rng = np.random.default_rng(21)
    return train, val, *(pd.DataFrame(rng.normal(size=(len(f), 3)), index=f.id) for f in (train, val))


@pytest.mark.parametrize("key", ["group_id", "id"])
def test_no_leakage(key):
    train, val, x, xv = sample()
    val.loc[0, key] = train.loc[0, key]
    xv.index = val.id
    with pytest.raises(ValueError, match="leakage"):
        m.fit_curve(train, val, x, xv)


def test_alignment_and_split():
    train, val, x, xv = sample()
    for a, b in ((x.iloc[::-1], xv), (x, xv.iloc[::-1]), (x, xv.iloc[:, ::-1])):
        with pytest.raises(ValueError, match="alignment"):
            m.fit_curve(train, val, a, b)
    with pytest.raises(ValueError, match="split"):
        m.fit_curve(train, val.assign(split="test"), x, xv)
    with pytest.raises(ValueError, match="assigned"):
        m.fit_curve(train, val.assign(status="unknown_review"), x, xv)


def test_missing_and_single_class():
    train, val, x, xv = sample()
    with pytest.raises(ValueError, match="nonboolean"):
        m.fit_curve(train, val.assign(correct_local=None), x, xv)
    with pytest.raises(ValueError, match="classes in val"):
        m.fit_curve(train, val.assign(correct_local=False), x, xv)
    first = next(m.prefixes(train, m.cv.SEEDS[0]))
    train.loc[train.group_id.isin(first), "correct_local"] = True
    with pytest.raises(ValueError, match="classes in subset"):
        m.fit_curve(train, val, x, xv)


def test_non_nested_rejected(monkeypatch):
    train, val, x, xv = sample()
    bad = list(m.prefixes(train, 42))
    bad[1] = bad[-1][-5:]
    monkeypatch.setattr(m, "prefixes", lambda *_: bad)
    with pytest.raises(ValueError, match="non-nested"):
        m.fit_curve(train, val, x, xv)


def test_whole_groups_and_fixed_validation():
    train, val, x, xv = sample()
    table, summary, valid = m.fit_curve(train, val, x, xv, repeats=8)
    assert valid == 8 and len(summary) == 4
    assert set(table.val_ids_sha256) == {m.member_hash(val.id)}
    for seed, rows in table.groupby("seed"):
        previous = set()
        for row, prefix in zip(rows.itertuples(), m.prefixes(train.iloc[::-1], seed), strict=True):
            assert previous < set(prefix)
            previous = set(prefix)
            ids = train.id[train.group_id.isin(prefix)]
            assert row.n_train == len(ids) == row.n_groups * 2
            assert row.train_ids_sha256 == m.member_hash(ids)
    full = table[table.fraction == 1]
    assert full.auc_local.nunique() == full.train_ids_sha256.nunique() == 1


@pytest.mark.skipif(not all(p.exists() for p in (m.cv.LABELS, m.cv.EMBED, m.panel.EXPORT,
                                                  m.panel.PLAN, m.panel.DATASET)), reason="local audit inputs absent")
def test_real_panel_outputs(tmp_path):
    m.run(tmp_path, repeats=8)
    audit = json.loads((tmp_path / "audit.json").read_text())
    table = pd.read_csv(tmp_path / "by_seed.csv")
    assert audit["train_n"] == 724 and audit["train_groups"] == 699
    assert audit["assigned_n"] == 475 and audit["excluded_n"] == 18
    assert audit["apgr"] is None and "[0,1]" in audit["apgr_reason"]
    assert len(table) == 20 and table.auc_local.between(0, 1).all()
    assert table.val_ids_sha256.eq(audit["val_ids_sha256"]).all()
    assert table.groupby("seed").n_groups.apply(list).tolist() == [[70, 175, 350, 699]] * 5
    assert (tmp_path / "learning_curve.png").read_bytes().startswith(b"\x89PNG")
    for name, digest in audit["output_sha256"].items():
        assert m.cv.sha256(tmp_path / name) == digest
