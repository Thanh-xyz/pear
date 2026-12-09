"""R1 fixed question-text policy; its decisions are not correctness probabilities."""
from __future__ import annotations

from src.features import FEATURE_VERSION, extract_question_features
from src.routers.base import Router, _questions, validate_threshold


RULE_VERSION = "r1-fixed-question-rules-v1"
ADVANCED_FLAGS = (
    "keyword_proof", "keyword_extremum", "keyword_integral", "keyword_logarithm",
    "keyword_probability", "keyword_combinatorics", "keyword_complex", "keyword_pyramid",
)
MAX_LOCAL_WHITESPACE_UNITS = 40
MAX_LOCAL_UNICODE_CHARS = 250
TIERS = ("local", "flash", "pro")


def rule_spec():
    """Return a fresh JSON-compatible record of the frozen heuristic contract.

    Rule order and limits were chosen before the development replay. They have
    not been fitted or calibrated, and a threshold sweep is not a confidence
    curve for this policy. Text feature semantics come from FEATURE_VERSION.
    """
    return {
        "rule_version": RULE_VERSION,
        "feature_version": FEATURE_VERSION,
        "question_text_only": True,
        "threshold_policy": "validated_but_dispatch_is_threshold_independent",
        "correctness_probabilities": None,
        "fitted": False,
        "rules": [
            {"rule_id": "advanced_to_pro", "tier_index": 2, "tier": "pro",
             "any_true": list(ADVANCED_FLAGS), "or_positive": ["latex_integral"]},
            {"rule_id": "symbolic_or_options_to_flash", "tier_index": 1, "tier": "flash",
             "any_true": ["has_labeled_options"],
             "or_positive": ["latex_commands", "power_markers"]},
            {"rule_id": "short_plain_to_local", "tier_index": 0, "tier": "local",
             "maximum_inclusive": {"whitespace_units": MAX_LOCAL_WHITESPACE_UNITS,
                                   "unicode_chars": MAX_LOCAL_UNICODE_CHARS}},
            {"rule_id": "default_to_flash", "tier_index": 1, "tier": "flash",
             "fallback": True},
        ],
    }


class RuleRouter(Router):
    """Dispatch by the first matching fixed rule using only question features.

    This hand-written policy has no estimated P(correct). It overrides route
    rather than presenting heuristic values through predict_proba. Changing a
    valid threshold does not change dispatch; fitting is unsupported.
    """

    def predict_proba(self, questions):
        raise NotImplementedError("A fixed rule policy does not estimate correctness probabilities")

    def explain(self, questions):
        features = extract_question_features(_questions(questions))
        decisions = []
        for row in features.to_dict("records"):
            if any(row[name] for name in ADVANCED_FLAGS) or row["latex_integral"] > 0:
                rule_id, tier = "advanced_to_pro", 2
            elif (row["has_labeled_options"] or row["latex_commands"] > 0
                  or row["power_markers"] > 0):
                rule_id, tier = "symbolic_or_options_to_flash", 1
            elif (row["whitespace_units"] <= MAX_LOCAL_WHITESPACE_UNITS
                  and row["unicode_chars"] <= MAX_LOCAL_UNICODE_CHARS):
                rule_id, tier = "short_plain_to_local", 0
            else:
                rule_id, tier = "default_to_flash", 1
            decisions.append({"rule_id": rule_id, "tier_index": tier, "tier": TIERS[tier]})
        return decisions

    def route(self, questions, threshold):
        validate_threshold(threshold)
        return [decision["tier_index"] for decision in self.explain(questions)]
