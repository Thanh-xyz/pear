"""Week 5 hard-question chains with a single-writer JSONL checkpoint and an offline CLI."""
from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import marshal
import os
import sys
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from statistics import fmean
from typing import Any

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import answer_extract, metrics
from src.chains import chain as chain_engine
from src.chains.chain import CHAIN_CONFIGS, TUTOR_MODES, _default_client_factory, _read_attr, run_chain

VALID_SPLITS = ("train", "val", "test")
HARD_LABELS = (2, 3)
DEFAULT_CONFIGS = ("C0", "C1", "C2", "C2-mix")
_OUTCOMES = ("final_text", "solved_text", "correct", "error")
_TELEMETRY = (
    "verify_passed", "verify_loops", "total_calls", "input_tokens", "output_tokens",
    "thinking_tokens", "cost_usd", "latency_s",
)


def _guard_split(split_name: str, confirm_live_test: bool) -> None:
    if split_name not in VALID_SPLITS:
        raise ValueError(f"split_name must be one of {VALID_SPLITS}")
    if split_name == "test" and confirm_live_test is not True:
        raise PermissionError("Split 'test' requires confirm_live_test=True (--confirm-live-test)")


def _validate_configs(configs: Sequence[str]) -> tuple[str, ...]:
    if not configs or any(config not in CHAIN_CONFIGS for config in configs):
        raise ValueError(f"Expected one or more chain configs from {CHAIN_CONFIGS}")
    return tuple(dict.fromkeys(configs))


def select_hard_questions(
    rows: Sequence[Mapping[str, Any]],
    *,
    split_name: str = "val",
    labels: Sequence[int] = HARD_LABELS,
    confirm_live_test: bool = False,
) -> list[dict[str, Any]]:
    """Check all input rows for held-out data before dispatching any question."""
    _guard_split(split_name, confirm_live_test)
    selected = []
    for row in rows:
        split = row.get("split")
        if split == "test":
            _guard_split(split, confirm_live_test)
        label = row.get("label")
        if split == split_name and type(label) is int and label in labels:
            selected.append(dict(row))
    return selected


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Expected a non-empty string for {field}")
    return value


def _invalid_constant(value: str) -> None:
    raise ValueError(f"Invalid JSON constant {value}")


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False,
                      separators=(",", ":")).encode("ascii")


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _callable_identity(fn: Any) -> dict[str, Any]:
    """Fingerprint implementation, never repr/credentials or mutable call counters.

    Opaque injected clients/graders must declare external settings via execution_identity.
    Their closure/object state cannot safely be inferred by inspecting arbitrary objects.
    """
    target = fn if inspect.isfunction(fn) else type(fn)
    identity = {"module": target.__module__, "name": target.__qualname__}
    code = getattr(target, "__code__", None)
    if code is not None:
        identity["code_sha256"] = hashlib.sha256(marshal.dumps(code)).hexdigest()
    source = inspect.getsourcefile(target)
    if source and Path(source).is_file():
        identity["source_sha256"] = hashlib.sha256(Path(source).read_bytes()).hexdigest()
    return identity


def _run_manifest(
    scope: Mapping[str, Any], *, configs: Sequence[str], split_name: str,
    solve_tier: str, aux_tier: str, tutor_mode: str, max_verify_retries: int,
    client_factory: Any, grader: Any, execution_identity: Mapping[str, Any] | None,
) -> dict[str, Any]:
    root = Path(__file__).resolve().parents[1]
    files = ["scripts/run_chains.py", "src/chains/chain.py", "src/answer_extract.py",
             "src/llm_client.py", "src/config.py"]
    hashes = {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in files}
    prompts = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
               for p in sorted(chain_engine.PROMPTS_DIR.glob("*.txt"))}
    # Do not import src.config: importing it loads .env. Mock paths stay fully offline.
    profile = None
    if client_factory is None:
        profile_path = Path(os.getenv("NLP_MODELS_CONFIG") or "configs/models.yaml")
        if not profile_path.is_absolute():
            profile_path = root / profile_path
        profile = hashlib.sha256(profile_path.read_bytes()).hexdigest()
    payload = {
        "scope_sha256": _digest(scope), "scope_count": len(scope), "split": split_name,
        "configs": list(configs), "solve_tier": solve_tier, "aux_tier": aux_tier,
        "tutor_mode": tutor_mode, "max_verify_retries": max_verify_retries,
        "code_sha256": hashes, "prompt_sha256": prompts,
        "inline_prompts_sha256": _digest([chain_engine._ZERO_SHOT_PROMPT, chain_engine._COT_PROMPT]),
        "model_profile_sha256": profile,
        "client": _callable_identity(client_factory or _default_client_factory),
        "grader": _callable_identity(grader or _grade),
        "execution_identity_sha256": _digest(execution_identity),
    }
    return {"schema_version": 1, "fingerprint": _digest(payload), "payload": payload}


def _bind_manifest(path: Path, expected: dict[str, Any]) -> None:
    """Create once, fail closed on legacy/drift/corruption; never repair old files."""
    manifest_path = path.with_name(path.name + ".manifest.json")
    guidance = ("Checkpoint manifest missing, invalid or drifted. Preserve existing files; "
                "use a NEW output_jsonl path for changed inputs/configuration. "
                "Legacy checkpoints require a separate reviewed migration, not automatic adoption.")

    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate manifest key")
            result[key] = value
        return result

    if manifest_path.exists():
        try:
            actual = json.loads(manifest_path.read_text(encoding="utf-8"),
                                parse_constant=_invalid_constant, object_pairs_hook=unique_object)
            if _canonical(actual) != _canonical(expected):
                raise ValueError("Manifest mismatch")
        except (ValueError, UnicodeError, OSError) as exc:
            raise ValueError(guidance) from exc
        return
    if path.exists() and path.stat().st_size:
        raise ValueError(guidance)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation + fsync: a crash cannot lead to generation before the binding is saved.
    with manifest_path.open("x", encoding="ascii") as stream:
        stream.write(_canonical(expected).decode("ascii") + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def _read_checkpoint(
    path: Path, split_name: str, configs: Sequence[str],
) -> tuple[list[dict[str, Any]], str]:
    records = []
    seen = set()
    separator = ""
    with path.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            separator = "" if line.endswith("\n") else "\n"
            if not line.strip():
                continue
            try:
                record = json.loads(line, parse_constant=_invalid_constant)
            except ValueError as exc:
                raise ValueError(f"Invalid JSON at checkpoint line {number}") from exc
            if not isinstance(record, dict):
                raise ValueError(f"Expected a JSON object at checkpoint line {number}")
            split = record.get("split")
            if split not in VALID_SPLITS:
                raise ValueError(f"Invalid or missing split at checkpoint line {number}")
            question_id = _required_text(record.get("id"), "id")
            config = record.get("config")
            if config not in CHAIN_CONFIGS:
                raise ValueError(f"Invalid or missing config at checkpoint line {number}")
            if not any(field in record for field in _OUTCOMES):
                raise ValueError(f"Checkpoint line {number} is missing outcome fields")
            err = record.get("error")
            if err is not None and (not isinstance(err, str) or not err.strip()):
                raise ValueError(f"Checkpoint line {number} has invalid error value")
            if err is not None and record.get("correct") is not None:
                raise ValueError(f"Checkpoint line {number} has contradictory error and correct fields")
            if err is None:
                has_text = isinstance(record.get("final_text"), str) and bool(record["final_text"].strip())
                has_grade = isinstance(record.get("correct"), bool)
                if not (has_text or has_grade):
                    raise ValueError(f"Checkpoint line {number} has no outcome (error, final_text, or correct)")
            key = (split, question_id, config)
            if key in seen:
                raise ValueError(f"Duplicate (id, config) for the same split at checkpoint line {number}")
            seen.add(key)
            if split == split_name and config in configs:
                records.append(record)
    return records, separator


def _grade(
    text: str, row: Mapping[str, Any], grader: Callable[[str, str], bool | None] | None,
) -> bool | None:
    gold = row.get("answer") or row.get("gold") or row.get("gold_answer")
    if not isinstance(gold, str) or not gold.strip():
        return None
    if grader is not None:
        return grader(text, gold)
    if text.strip() == gold.strip():
        return True
    if row.get("answer_type"):
        return answer_extract.grade(text, gold, row["answer_type"])[1]
    return (answer_extract.extract_final(text) or text.strip()) == gold.strip()


class _UsageNormalizedClient:
    """Normalize provider usage flags before chain trace aggregation."""

    def __init__(self, client: Any) -> None:
        self.client = client

    def generate(self, prompt: str) -> Any:
        resp = self.client.generate(prompt)
        raw_extra = _read_attr(resp, "extra")
        extra = raw_extra if isinstance(raw_extra, dict) else {}
        if not (extra.get("usage_missing") or extra.get("prior_attempt_usage_unknown")):
            return resp
        return {
            "text": _read_attr(resp, "text"),
            "error": _read_attr(resp, "error"),
            "latency_s": _read_attr(resp, "latency_s"),
            "input_tokens": None,
            "output_tokens": None,
            "thinking_tokens": None,
            "cost_usd": None,
        }


def _run_one(
    row: Mapping[str, Any], config: str, grader: Callable[[str, str], bool | None] | None,
    **chain_options: Any,
) -> dict[str, Any]:
    record = {
        "id": row["id"], "split": row["split"], "label": row["label"], "config": config,
        **dict.fromkeys(_OUTCOMES), **dict.fromkeys(_TELEMETRY),
    }
    raw_factory = chain_options.pop("client_factory", None) or _default_client_factory
    wrapped_factory = lambda tier: _UsageNormalizedClient(raw_factory(tier))
    try:
        result = run_chain(row["question"], config=config, client_factory=wrapped_factory, **chain_options)
        record.update({field: getattr(result, field) for field in _TELEMETRY})
        if any(trace.error for trace in result.traces):
            record["error"] = "step_error"
            return record
        record.update(final_text=result.final_text, solved_text=result.solved_text)
        if not (result.final_text or "").strip() or not (result.solved_text or "").strip():
            record["error"] = "missing_answer"
        elif any(not trace.text.strip() for trace in result.traces):
            record["error"] = "missing_step_response"
    except Exception as exc:
        record["error"] = type(exc).__name__
    if not record["error"]:
        try:
            record["correct"] = _grade(result.solved_text, row, grader)
        except Exception as exc:
            record["error"] = f"grader_{type(exc).__name__}"
    return record


def run_chains_batch(
    rows: Sequence[Mapping[str, Any]],
    configs: Sequence[str] = DEFAULT_CONFIGS,
    *,
    output_jsonl: str | Path,
    client_factory: Callable[[str], Any] | None = None,
    grader: Callable[[str, str], bool | None] | None = None,
    split_name: str = "val",
    confirm_live_test: bool = False,
    solve_tier: str = "pro",
    aux_tier: str = "flash",
    tutor_mode: str = "full",
    max_verify_retries: int = 2,
    max_questions: int | None = None,
    execution_identity: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Resume missing configs for up to max_questions IDs, including partially completed IDs.

    Inject a client factory for offline use. Without one, run_chain uses the project client.
    Every saved outcome, including an error, is terminal for its (split, id, config).
    A .manifest.json sidecar binds the FULL selected scope (not max_questions), options,
    code and prompts. Use a new output path for drift; legacy data is never adopted.
    execution_identity declares version/settings of injected clients and graders (including
    model, endpoint, transport retries); never pass credentials. Opaque state is caller-owned.
    """
    selected = select_hard_questions(rows, split_name=split_name, confirm_live_test=confirm_live_test)
    configs = _validate_configs(configs)
    if max_questions is not None and (type(max_questions) is not int or max_questions < 0):
        raise ValueError("max_questions must be a nonnegative integer")
    if type(max_verify_retries) is not int or max_verify_retries < 0:
        raise ValueError("max_verify_retries must be a nonnegative integer")
    if tutor_mode not in TUTOR_MODES:
        raise ValueError(f"tutor_mode must be one of {TUTOR_MODES}")

    path = Path(output_jsonl)
    records, separator = _read_checkpoint(path, split_name, configs) if path.exists() else ([], "")
    seen = {(record["id"], record["config"]) for record in records}
    input_sig_by_id: dict[str, tuple[Any, ...]] = {}
    for row in selected:
        qid = _required_text(row.get("id"), "id")
        _required_text(row.get("question"), "question")
        sig = tuple(row.get(key) for key in
                    ("question", "label", "answer", "gold", "gold_answer", "answer_type"))
        if qid in input_sig_by_id and input_sig_by_id[qid] != sig:
            raise ValueError(f"Duplicate id {qid!r} with conflicting question/label/gold in input rows")
        input_sig_by_id[qid] = sig
    manifest = _run_manifest(
        input_sig_by_id, configs=configs, split_name=split_name, solve_tier=solve_tier,
        aux_tier=aux_tier, tutor_mode=tutor_mode, max_verify_retries=max_verify_retries,
        client_factory=client_factory, grader=grader, execution_identity=execution_identity,
    )
    _bind_manifest(path, manifest)
    for record in records:
        if (record.get("manifest_sha256") != manifest["fingerprint"]
                or record["id"] not in input_sig_by_id):
            raise ValueError("Checkpoint record does not match manifest; preserve files and use a NEW output_jsonl path")
    pending = []
    for row in selected:
        if len(pending) == max_questions:
            break
        question_id = _required_text(row.get("id"), "id")
        missing = [config for config in configs if (question_id, config) not in seen]
        if missing:
            _required_text(row.get("question"), "question")
            pending.append((row, missing))
            seen.update((question_id, config) for config in missing)

    if not pending:
        return records
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        for row, missing in pending:
            for config in missing:
                record = _run_one(
                    row, config, grader, solve_tier=solve_tier, aux_tier=aux_tier,
                    tutor_mode=tutor_mode, max_verify_retries=max_verify_retries,
                    client_factory=client_factory,
                )
                record["manifest_sha256"] = manifest["fingerprint"]
                try:
                    serialized = json.dumps(record, ensure_ascii=False, allow_nan=False)
                    serialized.encode("utf-8")
                except (TypeError, ValueError, UnicodeEncodeError):
                    record.update(dict.fromkeys(_OUTCOMES + _TELEMETRY), error="serialization_error")
                    serialized = json.dumps(record, ensure_ascii=False, allow_nan=False)
                stream.write(separator + serialized + "\n")
                stream.flush()
                separator = ""
                records.append(record)
    return records


def summarize_chain_records(records: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Use known grades and verifier verdicts, with all label-3 attempts as the rescue denominator."""
    groups = defaultdict(list)
    for record in records:
        groups[record["config"]].append(record)
    summaries = []
    for config, group in groups.items():
        total = len(group)
        valid = [row for row in group if not row.get("error")
                 and ("final_text" not in row or (row["final_text"] or "").strip())]
        graded = [row["correct"] for row in valid if row.get("correct") is not None]
        label3_total = sum(row.get("label") == 3 for row in group)
        label3_graded = sum(row.get("label") == 3 and row.get("correct") is not None for row in valid)
        rescued = sum(row.get("label") == 3 and row.get("correct") is True for row in valid)
        costs = [row.get("cost_usd") for row in group]
        known_costs = [cost for cost in costs if cost is not None]
        total_cost = metrics.total_cost(costs)
        latencies = [row.get("latency_s") for row in group]
        loops = [row["verify_loops"] for row in group if row.get("verify_loops") is not None]
        summaries.append({
            "config": config, "n_total": total, "n_graded": len(graded), "n_error": total - len(valid),
            "accuracy": metrics.accuracy(graded),
            "label3_total": label3_total, "label3_graded": label3_graded, "label3_rescued": rescued,
            "label3_rescue_rate": rescued / label3_total if label3_total else None,
            "label3_rescue_rate_graded": rescued / label3_graded if label3_graded else None,
            "total_cost_usd": total_cost, "known_cost_usd": metrics.total_cost(known_costs),
            "unknown_cost_count": total - len(known_costs),
            "mean_cost_usd": total_cost / total if total_cost is not None else None,
            "latency_s_p50": metrics.latency_p50(latencies), "latency_s_p95": metrics.latency_p95(latencies),
            "mean_verify_loops": fmean(loops) if loops else None,
            "verify_pass_rate": metrics.accuracy(row.get("verify_passed") for row in valid),
        })
    return summaries


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check a chain plan or summarize a checkpoint offline.")
    parser.add_argument("--split", choices=VALID_SPLITS, default="val")
    parser.add_argument("--confirm-live-test", action="store_true")
    parser.add_argument("--configs", nargs="+", default=DEFAULT_CONFIGS, help="Space- or comma-separated configs")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Check the split and configs (default)")
    mode.add_argument("--records-jsonl", type=Path, help="Summarize saved records for this split and configs")
    args = parser.parse_args(argv)
    try:
        _guard_split(args.split, args.confirm_live_test)
        configs = _validate_configs([name for arg in args.configs for name in arg.split(",")])
        result = {"split": args.split, "configs": configs}
        if args.records_jsonl:
            records, _ = _read_checkpoint(args.records_jsonl, args.split, configs)
            result["summary"] = summarize_chain_records(records)
        else:
            result.update(dry_run=True, labels=HARD_LABELS)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
