"""Kiểm tra môi trường: API key, Ollama, và gọi thử từng tầng model.

Chạy:
    python -m scripts.check_setup                   # ping cả 3 tầng
    python -m scripts.check_setup --tiers local     # chỉ ping local
    python -m scripts.check_setup --list-models     # liệt kê model Gemini dùng được
"""
from __future__ import annotations

import argparse

import requests

from src.answer_extract import grade
from src.config import gemini_api_key, models_cfg
from src.llm_client import GeminiClient, get_client
from src.prompts import SYSTEM_SOLVER, solver_prompt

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


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tiers", nargs="+", default=["local", "flash", "pro"])
    ap.add_argument("--list-models", action="store_true")
    args = ap.parse_args()

    print("[ok] GEMINI_API_KEY đã được đặt" if gemini_api_key()
          else "[x] Thiếu GEMINI_API_KEY (copy .env.example -> .env và điền key)")
    check_ollama()
    if args.list_models:
        list_models()
        return

    print(f"\nĐề thử: {PROBE[0]}  (đáp án đúng: {PROBE[1]})\n")
    print(f"{'tier':<8}{'model':<24}{'ok':<5}{'pred':<8}{'in':>6}{'out':>6}{'think':>7}{'lat(s)':>8}{'cost($)':>11}")
    for tier in args.tiers:
        c = get_client(tier)
        r = c.generate(solver_prompt(PROBE[0], "number"), system=SYSTEM_SOLVER)
        if r.error:
            print(f"{tier:<8}{c.model:<24}LỖI: {r.error[:150]}")
            continue
        pred, ok = grade(r.text, PROBE[1], "number")
        cost_text = "unknown" if r.cost_usd is None else f"{r.cost_usd:.6f}"
        print(f"{tier:<8}{c.model:<24}{'✓' if ok else '✗':<5}{str(pred):<8}{r.input_tokens:>6}"
              f"{r.output_tokens:>6}{r.thinking_tokens:>7}{r.latency_s:>8.2f}{cost_text:>11}")


if __name__ == "__main__":
    main()
