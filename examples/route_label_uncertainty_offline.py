"""Run with python -m examples.route_label_uncertainty_offline; synthetic only."""
import json

from eval.route_label_uncertainty import routing_label_bounds


def synthetic_fixture():
    return [
        {"id": "synthetic-certain-under", "predicted_tier": 0, "acceptable_labels": [1, 2]},
        {"id": "synthetic-flips-direction", "predicted_tier": 1, "acceptable_labels": [0, 2]},
        {"id": "synthetic-exact-or-unsolvable", "predicted_tier": 2, "acceptable_labels": [2, 3]},
    ]


def run_example():
    rows = synthetic_fixture()
    return {
        "synthetic_only": True,
        "review_status": "not_reviewed",
        "combined": routing_label_bounds(rows),
        "certain_under": routing_label_bounds(rows[:1]),
        "direction_can_reverse": routing_label_bounds(rows[1:2]),
        "scope": "Sensitivity tool only; does not replace manual 30/20 review or apply adjudication.",
    }


if __name__ == "__main__":
    print(json.dumps(run_example(), ensure_ascii=False, indent=2, allow_nan=False))
