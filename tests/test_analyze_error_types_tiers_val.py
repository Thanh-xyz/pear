from pathlib import Path
import importlib.util

import pandas as pd

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/analyze_error_types_tiers_val.py"
spec = importlib.util.spec_from_file_location("error_tiers_val", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_label_three_is_separate_and_errors_are_directional():
    frame = pd.DataFrame([
        {"id": "x1", "source": "s", "label": 1, "p_local": .9, "p_flash": .2, "p_pro": .1},
        {"id": "x2", "source": "s", "label": 0, "p_local": .1, "p_flash": .9, "p_pro": .1},
        {"id": "x3", "source": "s", "label": 3, "p_local": .1, "p_flash": .1, "p_pro": .1},
    ])
    summary, details = mod.summarize(frame, .5, False)
    assert details.routing_error.tolist() == ["under", "over", "no_correct_tier_label3"]
    assert summary["under_count"] == summary["over_count"] == 1
    assert summary["label3_no_correct_tier"] == 1
    assert summary["error_findings"] == 2


def test_cost_unknown_when_val_tokens_absent():
    frame = pd.DataFrame([{"id": "a", "label": 0, "source": "s", "p_local": .9,
                           "p_flash": .2, "p_pro": .1}])
    prices = {t: {"price_in": 1, "price_out": 2} for t in mod.TIERS}
    cost = mod.token_cost(frame, prices, .5, False)
    assert cost["modeled_usd_total"] is None
    assert cost["calls_missing_tokens"] == 1
