"""Offline batch safety: group boundaries, prior evidence and finite caps."""
from hashlib import sha256
import json
from types import SimpleNamespace

import pandas as pd
import pytest
import yaml

from scripts.run_models import generation_fingerprint
import src.response_budget as budget


@pytest.fixture
def frame():
    rows = []
    for source in ("alpha", "beta"):
        for i in range(7):
            rows.append(dict(id=f"{source}-{i}", group_id=f"{source}-{i // 2}",
                             source=source, split="train", question="1+1?", gold="2", answer_type="number"))
        rows.append(dict(id=f"{source}-heldout", group_id=f"{source}-heldout",
                         source=source, split="test", question="2+2?", gold="4", answer_type="number"))
    return pd.DataFrame(rows)


def test_selection_keeps_groups_excludes_pilot_peers_and_heldout(frame):
    selected, summary = budget.select_expansion(frame, ["alpha-0", "beta-0"], per_source=2)
    assert summary["batch_source_counts"] == {"alpha": 2, "beta": 2}
    assert summary["prior_id_overlap"] == summary["prior_group_overlap"] == 0
    assert summary["pilot_group_peers_deferred"] == 2
    assert selected.split.eq("train").all()
    for group in selected.group_id.unique():
        assert set(frame[frame.group_id.eq(group)].id) <= set(selected.id)
    assert not {"alpha-1", "beta-1"} & set(selected.id)


def test_selection_is_order_independent_and_preserves_input(frame):
    before = frame.copy(deep=True)
    first, _ = budget.select_expansion(frame, ["alpha-0"], per_source=3)
    second, _ = budget.select_expansion(frame.iloc[::-1], ["alpha-0"], per_source=3)
    assert first.id.tolist() == second.id.tolist()
    pd.testing.assert_frame_equal(frame, before)


@pytest.mark.parametrize("prior", [[], ["missing"], ["alpha-0", "alpha-0"], ["alpha-heldout"]])
def test_bad_prior_ids_fail_closed(frame, prior):
    with pytest.raises(ValueError):
        budget.select_expansion(frame, prior, per_source=2)


@pytest.mark.parametrize("count", [0, -1, True, 1.5, 500])
def test_invalid_or_unfillable_batch_rejected(frame, count):
    with pytest.raises(ValueError):
        budget.select_expansion(frame, ["alpha-0"], per_source=count)


@pytest.mark.parametrize("defect", ["duplicate", "cross_split", "cross_source", "missing_group"])
def test_structural_group_defects_rejected(frame, defect):
    if defect == "duplicate":
        frame.loc[1, "id"] = frame.loc[0, "id"]
    elif defect == "cross_split":
        frame.loc[1, "split"] = "test"
    elif defect == "cross_source":
        frame.loc[1, "source"] = "other"
    else:
        frame.loc[1, "group_id"] = None
    with pytest.raises(ValueError):
        budget.select_expansion(frame, ["alpha-0"], per_source=2)


@pytest.mark.parametrize("tier,provider,cap,pin,pout,expected", [
    ("local", "ollama", 1024, 0, 0, 0),
    ("flash", "groq", 3072, .17, .36, .94),
    ("pro", "groq", 6144, .33, .71, 1.91),
])
def test_reserves_include_full_context_and_output_once(tier, provider, cap, pin, pout, expected):
    cfg = dict(provider=provider, model="fixture", max_output_tokens=cap, price_in=pin, price_out=pout)
    result = budget.tier_budget(tier, cfg, 40)
    assert result["modeled_reserve_ceiling_usd"] == expected
    assert result["total_output_token_cap"] == 40 * cap
    assert result["native_http_cap"] == 40 * (1 if tier == "local" else 2)
    assert result["billed_fee_usd"] is None and result["retry_cap"] == 0
    if tier != "local":
        assert result["input_reservation_per_call"] == 131072


def test_packet_checks_generation_fingerprint_and_prior_readiness(frame, tmp_path, monkeypatch):
    dataset_path = tmp_path / "dataset.jsonl"
    dataset_path.write_text(frame.to_json(orient="records", lines=True))
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(dict(version="fixture", files=[dict(
        path=dataset_path.name, sha256=sha256(dataset_path.read_bytes()).hexdigest(),
        size_bytes=dataset_path.stat().st_size)])))
    identity = dict(dataset_version="fixture", dataset_sha256=sha256(dataset_path.read_bytes()).hexdigest(),
                    dataset_manifest_sha256=sha256(manifest_path.read_bytes()).hexdigest())
    tiers = {}
    for tier, provider, cap in (("local", "ollama", 1024), ("flash", "groq", 3072), ("pro", "groq", 6144)):
        tiers[tier] = dict(provider=provider, model=tier, max_output_tokens=cap,
                           price_in=0, price_out=0, rpm=1, max_workers=1)
    profile = dict(tiers=tiers, generation=dict(temperature=0))
    contract = dict(**identity, tier_order=list(budget.TIERS), tiers={})
    for tier, cfg in tiers.items():
        client = SimpleNamespace(provider=cfg["provider"], model=tier, cfg=cfg, temperature=0, max_output_tokens=cfg["max_output_tokens"])
        contract["tiers"][tier] = dict(model=tier, generation_config_sha256=generation_fingerprint(client, {}))
    cp, mp, pp = (tmp_path / n for n in ("contract.json", "prior-sources.json", "profile.yaml"))
    cp.write_text(json.dumps(contract))
    mp.write_text(json.dumps(dict(sources=[dict(tier=t, ids=["alpha-0"]) for t in budget.TIERS])))
    pp.write_text(yaml.safe_dump(profile))
    monkeypatch.setattr(budget, "build_labels_from_manifest", lambda *a, **kw: (None, dict(assigned_rows=1, unknown_rows=0), None))
    result = budget.prepare_packet(dataset_path, mp, cp, pp, per_source=2)
    assert result["status"] == "PREPARED_NOT_LIVE_ADMITTED"
    assert result["generation_calls"] == result["http_calls"] == 0
    assert result["resume_implemented"] is False
    assert all(s["split"] == "train" for s in result["scopes"].values())
    profile["tiers"]["flash"]["max_output_tokens"] = 123
    pp.write_text(yaml.safe_dump(profile))
    with pytest.raises(ValueError, match="drift"):
        budget.prepare_packet(dataset_path, mp, cp, pp, per_source=2)


def test_cli_does_not_overwrite_existing_packet(tmp_path, monkeypatch):
    import scripts.prepare_response_budget as cli
    output = tmp_path / "packet.json"
    output.write_text("preserve existing")
    monkeypatch.setattr(cli, "prepare_packet", lambda *a, **kw: pytest.fail("must not rebuild"))
    args = ["--data", "x", "--prior-manifest", "x", "--prior-contract", "x", "--profile", "x", "--output", str(output)]
    with pytest.raises(ValueError, match="exists"):
        cli.main(args)
    assert output.read_text() == "preserve existing"
