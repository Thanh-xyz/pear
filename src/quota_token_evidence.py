"""Local GPT-OSS reference counts, never Groq quota admission evidence.

No network or model code executes here. Load only an explicitly downloaded,
hash-pinned official tokenizer and Jinja template, with isolated pinned tooling.
The caller must separately establish provider rendering/framing and quota usage.
"""
from __future__ import annotations

from datetime import date
from hashlib import sha256
from importlib import metadata
import json
from pathlib import Path
import sys

import pandas as pd

from src.prompts import SYSTEM_SOLVER, solver_prompt
from src.quota_admission import build_prompt_inventory

MODEL = "openai/gpt-oss-120b"
REVISION = "b5c939de8f754692c1647ca79fbf85e8c1e70f8a"
STATUS = "LOCAL_REFERENCE_COUNTS_NOT_PROVIDER_ATTESTED"
FILES = {
    "tokenizer.json": "0614fe83cadab421296e664e1f48f4261fa8fef6e03e63bb75c20f38e37d07d3",
    "tokenizer_config.json": "9279e942392b742d633c7adbb89ebe002c98399db8926a7af5125c726f404070",
    "chat_template.jinja": "a4c9919cbbd4acdd51ccffe22da049264b1b73e59055fa58811a99efbd7c8146",
    "LICENSE": "58d1e17ffe5109a7ae296caafcadfdbe6a7d176f0bc4ab01e12a689b0499d8bd",
}
VERSIONS = {"tokenizers": "0.22.2", "Jinja2": "3.1.6", "MarkupSafe": "3.0.3"}


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def message_digest(messages):
    return sha256(json.dumps(messages, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def verify_snapshot(snapshot_dir):
    """Require every reviewed immutable asset; never resolve or download files."""
    root = Path(snapshot_dir).resolve()
    pins = []
    for name, expected in FILES.items():
        path = root / name
        if not path.is_file() or digest(path) != expected:
            raise ValueError("Official snapshot asset missing/hash drift: " + name)
        pins.append({"file": name, "path": str(path), "sha256": expected,
                     "bytes": path.stat().st_size,
                     "source_url": f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{name}"})
    return pins


def load_local_renderer(snapshot_dir, tooling_dir, *, render_date):
    """Sandbox Jinja + tokenizer JSON only; no Transformers/remote code loader."""
    date.fromisoformat(render_date)
    verify_snapshot(snapshot_dir)
    tooling = Path(tooling_dir).resolve()
    if not tooling.is_dir():
        raise ValueError("Explicit isolated tooling directory required")
    sys.path.insert(0, str(tooling))
    versions = {}
    for name, expected in VERSIONS.items():
        dist = metadata.distribution(name)
        if dist.version != expected or not Path(dist.locate_file("")).resolve().is_relative_to(tooling):
            raise ValueError("Pinned isolated tool version/path mismatch: " + name)
        versions[name] = dist.version
    from jinja2.sandbox import ImmutableSandboxedEnvironment
    from tokenizers import Tokenizer
    import jinja2
    import markupsafe
    import tokenizers
    for module in (jinja2, markupsafe, tokenizers):
        if not Path(module.__file__).resolve().is_relative_to(tooling):
            raise ValueError("Imported tool module is not from isolated directory")
    tokenizer = Tokenizer.from_file(str(Path(snapshot_dir) / "tokenizer.json"))
    tokenizer.no_truncation()
    tokenizer.no_padding()
    # Hugging Face chat-template rendering uses these same whitespace flags.
    env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True)
    env.globals["strftime_now"] = lambda fmt: date.fromisoformat(render_date).strftime(fmt)
    def raise_exception(message):
        raise ValueError(message)
    env.globals["raise_exception"] = raise_exception
    template = env.from_string((Path(snapshot_dir) / "chat_template.jinja").read_text())
    config = json.loads((Path(snapshot_dir) / "tokenizer_config.json").read_text())
    def render(messages):
        # reasoning_effort/model_identity are intentionally omitted: use the
        # official template defaults. This is not an assertion about Groq.
        text = template.render(messages=messages, tools=None, builtin_tools=None,
                               add_generation_prompt=True, **{
                                   k: config[k] for k in ("bos_token", "eos_token", "pad_token")})
        ids = tokenizer.encode(text, add_special_tokens=False).ids
        return text, ids
    return render, tokenizer, versions


def count_rows(items, inventory, render):
    """Bind each locally rendered count to the exact solver message hash."""
    expected = {r["id"]: r for r in inventory}
    if len(expected) != len(inventory) or len(items) != len(inventory):
        raise ValueError("Duplicate or mismatched inventory")
    rows = []
    for item in items:
        messages = [{"role": "system", "content": SYSTEM_SOLVER},
                    {"role": "user", "content": solver_prompt(item["question"], item["answer_type"])}]
        fingerprint = message_digest(messages)
        if item["id"] not in expected or fingerprint != expected[item["id"]]["messages_sha256"]:
            raise ValueError("Prompt message fingerprint drift")
        rendered, token_ids = render(messages)
        if not token_ids or not all(type(v) is int and v >= 0 for v in token_ids):
            raise ValueError("Invalid local token IDs")
        rows.append({"id": item["id"], "source": item["source"], "group_id": item["group_id"],
                     "messages_sha256": fingerprint, "local_reference_input_tokens": len(token_ids),
                     "rendered_sha256": sha256(rendered.encode()).hexdigest(),
                     "token_ids_sha256": sha256(json.dumps(token_ids, separators=(",", ":")).encode()).hexdigest(),
                     "content_utf8_bytes": expected[item["id"]]["content_utf8_bytes"],
                     "provider_attested_input_tokens": None, "status": STATUS})
    if [r["id"] for r in rows] != [r["id"] for r in inventory]:
        raise ValueError("Inventory order differs from packet")
    return rows


def summarize(rows, *, output_cap, hypothetical_tpd=200000):
    if not rows or type(output_cap) is not int or output_cap <= 0:
        raise ValueError("Nonempty scope and positive output cap required")
    frame = pd.DataFrame(rows)
    count = int(frame.local_reference_input_tokens.sum())
    output = len(rows) * output_cap
    return {"status": STATUS, "rows": len(rows), "groups": int(frame.group_id.nunique()),
            "source_counts": {str(k): int(v) for k, v in frame.source.value_counts().items()},
            "local_reference_input_tokens": count, "reserved_output_tokens": output,
            "local_reference_input_tokens_max_per_call": int(frame.local_reference_input_tokens.max()),
            "local_reference_max_input_plus_output_per_call": int(frame.local_reference_input_tokens.max()) + output_cap,
            "local_reference_input_plus_output_reserve": count + output,
            "hypothetical_tpd_limit": hypothetical_tpd,
            "headroom_if_wholly_unused_under_local_reference": hypothetical_tpd - count - output,
            "provider_attested_input_tokens": None, "current_remaining_quota": None,
            "server_framing_verified": False, "live_admitted": False}


def build_reference_counts(packet_path, snapshot_dir, tooling_dir, *, proposal_audit, render_date):
    from src.response_budget_next import validate_pins
    packet_path = Path(packet_path)
    packet = json.loads(packet_path.read_text())
    validate_pins(packet)
    if packet["scopes"]["pro"]["model"] != MODEL:
        raise ValueError("Only the pinned120B tokenizer is in scope")
    pins = verify_snapshot(snapshot_dir)
    render, tokenizer, versions = load_local_renderer(snapshot_dir, tooling_dir, render_date=render_date)
    data_pin = next(p for p in packet["input_pins"] if p["role"] == "dataset")
    frame = pd.read_json(data_pin["path"], lines=True, dtype={"id": str, "gold": str})
    inventories = build_prompt_inventory(packet)
    ids = packet["scopes"]["pro"]["selected_ids"]
    selected = frame.set_index("id").loc[ids].reset_index()
    rows = count_rows(selected.to_dict("records"), inventories["pro"], render)
    prior = json.loads(Path(proposal_audit).read_text())
    if prior["packet_sha256"] != digest(packet_path):
        raise ValueError("Proposal belongs to another packet")
    proposal_ids = prior["proposal"]["selected_ids"]
    dropped = prior["proposal"]["dropped_ids"]
    if (len(proposal_ids) != len(set(proposal_ids)) or len(dropped) != len(set(dropped))
            or not set(dropped) <= set(ids) or set(proposal_ids) != set(ids) - set(dropped)
            or set(proposal_ids).intersection(dropped)):
        raise ValueError("Proposal IDs/dropped IDs inconsistent")
    rows28 = [r for r in rows if r["id"] in set(proposal_ids)]
    for kept in (set(ids), set(proposal_ids)):
        groups = set(frame[frame.id.isin(kept)].group_id)
        if set(frame[frame.group_id.isin(groups)].id) != kept:
            raise ValueError("Scope/proposal cuts a dataset group")
    cap = next(b["output_cap_per_call"] for b in packet["budgets"] if b["tier"] == "pro")
    # Small deterministic serialization probe records how the official defaults
    # were actually rendered, without storing any dataset question text.
    example, example_ids = render([{"role": "system", "content": "Solve."},
                                   {"role": "user", "content": "1+1?"}])
    for special, expected_id in [("<|start|>", 200006), ("<|message|>", 200008), ("<|end|>", 200007)]:
        if tokenizer.token_to_id(special) != expected_id:
            raise ValueError("Special token identity drift")
    return {"schema_version": "gpt-oss-local-reference-v1", "status": STATUS,
            "model": MODEL, "revision": REVISION, "scope_tiers": ["pro"],
            "reuse_for_20b": False, "tokenizer_identity_20b_verified": False,
            "packet_sha256": digest(packet_path), "dataset_sha256": packet["dataset_sha256"],
            "proposal_audit_sha256": digest(proposal_audit), "snapshot_pins": pins,
            "loader_versions": versions, "render_date": render_date,
            "render_options": {"messages": "system SYSTEM_SOLVER + user solver_prompt",
                               "add_generation_prompt": True, "tools": None, "builtin_tools": None,
                               "reasoning_effort": "official template default medium; not Groq attested",
                               "model_identity": "official template default",
                               "special_token_handling": "tokenizer.json added tokens; encode(add_special_tokens=False)",
                               "truncation": False, "padding": False, "remote_code": False,
                               "network_in_counter": False},
            "serialization_probe": {"rendered": example, "token_count": len(example_ids),
                                    "token_ids": example_ids},
            "packet32": summarize(rows, output_cap=cap), "proposal28": summarize(rows28, output_cap=cap),
            "rows": rows, "proposal_ids": proposal_ids, "dropped_ids": dropped,
            "provider_attestation": None, "accepted_admission_proof_written": False,
            "project_http": 0, "generation_calls": 0, "claims_created": 0,
            "limitations": ["Local official template counts do not attest Groq Responses rendering/framing",
                            "The template injects a default system block and maps supplied system content to developer instructions",
                            "Groq reasoning defaults, date, identity and other server defaults are not verified by this count",
                            "Remaining/reset/quota pools/concurrent usage/exclusivity remain separate gates",
                            "Only120B snapshot was downloaded; do not infer20B tokenizer equality",
                            "Proposal28 remains a proposal, not a new packet or fallback admission"]}
