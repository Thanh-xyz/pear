"""Read-only structural EDA. No routing labels or model observations inferred."""
from __future__ import annotations

import pandas as pd

SPLITS = ("train", "val", "test")


def structure_tables(frame: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Aggregate release composition; length analysis is restricted to train.

    Whitespace units are a text statistic, not Vietnamese words or model tokens.
    Review-status columns describe stored metadata, not review certification.
    """
    required = {"id", "source", "split", "answer_type", "question", "group_id"}
    if frame.empty or not required.issubset(frame.columns):
        raise ValueError("Nonempty dataset with structural columns is required")
    if not frame["question"].map(lambda x: isinstance(x, str) and bool(x.strip())).all():
        raise ValueError("Question text must be nonempty strings")
    if frame[["id", "source", "split", "answer_type"]].isna().any().any():
        raise ValueError("Structural identity columns cannot be missing")
    if not frame["split"].isin(SPLITS).all():
        raise ValueError("Unknown split; expected train/val/test")
    source_split = pd.crosstab(frame["source"], frame["split"]).reindex(columns=SPLITS, fill_value=0)
    source_split["total"] = source_split.sum(axis=1)
    answer_types = pd.crosstab(frame["source"], frame["answer_type"])
    train = frame.loc[frame["split"].eq("train"), ["id", "source", "question"]].copy()
    train["question_chars"] = train["question"].str.len()
    train["question_whitespace_units"] = train["question"].str.split().str.len()
    length_rows = []
    for source, group in train.groupby("source", sort=True):
        for metric in ("question_chars", "question_whitespace_units"):
            values = group[metric]
            length_rows.append(dict(source=source, scope="train", metric=metric, rows=len(values),
                                    mean=float(values.mean()), p50=float(values.median()),
                                    p95=float(values.quantile(.95)), maximum=int(values.max())))
    lengths = pd.DataFrame(length_rows, columns=["source", "scope", "metric", "rows", "mean", "p50", "p95", "maximum"])
    math_rows = frame.loc[frame["source"].eq("math_vi")].copy()
    levels = math_rows["level"] if "level" in math_rows else pd.Series(None, index=math_rows.index, dtype=object)
    math_rows["level_display"] = levels.map(lambda x: "unknown" if pd.isna(x) else str(x))
    math_levels = (pd.crosstab(math_rows["level_display"], math_rows["split"])
                   .reindex(columns=SPLITS, fill_value=0))
    math_levels.index.name = "MATH_level"
    review_rows = []
    for field in ("review_status", "translation_review_status"):
        if field in frame:
            counts = frame.groupby(["source", field], dropna=False).size()
            for (source, status), count in counts.items():
                review_rows.append(dict(source=source, field=field,
                                        stored_status=None if pd.isna(status) else str(status), rows=int(count)))
    reviews = pd.DataFrame(review_rows, columns=["source", "field", "stored_status", "rows"])
    return dict(source_split=source_split, answer_types=answer_types, math_levels=math_levels,
                train_lengths=lengths, review_metadata=reviews)


def structure_summary(frame: pd.DataFrame, identity: dict) -> dict:
    """Return structural diagnostics with separate record and affected-ID counts."""
    tables = structure_tables(frame)
    groups = frame["group_id"].replace(r"^\s*$", pd.NA, regex=True)
    known = frame.loc[groups.notna(), ["id", "split"]].assign(group_id=groups.dropna())
    leaking = known.groupby("group_id")["split"].nunique().loc[lambda x: x.gt(1)].index
    findings = []
    for identifier in frame.loc[frame["id"].duplicated(keep=False), "id"]:
        findings.append(dict(id=identifier, code="duplicate_id"))
    for identifier in frame.loc[groups.isna(), "id"]:
        findings.append(dict(id=identifier, code="missing_group_id"))
    for identifier in known.loc[known["group_id"].isin(leaking), "id"]:
        findings.append(dict(id=identifier, code="group_crosses_splits"))
    def records(table):
        return table.reset_index().to_dict("records")
    return dict(**identity, scope="dataset_structure_only", rows=len(frame),
                unique_ids=int(frame["id"].nunique()), known_groups=int(groups.nunique()),
                group_leakage_groups=len(leaking), structural_finding_records=len(findings),
                structural_finding_ids=len({f["id"] for f in findings}), findings=findings,
                source_split_rows=records(tables["source_split"]),
                answer_type_rows=records(tables["answer_types"]),
                math_level_rows=records(tables["math_levels"]),
                train_length_rows=tables["train_lengths"].to_dict("records"),
                review_metadata_rows=tables["review_metadata"].to_dict("records"),
                length_scope="train", length_units=["Unicode_code_points", "whitespace_separated_units"],
                semantic_quality="not_assessed_by_this_eda", model_accuracy=None,
                model_cost_usd=None, model_latency_s=None, routing_label_distribution=None)


def train_samples(frame: pd.DataFrame, *, per_source: int = 2, seed: int = 42) -> pd.DataFrame:
    """Sample train deterministically without touching review metadata or gold."""
    if type(per_source) is not int or per_source < 1:
        raise ValueError("per_source must be a positive integer")
    columns = ["id", "source", "split", "question"]
    train = frame.loc[frame["split"].eq("train"), columns].sort_values(["source", "id"])
    sampled = [g.sample(n=min(per_source, len(g)), random_state=seed) for _, g in train.groupby("source")]
    result = pd.concat(sampled, ignore_index=True) if sampled else train.reset_index(drop=True)
    result["sample_review_status"] = "not_reviewed"
    return result


def structure_figures(frame: pd.DataFrame) -> dict:
    """Return Matplotlib figures; caller controls display/export and closes them."""
    import matplotlib.pyplot as plt

    tables = structure_tables(frame)
    colors = ["#31688e", "#35b779", "#b88625"]
    fig, ax = plt.subplots(figsize=(8.6, 4.3))
    tables["source_split"].drop(columns="total").plot.barh(stacked=True, ax=ax, color=colors, width=.65)
    ax.set(title="Dataset V2 composition by source and split", xlabel="Questions", ylabel="Source", xlim=(0, None))
    ax.legend(title="Split", loc="upper left", bbox_to_anchor=(1.01, 1), frameon=False)
    ax.grid(axis="x", alpha=.18); ax.set_axisbelow(True); fig.tight_layout()
    figures = dict(source_split=fig)
    train = frame.loc[frame["split"].eq("train")]
    fig, ax = plt.subplots(figsize=(8.6, 4.3))
    groups = [(s, g["question"].str.len().to_numpy()) for s, g in train.groupby("source")]
    if groups:
        ax.boxplot([v for _, v in groups], orientation="horizontal", patch_artist=True,
                   boxprops=dict(facecolor="#a8cde0"), medianprops=dict(color="#244b64"))
        ax.set_yticks(range(1, len(groups) + 1), [s for s, _ in groups])
    ax.set(title="Question length — TRAIN only", xlabel="Unicode code points (not model tokens)", ylabel="Source", xlim=(0, None))
    ax.grid(axis="x", alpha=.18); ax.set_axisbelow(True); fig.tight_layout()
    figures["train_question_lengths"] = fig
    fig, ax = plt.subplots(figsize=(8.6, 4.3))
    if not tables["math_levels"].empty:
        tables["math_levels"].plot.bar(stacked=True, ax=ax, color=colors, width=.65, rot=0)
        ax.legend(title="Split", frameon=False, loc="upper left", bbox_to_anchor=(1.01, 1))
    ax.set(title="MATH source levels — no routing difficulty inferred", xlabel="Stored MATH level", ylabel="Questions", ylim=(0, None))
    ax.grid(axis="y", alpha=.18); ax.set_axisbelow(True); fig.tight_layout()
    figures["math_levels"] = fig
    return figures
