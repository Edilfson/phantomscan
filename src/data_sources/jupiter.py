"""Jupiter fiyat doğrulama (ücretsiz).

Jupiter Price API v2 token mint -> USD fiyat verir. Botlar pozisyon değerlemesi
için DexScreener fiyatını Jupiter ile çapraz kontrol edebilir (DexScreener kısa
süreli boş dönerse yedek fiyat kaynağı).
"""
from __future__ import annotations

from typing import Optional

from ..core.config import load_settings
from ..core.logging_setup import get_logger
from . import http

log = get_logger("jupiter")
_BASE = load_settings().get("data_sources", {}).get(
    "jupiter_price_base", "https://api.jup.ag/price/v2"
)


async def get_price(mint: str) -> Optional[float]:
    """Token mint adresi için USD fiyat. Bulunamazsa None."""
    data = await http.get_json(_BASE, params={"ids": mint})
    if not data:
        return None
    entry = (data.get("data") or {}).get(mint)
    if not entry:
        return None
    try:
        return float(entry.get("price"))
    except (TypeError, ValueError):
        return None
