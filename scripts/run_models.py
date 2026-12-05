"""Chạy một tầng model trên dataset, ghi log đầy đủ (text, token, latency, cost, đúng/sai).

Tuần 1 dùng để chạy thử (pilot); tuần 2 dùng để chạy toàn bộ và tạo nhãn.

Chạy:
    python -m scripts.run_models --tier flash --limit 30            # pilot 30 câu
    python -m scripts.run_models --tier local --split train         # chạy qua đêm
    python -m scripts.run_models --tier pro --summary-only          # chỉ xem thống kê

Ghi chú:
  - Log nằm trong data/responses/<dataset-version>-<sha-prefix>/<tier>.jsonl.
  - Resume kiểm dataset version/hash và hash nội dung câu hỏi; pilot được chọn cố định trước resume.
  - Câu bị lỗi API sẽ được thử lại ở lần chạy sau. Khi đọc log, lấy dòng KHÔNG lỗi cuối cùng của mỗi id.
"""
from __future__ import annotations

import argparse
from copy import copy
from hashlib import sha256
import json
from pathlib import Path
import random
import re
import time
from collections import defaultdict
from uuid import uuid4

from tqdm import tqdm

from src.answer_extract import GRADER_VERSION, grade
from src.config import data_cfg, path, tier_cfg
from src.io_utils import append_jsonl, read_jsonl
from src.data_adapters import content_hash
from src.llm_client import get_client
from src.prompts import SYSTEM_SOLVER, solver_prompt
from src.run_limits import (RunLimitExceeded, add_limit_arguments, limits_from_args,
                            configure_bounded_client)


def latest_ok(rows) -> dict[str, dict]:
    out = {}
    for r in rows:
        if not r.get("error"):
            out[r["id"]] = r
    return out


def summarize(resp_file) -> None:
    rows = list(latest_ok(read_jsonl(resp_file)).values())
    if not rows:
        print("Chưa có kết quả.")
        return
    agg = defaultdict(lambda: [0, 0, 0.0, 0.0, 0, 0, 0])  # n, correct, cost, latency, no_pred, unknown_cost, graded
    for r in rows:
        for key in (r["source"], "ALL"):
            a = agg[key]
            a[0] += 1
            graded = type(r.get("correct")) is bool and r.get("pred") is not None
            a[1] += bool(r["correct"]) if graded else 0
            a[6] += graded
            if r.get("cost_usd") is None:
                a[5] += 1
            else:
                a[2] += r["cost_usd"]
            a[3] += r["latency_s"]
            a[4] += r["pred"] is None
    print(f"\n{resp_file}")
    print(f"{'source':<10}{'n':>6}{'graded':>8}{'acc':>8}{'no_pred':>9}{'cost($)':>10}{'lat_avg(s)':>12}")
    for k in sorted(agg, key=lambda k: (k == "ALL", k)):
        n, c, cost, lat, nop, unknown, graded = agg[k]
        cost_text = "unknown" if unknown else f"{cost:.4f}"
        acc_text = f"{c / graded:.3f}" if graded else "unknown"
        print(f"{k:<10}{n:>6}{graded:>8}{acc_text:>8}{nop:>9}{cost_text:>10}{lat / n:>12.2f}")


def select_pilot(items, limit, seed):
    """Select once before resume so all tiers/restarts use the same questions."""
    if limit is None:
        return items
    if limit < 1:
        raise ValueError("Pilot limit must be positive")
    rng, by_source = random.Random(seed), defaultdict(list)
    for item in sorted(items, key=lambda row: row["id"]):
        by_source[item["source"]].append(item)
    pools = [by_source[key] for key in sorted(by_source)]
    for pool in pools:
        rng.shuffle(pool)
    selected = [pool[i] for i in range(max(map(len, pools), default=0)) for pool in pools if i < len(pool)]
    return selected[:limit]


def generation_fingerprint(client, options):
    # Do not include credentials, endpoint auth, or other environment values.
    contract = dict(provider=client.provider, model=client.model,
                    temperature=(client.temperature if client.cfg.get("supports_temperature", True)
                                 else None),
                    supports_temperature=client.cfg.get("supports_temperature", True),
                    max_output_tokens=options.get("max_output_tokens", client.max_output_tokens),
                    thinking_budget=client.cfg.get("thinking_budget"),
                    thinking_level=client.cfg.get("thinking_level"),
                    system=SYSTEM_SOLVER,
                    answer_format_prompts={kind: solver_prompt("{question}", kind)
                                           for kind in ("number", "mcq", "expr")},
                    telemetry_version=2)
    return sha256(json.dumps(contract, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def load_scope_selection(items, identity, selection_path, *, split, tier):
    """Load ordered, question/model-bound IDs without resampling or generation."""
    raw = Path(selection_path).read_bytes()
    def invalid_constant(value):
        raise ValueError("Non-finite selection JSON constant")
    selection = json.loads(raw, parse_constant=invalid_constant)
    if not isinstance(selection, dict) or not identity.get("dataset_manifest_sha256"):
        raise ValueError("Pinned scope requires an object and a versioned dataset manifest")
    if any(selection.get(k) != v for k, v in identity.items()):
        raise ValueError("Pinned scope differs from dataset identity")
    if selection.get("split") != split or selection.get("tier") != tier:
        raise ValueError("Pinned scope split/tier differs from CLI")
    if (not isinstance(selection.get("model"), str) or not selection["model"].strip()
            or not re.fullmatch(r"[0-9a-f]{64}", str(selection.get("generation_config_sha256", "")))):
        raise ValueError("Pinned scope needs explicit model/config identity")
    ids = selection.get("selected_ids")
    if (not isinstance(ids, list) or not ids or any(not isinstance(i, str) or not i for i in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError("Pinned scope IDs must be nonempty unique strings")
    by_id = {r["id"]: r for r in items}
    if set(ids) - set(by_id):
        raise ValueError("Pinned scope contains unknown or filtered-out IDs")
    expected_hashes = {identifier: content_hash(by_id[identifier]) for identifier in ids}
    if selection.get("question_content_sha256_by_id") != expected_hashes:
        raise ValueError("Pinned scope question hash coverage/drift")
    return [by_id[identifier] for identifier in ids], sha256(raw).hexdigest(), selection


def bound_done_ids(output, identity, by_id):
    if not output.exists():
        return set()
    finished = set()
    for line in output.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError as exc:
            raise ValueError("Malformed response JSONL; repair explicitly before resume") from exc
        item = by_id.get(row.get("id")) if isinstance(row, dict) else None
        if item is None or any(row.get(k) != value for k, value in identity.items()) or row.get("question_content_sha256") != content_hash(item):
            raise ValueError("Response source/version/hash differs from current dataset")
        if not row.get("error"):
            finished.add(row["id"])
    return finished


def main(argv=None) -> None:
    dcfg = data_cfg()
    ap = argparse.ArgumentParser()
    ap.add_argument("--tier", required=True)
    ap.add_argument("--split", default="all", choices=["train", "val", "test", "all"])
    ap.add_argument("--sources", nargs="+", default=None)
    ap.add_argument("--limit", type=int, default=None, help="số câu tối đa (lấy ngẫu nhiên, cân bằng nguồn)")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--data", default=dcfg["paths"]["processed"])
    ap.add_argument("--summary-only", action="store_true")
    ap.add_argument("--responses-dir", type=Path)
    ap.add_argument("--scope-selection", type=Path,
                    help="Ordered hash-bound dataset/question/model scope; excludes --limit/--sources")
    ap.add_argument("--dry-run", action="store_true", help="Print a version-bound pilot selection without model/API calls")
    add_limit_arguments(ap)
    args = ap.parse_args(argv)
    if args.scope_selection and (args.limit is not None or args.sources or args.summary_only):
        raise ValueError("Pinned scope cannot be combined with limit/sources/summary-only")

    data_path = path(args.data)
    dataset_hash = sha256(data_path.read_bytes()).hexdigest()
    manifest_path = data_path.with_name("manifest.json")
    manifest = json.loads(manifest_path.read_text()) if manifest_path.is_file() else None
    version = manifest["version"] if manifest else "legacy"
    if manifest:
        expected = next((entry for entry in manifest.get("files", []) if entry["path"] == data_path.name), None)
        if expected is None or expected["sha256"] != dataset_hash or expected["size_bytes"] != data_path.stat().st_size:
            raise ValueError("Dataset does not match its version manifest")
        if not isinstance(version, str) or Path(version).name != version or version in {".", ".."}:
            raise ValueError("Invalid dataset version name")
    identity = {"dataset_version": version, "dataset_sha256": dataset_hash,
                "dataset_manifest_sha256": sha256(manifest_path.read_bytes()).hexdigest() if manifest_path.is_file() else None}
    out = (args.responses_dir or path(dcfg["paths"]["responses_dir"])) / f"{version}-{dataset_hash[:12]}" / f"{args.tier}.jsonl"
    if args.summary_only:
        summarize(out)
        return

    all_items = list(read_jsonl(data_path))
    if len({r["id"] for r in all_items}) != len(all_items):
        raise ValueError("Dataset IDs must be unique")
    items = [r for r in all_items
             if (args.split == "all" or r["split"] == args.split)
             and (not args.sources or r["source"] in args.sources)]
    if not items:
        raise SystemExit(f"Không có dữ liệu ở {args.data}. Chạy `python -m scripts.build_dataset` trước.")
    selection_sha, selection = None, None
    if args.scope_selection:
        items, selection_sha, selection = load_scope_selection(
            items, identity, args.scope_selection, split=args.split, tier=args.tier)
    else:
        items = select_pilot(items, args.limit, dcfg["seed"])
    finished = bound_done_ids(out, identity, {r["id"]: r for r in all_items})
    todo = [r for r in items if r["id"] not in finished]
    print(f"Tier={args.tier} | tổng {len(items)} | đã xong {len(finished)} | chạy {len(todo)}")
    if args.dry_run:
        print(json.dumps({**identity, "output": str(out), "selected_ids": [r["id"] for r in items], "pending_ids": [r["id"] for r in todo],
                          **(dict(scope_selection_sha256=selection_sha, tier=args.tier,
                                  model=selection["model"], generation_config_sha256=selection["generation_config_sha256"])
                             if selection is not None else {})}, ensure_ascii=False))
        return

    limits = limits_from_args(args)
    if args.workers not in (None, 1):
        raise ValueError("Bounded runner currently requires --workers 1")
    client = copy(get_client(args.tier))
    client.validate_model()
    generation_kw = configure_bounded_client(client, args)
    identity["generation_config_sha256"] = generation_fingerprint(client, generation_kw)
    if selection is not None and (client.model != selection["model"] or
            identity["generation_config_sha256"] != selection["generation_config_sha256"]):
        raise ValueError("Live model/config differs from pinned scope")
    # Existing data-bound rows must also belong to the same model/prompt/config.
    bound_done_ids(out, identity, {r["id"]: r for r in all_items})
    run_id = uuid4().hex
    run_summary = out.with_name(f"{args.tier}.{run_id}.run.json")
    execution = dict(run_id=run_id, **identity, selected_ids=[r["id"] for r in items],
                     initial_pending_ids=[r["id"] for r in todo],
                     pending_ids=[r["id"] for r in todo], tier=args.tier, model=client.model,
                     price_source=args.price_source, generation_options=generation_kw,
                     responses_written=0, status="RUNNING", grader_version=GRADER_VERSION)
    if selection_sha is not None:
        execution["scope_selection_sha256"] = selection_sha

    def work(item):
        limits.check()
        resp = client.generate(solver_prompt(item["question"], item["answer_type"]),
                               system=SYSTEM_SOLVER, limits=limits, **generation_kw)
        if resp.error and resp.extra.get("attempts") == 0 and "RunLimitExceeded" in resp.error:
            raise RunLimitExceeded(resp.error)
        pred, correct = (None, None) if resp.error else grade(resp.text, item["gold"], item["answer_type"])
        payload = resp.to_dict()
        if resp.error or payload.get("extra", {}).get("usage_missing"):
            for field in ("input_tokens", "output_tokens", "thinking_tokens", "cost_usd"):
                payload[field] = None
        row = {
            "id": item["id"], "source": item["source"], "split": item["split"],
            "answer_type": item["answer_type"], "gold": item["gold"], "pred": pred, "correct": correct,
            **payload, "ts": time.time(),
            **identity, "question_content_sha256": content_hash(item),
        }
        row["run_id"] = run_id
        row["grader_version"] = GRADER_VERSION
        append_jsonl(out, row)
        execution["responses_written"] += 1
        if not row.get("error"):
            # Generation is complete even if grading still needs manual review.
            execution["pending_ids"].remove(item["id"])
        return row

    n_ok = n_err = n_ungraded = 0
    try:
        # Serial dispatch prevents queued work from escaping a stopped run.
        for item in tqdm(todo, desc=args.tier):
            row = work(item)
            n_err += bool(row["error"])
            n_ok += bool(row["correct"])
            n_ungraded += row["correct"] is None and not row["error"]
        execution["status"] = ("STOPPED_LIMIT" if limits.snapshot()["stop_reason"] else
                               "COMPLETED_WITH_ERRORS" if n_err else "COMPLETED")
    except RunLimitExceeded as error:
        execution.update(status="STOPPED_LIMIT", stop_reason=str(error))
        print(f"Stopped before another request: {error}")
    except KeyboardInterrupt:
        execution["status"] = "INTERRUPTED"
        print("Đã dừng; giữ kết quả và reservation, không tự retry.")
    except Exception:
        execution["status"] = "FAILED"
        raise
    finally:
        execution.update(limits=limits.snapshot(), correct=n_ok, errors=n_err, ungraded=n_ungraded)
        run_summary.parent.mkdir(parents=True, exist_ok=True)
        run_summary.write_text(json.dumps(execution, ensure_ascii=False, indent=2) + "\n")
    summarize(out)
    return 0 if execution["status"] == "COMPLETED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
