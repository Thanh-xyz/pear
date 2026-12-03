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


def models_config_path() -> Path:
    """Opt-in model profile, relative to project root; never changes .env/defaults."""
    override = os.getenv("NLP_MODELS_CONFIG")
    return (ROOT / override).resolve() if override else ROOT / "configs" / "models.yaml"


def models_cfg() -> dict:
    return load_yaml(str(models_config_path()))


def data_cfg() -> dict:
    return load_yaml("data.yaml")


def tier_cfg(tier: str) -> dict:
    tiers = models_cfg()["tiers"]
    if tier not in tiers:
        raise KeyError(f"Tier '{tier}' không có trong model profile (có: {list(tiers)})")
    return tiers[tier]


def gemini_api_key() -> str | None:
    return os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")


def path(rel: str) -> Path:
    """Đường dẫn tương đối so với gốc project."""
    return ROOT / rel
