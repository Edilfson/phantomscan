"""YAML konfig yükleme — global ayarlar + bot konfigleri + cüzdan listesi.

Konfigler agent'lar tarafından düzenlenebildiği için her erişimde diskten taze
okunabilir (cache opsiyonel). Basitlik için modül-seviyesi yardımcılar.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

# Proje kökü: bu dosya src/core/config.py -> kök iki üst dizin
ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Konfig bulunamadı: {path}")
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_settings() -> dict[str, Any]:
    """config/settings.yaml — global ayarlar."""
    return _load_yaml(CONFIG_DIR / "settings.yaml")


def load_bot_config(name: str) -> dict[str, Any]:
    """config/bots/<name>.yaml — tek bir botun stratejisi."""
    return _load_yaml(CONFIG_DIR / "bots" / f"{name}.yaml")


def save_bot_config(name: str, data: dict[str, Any]) -> None:
    """Bot konfigini diske yazar (Risk Overseer / Strategy Optimizer kullanır)."""
    path = CONFIG_DIR / "bots" / f"{name}.yaml"
    with path.open("w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)


def load_wallets() -> list[dict[str, Any]]:
    """config/wallets.yaml — takip edilen smart-money cüzdanları (yalnız enabled)."""
    data = _load_yaml(CONFIG_DIR / "wallets.yaml")
    wallets = data.get("tracked_wallets", []) or []
    return [w for w in wallets if w.get("enabled", False)]


def db_path() -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / "phantomscan.db"


def log_path() -> Path:
    settings = load_settings()
    rel = settings.get("logging", {}).get("file", "data/phantomscan.log")
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    return p
