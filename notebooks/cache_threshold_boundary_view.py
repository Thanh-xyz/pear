"""AP495 synthetic boundary observations; decisions come from SemanticCache."""
from pathlib import Path
import hashlib

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.cache import SemanticCache, _l2_normalize


def replay():
    """Each row is an isolated cache, with matching numbers and distinct keys."""
    stored, query = [1.0, 0.0], [3.0, 4.0]
    score = float((_l2_normalize(stored)[None, :] @ _l2_normalize(query))[0])
    # Move theta rather than inventing sub-float32-resolution embeddings.
    cases = [(name, score + offset, stored, query) for name, offset in (
        ("above_threshold", -1e-6), ("equal_threshold", 0.0),
        ("below_within_tolerance", 0.5e-12),
        ("below_outside_tolerance", 2e-12), ("below_threshold", 1e-6),
    )]
    cases += [
        ("theta_one_distinct_vectors", 1.0, [1.0, 0.0], [1.0, 1e-5]),
        ("theta_one_miss", 1.0, [1.0, 0.0], [1.0, 0.01]),
        ("clipped_roundoff_control", 1.0, [1.0] * 9, [1.0 + 1e-8] + [1.0] * 8),
    ]
    rows = []
    for name, threshold, left, right in cases:
        cache = SemanticCache(threshold=threshold)
        entry = cache.put("synthetic stored 7", "synthetic cached answer", "local",
                          embedding=left)
        # Observe precisely the normalized float32 matrix product used by get.
        unit = _l2_normalize(right)
        raw = float((cache._matrix @ unit)[0])
        result = cache.get("synthetic query 7", embedding=right)
        rows.append(dict(
            case=name, threshold=threshold, stored_embedding=left,
            query_embedding=right, computed_cosine=raw,
            published_similarity=result.similarity, hit=result.hit,
            match_type=result.match_type,
            selected_entry=result.entry.question if result.entry else None,
            selected_answer=result.entry.answer if result.entry else None,
            raw_minus_threshold=raw-threshold,
            normalized_vectors_equal=bool(np.array_equal(entry.embedding, unit)),
            input_vectors_equal=bool(np.array_equal(left, right)),
            review_status="not_reviewed", synthetic=True,
        ))
    return pd.DataFrame(rows)


def plot_boundary(frame):
    """Zoom only on tolerance-scale cases; larger controls remain in the table."""
    zoom = frame[frame.case.isin([
        "equal_threshold", "below_within_tolerance", "below_outside_tolerance"
    ])]
    fig, ax = plt.subplots(figsize=(10, 4.5), constrained_layout=True)
    for hit, label, color in [(True, "semantic hit", "tab:green"),
                              (False, "miss", "tab:red")]:
        group = zoom[zoom.hit == hit]
        ax.scatter(group.raw_minus_threshold * 1e12, group.case,
                   label=label, color=color, s=90, zorder=3)
    ax.axvline(0, color="black", label="computed cosine = theta")
    ax.axvline(-1, color="tab:blue", linestyle="--",
               label="existing tolerance boundary (approximately)")
    ax.set(xlabel="(computed cosine - theta) × 10¹² [dimensionless]",
           ylabel="Synthetic isolated case",
           title=f"Synthetic boundary zoom: n={len(zoom)} / {len(frame)} isolated lookups")
    ax.grid(axis="x", alpha=0.3)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.20), fontsize=8)
    return fig


def provenance(root):
    return {p: hashlib.sha256((Path(root) / p).read_bytes()).hexdigest()
            for p in ("src/cache.py", "notebooks/cache_threshold_boundary_view.py")}
