"""Offline tests for notebooks/kaggle_train_phobert_template.ipynb."""
from __future__ import annotations

import ast
import json
from pathlib import Path
import sys
import types

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import roc_auc_score


NOTEBOOK_PATH = Path("notebooks/kaggle_train_phobert_template.ipynb")


def _load_notebook() -> dict:
    assert NOTEBOOK_PATH.is_file(), f"Missing notebook: {NOTEBOOK_PATH}"
    return json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))


def _cell_source(cell: dict) -> str:
    src = cell.get("source", "")
    return "".join(src) if isinstance(src, list) else str(src)


def _strip_notebook_magics(source: str) -> str:
    lines = []
    for line in source.splitlines():
        if line.lstrip().startswith(("!", "%")):
            lines.append("")
        else:
            lines.append(line)
    return "\n".join(lines)


def _load_helpers_namespace() -> dict:
    nb = _load_notebook()
    helpers_cells = [c for c in nb["cells"] if c.get("id") == "phobert-helpers"]
    assert len(helpers_cells) == 1, "Expected exactly one phobert-helpers cell"
    ns: dict = {
        "__name__": "phobert_helpers_test",
        "json": json,
        "Path": Path,
        "np": np,
        "pd": pd,
        "roc_auc_score": roc_auc_score,
        "TIERS": ("local", "flash", "pro"),
        "TARGET_COLUMNS": ["correct_local", "correct_flash", "correct_pro"],
    }
    exec(compile(_cell_source(helpers_cells[0]), "phobert-helpers", "exec"), ns)
    return ns


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False, allow_nan=False) for r in rows) + "\n",
        encoding="utf-8",
    )


def test_notebook_json_clean_and_all_code_cells_parse() -> None:
    nb = _load_notebook()
    assert nb["nbformat"] == 4
    code_cells = [c for c in nb["cells"] if c.get("cell_type") == "code"]
    assert len(code_cells) >= 6
    for idx, cell in enumerate(code_cells):
        assert cell.get("outputs") == [], f"Code cell {idx} ({cell.get('id')}) has non-empty outputs"
        assert cell.get("execution_count") is None, f"Code cell {idx} has execution_count"
        cleaned = _strip_notebook_magics(_cell_source(cell))
        ast.parse(cleaned, filename=f"cell_{idx}_{cell.get('id')}")


def test_extract_targets_and_mask_cascade_none_never_coerced() -> None:
    ns = _load_helpers_namespace()
    extract_targets_and_mask = ns["extract_targets_and_mask"]
    df = pd.DataFrame(
        [
            {"correct_local": True, "correct_flash": None, "correct_pro": None},
            {"correct_local": False, "correct_flash": True, "correct_pro": np.nan},
            {"correct_local": False, "correct_flash": False, "correct_pro": True},
            {"correct_local": False, "correct_flash": False, "correct_pro": "skipped_cascade"},
        ]
    )
    targets, mask = extract_targets_and_mask(df)
    assert targets.shape == (4, 3)
    assert mask.shape == (4, 3)
    np.testing.assert_array_equal(
        mask,
        np.array(
            [
                [1.0, 0.0, 0.0],
                [1.0, 1.0, 0.0],
                [1.0, 1.0, 1.0],
                [1.0, 1.0, 0.0],
            ],
            dtype=np.float32,
        ),
    )
    np.testing.assert_array_equal(
        targets,
        np.array(
            [
                [1.0, 0.0, 0.0],
                [0.0, 1.0, 0.0],
                [0.0, 0.0, 1.0],
                [0.0, 0.0, 0.0],
            ],
            dtype=np.float32,
        ),
    )

    bad_df = pd.DataFrame([{"correct_local": "invalid", "correct_flash": True, "correct_pro": False}])
    with pytest.raises(ValueError, match="Unsupported target value"):
        extract_targets_and_mask(bad_df)


def test_compute_pos_weight_ignores_masked_cascade_entries() -> None:
    ns = _load_helpers_namespace()
    extract_targets_and_mask = ns["extract_targets_and_mask"]
    compute_pos_weight_array = ns["compute_pos_weight_array"]

    # local: 1 pos, 3 neg -> 3.0
    # flash: 1 pos, 2 neg (1 None ignored!) -> 2.0 (would be 3.0 if None coerced to 0)
    # pro:   1 pos, 1 neg (2 None ignored!) -> 1.0 (would be 3.0 if None coerced to 0)
    df = pd.DataFrame(
        [
            {"correct_local": True, "correct_flash": None, "correct_pro": None},
            {"correct_local": False, "correct_flash": True, "correct_pro": None},
            {"correct_local": False, "correct_flash": False, "correct_pro": True},
            {"correct_local": False, "correct_flash": False, "correct_pro": False},
        ]
    )
    targets, mask = extract_targets_and_mask(df)
    weights = compute_pos_weight_array(targets, mask)
    np.testing.assert_allclose(weights, np.array([3.0, 2.0, 1.0], dtype=np.float32))

    # All-masked or single-class tier falls back safely to 1.0
    empty_mask = np.zeros((2, 3), dtype=np.float32)
    np.testing.assert_allclose(compute_pos_weight_array(np.zeros((2, 3), dtype=np.float32), empty_mask), [1.0, 1.0, 1.0])


def test_masked_bce_with_logits_loss_ignores_masked_logits(monkeypatch: pytest.MonkeyPatch) -> None:
    ns = _load_helpers_namespace()
    masked_bce_with_logits_loss = ns["masked_bce_with_logits_loss"]

    class _Tensor:
        def __init__(self, arr: np.ndarray) -> None:
            self.arr = np.asarray(arr, dtype=np.float32)

        def __mul__(self, other: "_Tensor") -> "_Tensor":
            return _Tensor(self.arr * other.arr)

        def sum(self) -> "_Tensor":
            return _Tensor(np.array(self.arr.sum(), dtype=np.float32))

        def clamp(self, min: float = 1.0) -> "_Tensor":
            return _Tensor(np.maximum(self.arr, min))

        def __truediv__(self, other: "_Tensor") -> "_Tensor":
            return _Tensor(self.arr / other.arr)

    def _fake_bce(logits: _Tensor, targets: _Tensor, pos_weight=None, reduction: str = "none") -> _Tensor:
        assert reduction == "none"
        x = logits.arr
        y = targets.arr
        pw = 1.0 if pos_weight is None else pos_weight.arr
        # Numerically stable BCE with logits + pos_weight
        max_val = np.maximum(-x, 0.0)
        log_term = max_val + np.log(np.exp(-max_val) + np.exp(-x - max_val))
        loss = (1.0 - y) * x + (1.0 + (pw - 1.0) * y) * log_term
        return _Tensor(loss)

    fake_torch = types.ModuleType("torch")
    fake_nn = types.ModuleType("torch.nn")
    fake_f = types.ModuleType("torch.nn.functional")
    fake_f.binary_cross_entropy_with_logits = _fake_bce
    fake_nn.functional = fake_f
    fake_torch.nn = fake_nn
    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    monkeypatch.setitem(sys.modules, "torch.nn", fake_nn)
    monkeypatch.setitem(sys.modules, "torch.nn.functional", fake_f)

    targets = _Tensor([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    mask = _Tensor([[1.0, 0.0, 0.0], [1.0, 1.0, 0.0]])
    pos_weight = _Tensor([2.0, 1.5, 3.0])

    logits_a = _Tensor([[0.4, 99.0, -99.0], [-0.2, 0.8, 50.0]])
    logits_b = _Tensor([[0.4, -42.0, 17.0], [-0.2, 0.8, -80.0]])
    loss_a = masked_bce_with_logits_loss(logits_a, targets, mask, pos_weight=pos_weight)
    loss_b = masked_bce_with_logits_loss(logits_b, targets, mask, pos_weight=pos_weight)
    assert np.isclose(float(loss_a.arr), float(loss_b.arr), atol=1e-6)

    zero_mask = _Tensor(np.zeros((2, 3), dtype=np.float32))
    zero_loss = masked_bce_with_logits_loss(logits_a, targets, zero_mask, pos_weight=pos_weight)
    assert float(zero_loss.arr) == 0.0


def test_compute_masked_tier_aucs_and_record_export() -> None:
    ns = _load_helpers_namespace()
    extract_targets_and_mask = ns["extract_targets_and_mask"]
    compute_masked_tier_aucs = ns["compute_masked_tier_aucs"]
    mean_valid_auc = ns["mean_valid_auc"]
    select_epoch_score = ns["select_epoch_score"]
    build_prediction_records = ns["build_prediction_records"]

    df = pd.DataFrame(
        [
            {"id": "q1", "group_id": "g1", "source": "s1", "correct_local": True, "correct_flash": None, "correct_pro": None},
            {"id": "q2", "group_id": "g2", "source": "s1", "correct_local": False, "correct_flash": True, "correct_pro": None},
            {"id": "q3", "group_id": "g3", "source": "s1", "correct_local": False, "correct_flash": False, "correct_pro": True},
            {"id": "q4", "group_id": "g4", "source": "s1", "correct_local": False, "correct_flash": False, "correct_pro": True},
        ]
    )
    targets, mask = extract_targets_and_mask(df)
    probs = np.array(
        [
            [0.9, 0.1, 0.1],
            [0.2, 0.8, 0.2],
            [0.3, 0.4, 0.9],
            [0.1, 0.3, 0.7],
        ],
        dtype=np.float32,
    )
    aucs = compute_masked_tier_aucs(targets, mask, probs)
    assert aucs["local"] == 1.0
    assert aucs["flash"] == 1.0
    # pro has only positive valid labels (q3=True, q4=True) -> None
    assert aucs["pro"] is None
    assert mean_valid_auc(aucs) == 1.0
    assert select_epoch_score(aucs, 0.5) > select_epoch_score({"local": 0.9, "flash": 0.9, "pro": None}, 0.1)

    records = build_prediction_records(df, probs)
    assert len(records) == 4
    assert records[0]["correct_local"] is True
    assert records[0]["correct_flash"] is None
    assert records[0]["correct_pro"] is None
    # Must serialize cleanly with allow_nan=False
    json.dumps(records, allow_nan=False)


def test_hard_guards_and_val_disjointness(tmp_path: Path) -> None:
    ns = _load_helpers_namespace()
    validate_bundle_manifest = ns["validate_bundle_manifest"]
    validate_and_load_splits = ns["validate_and_load_splits"]

    # Guard 1: SMOKE_TEST=False with val_labels_present=0 must fail
    with pytest.raises(RuntimeError, match="val_labels_present == 0"):
        validate_bundle_manifest({"val_labels_present": 0, "test_labels_present": 0}, smoke_test=False)

    # Guard 2: test_labels_present > 0 must always fail
    for smoke in (True, False):
        with pytest.raises(RuntimeError, match="test_labels_present=1 > 0"):
            validate_bundle_manifest({"val_labels_present": 2, "test_labels_present": 1}, smoke_test=smoke)

    train_rows = [
        {"id": "t1", "group_id": "g1", "source": "s", "question": "1+1=?", "correct_local": True, "correct_flash": None, "correct_pro": None},
        {"id": "t2", "group_id": "g2", "source": "s", "question": "2+2=?", "correct_local": False, "correct_flash": True, "correct_pro": None},
    ]
    _write_jsonl(tmp_path / "train_labels_diagnostic.jsonl", train_rows)

    # Group leakage between train and val must fail
    val_leak_rows = [
        {"id": "v1", "group_id": "g1", "source": "s", "question": "1+2=?", "correct_local": False, "correct_flash": False, "correct_pro": True},
    ]
    _write_jsonl(tmp_path / "val_labels.jsonl", val_leak_rows)
    with pytest.raises(ValueError, match="Group leakage"):
        validate_and_load_splits(
            tmp_path,
            {"val_labels_present": 1, "test_labels_present": 0},
            smoke_test=False,
        )

    # Test split row inside val_labels.jsonl must fail
    val_test_leak = [
        {"id": "v1", "split": "test", "group_id": "g3", "source": "s", "question": "3+3=?", "correct_local": True, "correct_flash": None, "correct_pro": None},
    ]
    _write_jsonl(tmp_path / "val_labels.jsonl", val_test_leak)
    with pytest.raises(ValueError, match="Leakage in val_labels.jsonl"):
        validate_and_load_splits(
            tmp_path,
            {"val_labels_present": 1, "test_labels_present": 0},
            smoke_test=False,
        )

    # Valid disjoint val_labels.jsonl passes
    val_ok = [
        {"id": "v1", "group_id": "g3", "source": "s", "question": "3+3=?", "correct_local": False, "correct_flash": False, "correct_pro": True},
    ]
    _write_jsonl(tmp_path / "val_labels.jsonl", val_ok)
    tr_df, va_df, val_cnt, test_cnt = validate_and_load_splits(
        tmp_path,
        {"val_labels_present": 1, "test_labels_present": 0, "label_format": "cascade"},
        smoke_test=False,
    )
    assert len(tr_df) == 2
    assert va_df is not None and len(va_df) == 1
    assert val_cnt == 1 and test_cnt == 0
