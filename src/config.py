"""Đọc cấu hình YAML + biến môi trường (.env)."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


@lru_cache(maxsize=None)
def load_yaml(name: str) -> dict:
    with open(ROOT / "configs" / name, encoding="utf-8") as f:
        return yaml.safe_load(f)


def models_cfg() -> dict:
    return load_yaml("models.yaml")


def data_cfg() -> dict:
    return load_yaml("data.yaml")


def tier_cfg(tier: str) -> dict:
    tiers = models_cfg()["tiers"]
    if tier not in tiers:
        raise KeyError(f"Tier '{tier}' không có trong configs/models.yaml (có: {list(tiers)})")
    return tiers[tier]


def gemini_api_key() -> str | None:
    return os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")


def path(rel: str) -> Path:
    """Đường dẫn tương đối so với gốc project."""
    return ROOT / rel
