"""Kiểm tra môi trường: API key, Ollama, và gọi thử từng tầng model.

Chạy:
    python -m scripts.check_setup                   # ping cả 3 tầng
    python -m scripts.check_setup --tiers local     # chỉ ping local
    python -m scripts.check_setup --list-models     # liệt kê model Gemini dùng được
"""
from __future__ import annotations

import argparse
from copy import copy
import json
import os
from pathlib import Path

import requests

from src.answer_extract import GRADER_VERSION, grade
from src.config import gemini_api_key, models_cfg
from src.llm_client import GeminiClient, get_client
from src.prompts import SYSTEM_SOLVER, solver_prompt
from src.run_limits import add_limit_arguments, limits_from_args, configure_bounded_client

PROBE = ("Một cửa hàng có 48 quyển vở, bán đi một nửa rồi nhập thêm 15 quyển. "
         "Hỏi cửa hàng còn bao nhiêu quyển vở?", "39")


def check_ollama() -> None:
    host = models_cfg()["ollama"]["host"]
    want = [t["model"] for t in models_cfg()["tiers"].values() if t["provider"] == "ollama"]
    try:
        tags = requests.get(f"{host}/api/tags", timeout=5).json().get("models", [])
    except requests.RequestException:
        print(f"[x] Không kết nối được Ollama tại {host}. Cài: curl -fsSL https://ollama.com/install.sh | sh")
        return
    have = {m["name"] for m in tags}
    print(f"[ok] Ollama đang chạy. Model đã có: {sorted(have) or '(chưa có)'}")
    for m in want:
        if m not in have and f"{m}:latest" not in have:
            print(f"[!] Chưa có model '{m}'. Chạy: ollama pull {m}")


def list_models() -> None:
    for m in GeminiClient.sdk().models.list():
        actions = getattr(m, "supported_actions", None) or []
        if "gemini" in m.name and (not actions or "generateContent" in actions):
            print(" ", m.name.removeprefix("models/"))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--tiers", nargs="+", default=["local", "flash", "pro"])
    ap.add_argument("--list-models", action="store_true")
    ap.add_argument("--json-output", type=Path)
    add_limit_arguments(ap)
    args = ap.parse_args(argv)

    selected = [models_cfg()["tiers"][tier] for tier in args.tiers]
    key_names = {"gemini": "GEMINI_API_KEY", "groq": "GROQ_API_KEY",
                 "openrouter_free": "OPENROUTER_API_KEY"}
    for spec in selected:
        name = spec.get("api_key_env") or key_names.get(spec["provider"])
        if name:
            present = bool(gemini_api_key()) if spec["provider"] == "gemini" else bool(os.getenv(name))
            print(f"[{'ok' if present else 'x'}] {name}: {'loaded' if present else 'missing'}")
    if any(spec["provider"] == "ollama" for spec in selected):
        check_ollama()
    if args.list_models:
        list_models()
        return

    print(f"\nĐề thử: {PROBE[0]}  (đáp án đúng: {PROBE[1]})\n")
    print(f"{'tier':<8}{'model':<24}{'ok':<5}{'pred':<8}{'in':>6}{'out':>6}{'think':>7}{'lat(s)':>8}{'cost($)':>11}")
    if args.json_output and args.json_output.exists():
        raise ValueError("Refusing to overwrite setup result")
    limits = limits_from_args(args)
    clients = []
    for tier in args.tiers:
        c = copy(get_client(tier))
        c.validate_model()
        clients.append((tier, c, configure_bounded_client(c, args)))
    rows = []
    for tier, c, options in clients:
        r = c.generate(solver_prompt(PROBE[0], "number"), system=SYSTEM_SOLVER,
                       limits=limits, **options)
        pred, ok = (None, None) if r.error else grade(r.text, PROBE[1], "number")
        payload = r.to_dict()
        if r.error or r.extra.get("usage_missing"):
            for field in ("input_tokens", "output_tokens", "thinking_tokens", "cost_usd"):
                payload[field] = None
        rows.append({**payload, "pred": pred, "correct": ok, "grader_version": GRADER_VERSION})
        if r.error:
            print(f"{tier:<8}{c.model:<24}LỖI: {r.error[:150]}")
            continue
        cost_text = "unknown" if payload["cost_usd"] is None else f"{payload['cost_usd']:.6f}"
        mark = "?" if ok is None else "✓" if ok else "✗"
        print(f"{tier:<8}{c.model:<24}{mark:<5}{str(pred):<8}"
              f"{str(payload['input_tokens']):>6}{str(payload['output_tokens']):>6}"
              f"{str(payload['thinking_tokens']):>7}{r.latency_s:>8.2f}{cost_text:>11}")
    result = {"scope": "setup probe only, not dataset pilot", "tiers": rows,
              "limits": limits.snapshot(), "probe_gold": PROBE[1],
              "status": "PASS" if rows and all(r['correct'] is True for r in rows) else "FAIL"}
    if args.json_output:
        args.json_output.parent.mkdir(parents=True, exist_ok=True)
        if args.json_output.exists():
            raise ValueError("Refusing to overwrite setup result")
        args.json_output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
