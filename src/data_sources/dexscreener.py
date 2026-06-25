"""DexScreener veri kaynağı (ücretsiz, anahtarsız).

Sağladıkları:
- Yeni listelenen token profilleri (Sniper Bot keşfi)
- Bir token'ın pair verisi: fiyat, likidite, hacim, tx sayıları (tüm botlar)
- Arama (Momentum Bot evreni için yardımcı)

API yanıtları her zaman beklenen şemada gelmeyebilir; parser savunmacıdır.
"""
from __future__ import annotations

from typing import Any, Optional

from ..core.config import load_settings
from ..core.logging_setup import get_logger
from ..core.models import Token
from . import http

log = get_logger("dexscreener")
_BASE = load_settings().get("data_sources", {}).get(
    "dexscreener_base", "https://api.dexscreener.com"
)


def _f(x: Any, default: float = 0.0) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def _pair_to_token(p: dict) -> Optional[Token]:
    base = p.get("baseToken") or {}
    addr = base.get("address")
    if not addr:
        return None
    vol = p.get("volume") or {}
    pc = p.get("priceChange") or {}
    txns = p.get("txns") or {}
    h1 = txns.get("h1") or {}
    created_ms = p.get("pairCreatedAt") or 0
    return Token(
        address=addr,
        symbol=base.get("symbol", "?"),
        name=base.get("name", ""),
        pair_address=p.get("pairAddress", ""),
        price_usd=_f(p.get("priceUsd")),
        liquidity_usd=_f((p.get("liquidity") or {}).get("usd")),
        volume_h1_usd=_f(vol.get("h1")),
        volume_h24_usd=_f(vol.get("h24")),
        price_change_h1_pct=_f(pc.get("h1")) / 100.0,    # API yüzde verir -> orana çevir
        price_change_h24_pct=_f(pc.get("h24")) / 100.0,
        buys_h1=int(h1.get("buys", 0) or 0),
        sells_h1=int(h1.get("sells", 0) or 0),
        pair_created_at=created_ms / 1000.0 if created_ms else 0.0,
    )


def _best_pair(pairs: list[dict]) -> Optional[dict]:
    """Bir token'ın birden çok pair'i olabilir; en likit olanı seç."""
    solana = [p for p in pairs if p.get("chainId") == "solana"]
    if not solana:
        return None
    return max(solana, key=lambda p: _f((p.get("liquidity") or {}).get("usd")))


async def get_token(address: str) -> Optional[Token]:
    """Tek bir token'ın en likit Solana pair'inden anlık görüntü."""
    data = await http.get_json(f"{_BASE}/latest/dex/tokens/{address}")
    if not data:
        return None
    pairs = data.get("pairs") or []
    best = _best_pair(pairs)
    return _pair_to_token(best) if best else None


async def get_latest_profiles() -> list[str]:
    """Yeni listelenen Solana token adreslerini döndürür (Sniper keşfi)."""
    data = await http.get_json(f"{_BASE}/token-profiles/latest/v1", use_cache=False)
    if not isinstance(data, list):
        return []
    out: list[str] = []
    for item in data:
        if item.get("chainId") == "solana" and item.get("tokenAddress"):
            out.append(item["tokenAddress"])
    return out


async def get_latest_boosts() -> list[str]:
    """'Boost'lanan (öne çıkan) Solana tokenları — Momentum evreni için ek kaynak."""
    data = await http.get_json(f"{_BASE}/token-boosts/latest/v1", use_cache=False)
    if not isinstance(data, list):
        return []
    return [i["tokenAddress"] for i in data
            if i.get("chainId") == "solana" and i.get("tokenAddress")]


async def search(query: str) -> list[Token]:
    """Arama ile Solana pair'leri (Momentum evreni için)."""
    data = await http.get_json(f"{_BASE}/latest/dex/search", params={"q": query})
    if not data:
        return []
    tokens: list[Token] = []
    seen: set[str] = set()
    for p in data.get("pairs") or []:
        if p.get("chainId") != "solana":
            continue
        tok = _pair_to_token(p)
        if tok and tok.address not in seen:
            seen.add(tok.address)
            tokens.append(tok)
    return tokens
