"""Deterministic text-only question features; no fitting or native token claims."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata

import pandas as pd

FEATURE_VERSION = "question-text-features-v1"
KEYWORDS = {
    "keyword_proof": ("chứng minh",),
    "keyword_extremum": ("cực trị", "lớn nhất", "nhỏ nhất", "tối đa", "tối thiểu"),
    "keyword_integral": ("tích phân",),
    "keyword_logarithm": ("logarit", "lôgarit"),
    "keyword_probability": ("xác suất",),
    "keyword_combinatorics": ("tổ hợp",),
    "keyword_complex": ("số phức",),
    "keyword_pyramid": ("hình chóp",),
}
OPTION_PATTERN = re.compile(r"(?m)^[ \t]*([ABCD])[.)][ \t]+")
COUNT_COLUMNS = ("unicode_chars", "whitespace_units", "decimal_digits", "latex_commands",
                 "latex_frac", "latex_sqrt", "latex_integral", "power_markers",
                 "math_symbol_chars", "option_markers", "distinct_option_letters",
                 "sentence_count_heuristic")
FLAG_COLUMNS = ("has_labeled_options", "has_all_abcd_options", *KEYWORDS)
FEATURE_COLUMNS = (*COUNT_COLUMNS, *FLAG_COLUMNS)


def _contains_phrase(text, phrase):
    return re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", text) is not None


def extract_question_features(questions):
    """Return one row per question in input order, without identities or targets.

    Raw counts use original Unicode. NFC/case/whitespace normalization is only
    for phrase matching. Option detection requires a line-start A–D marker.
    Sentence counts are punctuation heuristics, not linguistic segmentation.
    """
    if isinstance(questions, (str, bytes)):
        raise ValueError("Pass a sequence of questions, not one string")
    questions = list(questions)
    if any(not isinstance(text, str) or not text.strip() for text in questions):
        raise ValueError("Every question must be nonempty text")
    rows = []
    for text in questions:
        normalized = re.sub(r"\s+", " ", unicodedata.normalize("NFC", text).casefold())
        commands = re.findall(r"\\([A-Za-z]+)", text)
        options = OPTION_PATTERN.findall(text)
        sentence_text = OPTION_PATTERN.sub("", text)
        sentences = [part for part in re.split(r"[.!?]+(?=\s|$)", sentence_text) if part.strip()]
        row = dict(unicode_chars=len(text), whitespace_units=len(text.split()),
                   decimal_digits=sum(char.isdecimal() for char in text), latex_commands=len(commands),
                   latex_frac=sum(command in {"frac", "dfrac", "tfrac"} for command in commands),
                   latex_sqrt=commands.count("sqrt"),
                   latex_integral=sum(command in {"int", "iint", "iiint", "oint"} for command in commands),
                   power_markers=text.count("^"),
                   math_symbol_chars=sum(char in "=+-*/×÷<>≤≥≠√∫∑^" for char in text),
                   option_markers=len(options), distinct_option_letters=len(set(options)),
                   sentence_count_heuristic=len(sentences), has_labeled_options=bool(options),
                   has_all_abcd_options=set(options) == set("ABCD"))
        row.update({name: any(_contains_phrase(normalized, phrase) for phrase in phrases)
                    for name, phrases in KEYWORDS.items()})
        rows.append(row)
    return pd.DataFrame(rows, columns=FEATURE_COLUMNS).astype(
        {**{column: "int64" for column in COUNT_COLUMNS},
         **{column: "bool" for column in FLAG_COLUMNS}})


def build_question_feature_audit(audit_path, expected_audit_sha256):
    """Use only the pinned train70 questions; audit metadata supplies identities."""
    from src.labeling import load_dataset

    audit_path = Path(audit_path).resolve()
    digest = lambda path: sha256(Path(path).read_bytes()).hexdigest()
    if digest(audit_path) != expected_audit_sha256:
        raise ValueError("Input audit hash drift")
    prior = json.loads(audit_path.read_text())
    if (prior.get("status") != "TRAIN70_REVIEWED_DIAGNOSTIC_ONLY"
            or prior.get("scope_rows") != 70 or prior.get("scope_groups") != 69):
        raise ValueError("Expected the pinned train70 development audit")
    for pin in prior["input_pins"]:
        if digest(pin["path"]) != pin["sha256"]:
            raise ValueError("Pinned upstream drift: " + pin["path"])
    data_pin = next(pin for pin in prior["input_pins"] if pin["role"] == "dataset")
    dataset, identity = load_dataset(data_pin["path"])
    if any(prior[key] != value for key, value in identity.items()):
        raise ValueError("Dataset identity mismatch")
    metadata = pd.DataFrame(prior["tables"]["question_features"])[["id", "source", "split", "group_id"]]
    if (len(metadata) != 70 or metadata.id.duplicated().any()
            or not metadata.split.eq("train").all() or metadata.group_id.nunique() != 69):
        raise ValueError("Expected unique, train-only full scope")
    by_id = dataset.set_index("id")
    if set(metadata.id) - set(by_id.index):
        raise ValueError("Unknown question ID")
    selected = by_id.loc[metadata.id].reset_index()
    if any(selected[column].tolist() != metadata[column].tolist() for column in ("source", "split", "group_id")):
        raise ValueError("Question/metadata identity drift")
    questions = selected.question.tolist()
    values = extract_question_features(questions)
    features = pd.concat([metadata.reset_index(drop=True), values], axis=1)
    features["question_sha256"] = [sha256(text.encode()).hexdigest() for text in questions]
    features["question"] = questions
    summaries = []
    for name in COUNT_COLUMNS:
        series = values[name]
        summaries.append(dict(feature=name, kind="count", scope_rows=len(values),
            nonzero_rows=int(series.gt(0).sum()), minimum=float(series.min()),
            mean=float(series.mean()), p50=float(series.median()), maximum=float(series.max())))
    for name in FLAG_COLUMNS:
        series = values[name]
        summaries.append(dict(feature=name, kind="flag", scope_rows=len(values),
            nonzero_rows=int(series.sum()), minimum=float(series.min()),
            mean=float(series.mean()), p50=float(series.median()), maximum=float(series.max())))
    tables = {"features": features, "summary": pd.DataFrame(summaries),
              "source_counts": metadata.groupby("source", sort=True).size().rename("rows").reset_index()}
    spec = dict(feature_version=FEATURE_VERSION, counts=list(COUNT_COLUMNS), flags=list(FLAG_COLUMNS),
                keywords={key: list(value) for key, value in KEYWORDS.items()},
                option_regex=OPTION_PATTERN.pattern,
                native_token_count=None, source_gold_label_inputs_to_extractor=False)
    report = dict(task_id="ROUTER-01/FEATURES-PREP", status="TEXT_FEATURES_PREPARATION_ONLY",
        input_audit=dict(path=str(audit_path), sha256=expected_audit_sha256), **identity,
        scope_rows=len(features), scope_groups=int(metadata.group_id.nunique()), split="train",
        seed=42, feature_spec=spec,
        feature_spec_sha256=sha256(json.dumps(spec, ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
        feature_code_sha256=digest(__file__), feature_columns=list(FEATURE_COLUMNS),
        training_runs=0, provider_requests=0, generation_calls=0, heldout_metrics=None,
        limitations=["Development train70 only; no fitted router or predictive feature claim",
                     "Whitespace units are not model-native tokens",
                     "MCQ detection sees line-start A-D markers, not every possible option format",
                     "Sentence counts are punctuation heuristics; decimal/abbreviation/LaTeX may affect them",
                     "Keyword flags use fixed spec phrases; absence is not proof of absence of a topic"],
        tables={name: table.to_dict("records") for name, table in tables.items()})
    return report, tables
