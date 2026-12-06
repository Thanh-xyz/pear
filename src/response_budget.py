"""Offline, group-aware preparation of one bounded response expansion batch.

Reads pinned evidence; never constructs a model client or makes a request.
Native runner limits are per invocation. This packet does not implement a
cross-process quota service or authorize restarting a consumed budget.
"""
from __future__ import annotations

from collections import deque
from decimal import Decimal, ROUND_CEILING
from hashlib import sha256
import json
from pathlib import Path
import random
from types import SimpleNamespace

import pandas as pd
import yaml

from scripts.run_models import generation_fingerprint
from src.data_adapters import content_hash
from src.labeling import load_dataset, validate_contract
from src.multisource_labels import build_labels_from_manifest

TIERS = ("local", "flash", "pro")


def select_expansion(frame, prior_ids, *, per_source=10, seed=42):
    """Select complete train groups, equally by source, excluding pilot groups."""
    if type(per_source) is not int or per_source < 1 or type(seed) is not int:
        raise ValueError("Positive integer per_source and integer seed required")
    data = pd.DataFrame(frame).copy()
    if not {"id", "split", "source", "group_id"}.issubset(data.columns):
        raise ValueError("Dataset needs id/split/source/group_id")
    for col in ("id", "source", "group_id"):
        if not data[col].map(lambda x: isinstance(x, str) and bool(x)).all():
            raise ValueError("IDs, groups and sources must be nonempty strings")
    if data.id.duplicated().any() or data.groupby("group_id").split.nunique().gt(1).any():
        raise ValueError("Duplicate IDs or cross-split groups")
    if not data.split.isin(("train", "val", "test")).all():
        raise ValueError("Unknown dataset split")
    if data.groupby("group_id").source.nunique().gt(1).any():
        raise ValueError("Cross-source group needs explicit allocation")
    prior_ids = list(prior_ids)
    if not prior_ids or len(set(prior_ids)) != len(prior_ids) or set(prior_ids) - set(data.id):
        raise ValueError("Prior scope requires unique, known IDs")
    pilot = data[data.id.isin(prior_ids)]
    if not pilot.split.eq("train").all():
        raise ValueError("Prior development scope must be train only")
    train = data[data.split.eq("train")]
    remaining = train[~train.id.isin(prior_ids)]
    eligible = remaining[~remaining.group_id.isin(pilot.group_id)]
    rng = random.Random(seed)
    pools = []
    for source in sorted(train.source.unique()):
        grouped = eligible[eligible.source.eq(source)].groupby("group_id", sort=True)
        groups = [sorted(g.id.tolist()) for _, g in grouped]
        rng.shuffle(groups)
        combinations = {0: []}
        for ids in groups:
            for count, chosen in sorted(list(combinations.items()), reverse=True):
                new_count = count + len(ids)
                if new_count <= per_source and new_count not in combinations:
                    combinations[new_count] = chosen + [ids]
            if per_source in combinations:
                break
        if per_source not in combinations:
            raise ValueError(f"Insufficient complete groups for source {source}")
        pools.append(deque(combinations[per_source]))
    ids = []
    while any(pools):
        for pool in pools:
            if pool:
                ids.extend(pool.popleft())
    batch = data.set_index("id", drop=False).loc[ids].reset_index(drop=True)
    summary = dict(
        dataset_rows=len(data), train_rows=len(train), prior_train_ids=len(pilot),
        remaining_train_ids=len(remaining), eligible_train_ids=len(eligible),
        pilot_group_peers_deferred=len(remaining) - len(eligible),
        batch_rows=len(batch), batch_groups=int(batch.group_id.nunique()),
        batch_source_counts={str(k): int(v) for k, v in batch.groupby("source").size().items()},
        remaining_train_after_batch=len(remaining) - len(batch),
        heldout_counts={str(k): int(v) for k, v in data[~data.split.eq("train")].groupby("split").size().items()},
        seed=seed, prior_id_overlap=len(set(ids) & set(prior_ids)),
        prior_group_overlap=len(set(batch.group_id) & set(pilot.group_id)),
    )
    return batch, summary


def tier_budget(tier, cfg, rows, *, context_bound=131072):
    """Use the same full-context dollar reservation as GroqClient, not usage."""
    if type(rows) is not int or rows < 1 or tier not in TIERS:
        raise ValueError("Known tier and positive batch size required")
    cap = cfg["max_output_tokens"]
    if type(cap) is not int or cap < 1:
        raise ValueError("Positive output cap required")
    cloud = tier != "local"
    if cfg["provider"] != ("groq" if cloud else "ollama"):
        raise ValueError("Unreviewed provider")
    if cloud and (type(context_bound) is not int or context_bound < cap):
        raise ValueError("Invalid context reservation bound")
    prices = [Decimal(str(cfg[k])) for k in ("price_in", "price_out")]
    if any(not p.is_finite() or p < 0 for p in prices):
        raise ValueError("Finite nonnegative pinned prices required")
    reserve = ((Decimal(context_bound) * prices[0] + Decimal(cap) * prices[1])
               * rows / Decimal(1_000_000)) if cloud else Decimal(0)
    return dict(
        tier=tier, model=cfg["model"], generation_cap=rows, retry_cap=0,
        metadata_http_cap=rows if cloud else 0, native_http_cap=rows * (2 if cloud else 1),
        output_cap_per_call=cap, total_output_token_cap=rows * cap,
        input_reservation_per_call=context_bound if cloud else None,
        total_input_token_reservation=rows * context_bound if cloud else None,
        modeled_reserve_required_usd=float(reserve),
        modeled_reserve_ceiling_usd=float(reserve.quantize(Decimal(".01"), rounding=ROUND_CEILING)),
        billed_fee_usd=None, input_token_count="unknown; context bound is not a tokenizer count",
        deadline_seconds=3000 if cloud else 3600, request_timeout_seconds=60 if cloud else 90,
        workers=1, rpm=1 if cloud else None,
    )


def prepare_packet(data_path, prior_manifest, prior_contract, profile_path, *, per_source=10, seed=42):
    data, identity = load_dataset(data_path)
    contract = json.loads(Path(prior_contract).read_text())
    validate_contract(contract, identity)
    manifest = json.loads(Path(prior_manifest).read_text())
    # Reuse the production validator; verifies raw/ledger hashes and all IDs.
    ids_by_tier = {tier: [] for tier in TIERS}
    for source in manifest["sources"]:
        ids_by_tier[source["tier"]].extend(source["ids"])
    prior_ids = ids_by_tier["local"]
    if any(len(ids) != len(set(ids)) or set(ids) != set(prior_ids) for ids in ids_by_tier.values()):
        raise ValueError("Pilot source scopes overlap or differ across tiers")
    _, reviewed, _ = build_labels_from_manifest(
        data, identity, prior_manifest, contract=contract,
        scope_ids=prior_ids, apply_manual=True)
    if reviewed["unknown_rows"] or reviewed["assigned_rows"] != len(prior_ids):
        raise ValueError("Prior reviewed pilot is not fully ready")
    profile = yaml.safe_load(Path(profile_path).read_text())
    specs = {}
    for tier in TIERS:
        cfg = profile["tiers"][tier]
        client = SimpleNamespace(provider=cfg["provider"], model=cfg["model"], cfg=cfg,
                                 temperature=profile["generation"]["temperature"],
                                 max_output_tokens=cfg["max_output_tokens"])
        fingerprint = generation_fingerprint(client, {})
        if cfg["model"] != contract["tiers"][tier]["model"] or fingerprint != contract["tiers"][tier]["generation_config_sha256"]:
            raise ValueError(f"Model/generation drift for {tier}")
        if tier != "local" and (cfg.get("rpm") != 1 or cfg.get("max_workers") != 1):
            raise ValueError("Pinned cloud profile requires serial 1 RPM")
        specs[tier] = dict(model=cfg["model"], generation_config_sha256=fingerprint)
    batch, summary = select_expansion(data, prior_ids, per_source=per_source, seed=seed)
    scopes = {tier: dict(**identity, split="train", tier=tier, **specs[tier],
                        selected_ids=batch.id.tolist(),
                        question_content_sha256_by_id={row["id"]: content_hash(row) for row in batch.to_dict("records")})
              for tier in TIERS}
    budgets = [tier_budget(tier, profile["tiers"][tier], len(batch)) for tier in TIERS]
    return dict(status="PREPARED_NOT_LIVE_ADMITTED", **identity, summary=summary,
                input_pins=[dict(role=role, path=str(p), sha256=sha256(Path(p).read_bytes()).hexdigest())
                            for role, p in (("dataset", data_path), ("prior_manifest", prior_manifest),
                                            ("prior_contract", prior_contract), ("model_profile", profile_path))],
                prior_pilot_ids=prior_ids, prior_reviewed_rows=reviewed["assigned_rows"],
                model_contract=dict(**identity, tier_order=list(TIERS), tiers=specs), scopes=scopes,
                budgets=budgets, generation_calls=0, http_calls=0,
                profile_sha256=sha256(Path(profile_path).read_bytes()).hexdigest(),
                total_native_http_cap=sum(b["native_http_cap"] for b in budgets),
                total_generation_cap=sum(b["generation_cap"] for b in budgets),
                total_output_token_cap=sum(b["total_output_token_cap"] for b in budgets),
                total_modeled_reserve_ceiling_usd=float(sum(Decimal(str(b["modeled_reserve_ceiling_usd"])) for b in budgets)),
                new_review_status="not_reviewed", production_labels_written=False,
                execution_order=list(TIERS), inter_cloud_tier_cooldown_seconds=65,
                live_gates=["Recheck authenticated Free plan, model metadata and shared quota before launch",
                            "Require live context bound 131072; changed profile/metadata needs a new budget",
                            "Bind command and input hashes, acquire exclusive one-time execution claim",
                            "Start with zero spent; record all attempts and reservations cumulatively",
                            "No blind restart: reconcile receipts/unknown attempts and subtract spent caps/deadline first"],
                resume_implemented=False,
                resume_policy="Native RunLimits is per invocation; do not rerun these full caps. Continuation requires separately reconciled remaining-budget packet.")
